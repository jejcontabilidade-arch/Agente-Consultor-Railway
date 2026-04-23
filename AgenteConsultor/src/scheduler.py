"""
scheduler.py — Agendador controlável de reindexação automática do Google Drive.

Funcionalidades:
- Ligar/desligar via API sem reiniciar o servidor
- Intervalo dinâmico configurável (padrão: 6h)
- Status em tempo real: ativo, próxima execução, última execução
"""
import threading
import time
import os
from datetime import datetime, timedelta
from typing import Optional
from src.utils.logger_manager import logger

# ── Estado global (variáveis tipadas — evita erro de Pyre2 com dict[str, Any]) ─
_enabled:        bool           = False
_interval_hours: float          = float(os.environ.get("REINDEX_INTERVAL_HOURS", "6"))
_running:        bool           = False
_last_run:       Optional[datetime] = None
_next_run:       Optional[datetime] = None
_last_status:    Optional[str]  = None
_last_message:   str            = ""

_lock        = threading.Lock()
_sleep_event = threading.Event()   # acorda o loop quando configs mudam


# ── API pública ───────────────────────────────────────────────────────────────

def start_scheduler() -> None:
    """Inicia a thread do agendador (idempotente)."""
    global _running
    with _lock:
        if _running:
            logger.info("[Scheduler] Agendador já está ativo.")
            return
        _running = True

    t = threading.Thread(target=_reindex_loop, name="jota-scheduler", daemon=True)
    t.start()
    logger.info(
        f"[Scheduler] Thread iniciada — intervalo: {_interval_hours:.1f}h | "
        f"habilitado: {_enabled}"
    )


def set_enabled(enabled: bool) -> None:
    """Liga ou desliga o agendador sem parar a thread."""
    global _enabled
    with _lock:
        _enabled = enabled
    _sleep_event.set()
    logger.info(f"[Scheduler] {'HABILITADO' if enabled else 'DESABILITADO'} pelo painel.")


def set_interval(hours: float) -> None:
    """Altera o intervalo de reindexação em tempo real."""
    global _interval_hours, _next_run
    hours = max(0.1, hours)
    with _lock:
        _interval_hours = hours
        _next_run = datetime.now() + timedelta(hours=hours)
    _sleep_event.set()
    logger.info(f"[Scheduler] Intervalo atualizado para {hours:.1f}h pelo painel.")


def get_status() -> dict:
    """Retorna o estado atual do scheduler."""
    with _lock:
        return {
            "enabled":        _enabled,
            "interval_hours": _interval_hours,
            "running":        _running,
            "last_run":       _last_run.isoformat() if _last_run else None,
            "next_run":       _next_run.isoformat() if _next_run else None,
            "last_status":    _last_status,
            "last_message":   _last_message,
        }


# ── Loop interno ──────────────────────────────────────────────────────────────

def _reindex_loop() -> None:
    """Loop principal: aguarda intervalo, executa reindexação se habilitado."""
    global _next_run
    logger.info("[Scheduler] Loop iniciado.")

    while True:
        with _lock:
            enabled  = _enabled
            interval = _interval_hours

        if enabled:
            # Agenda próxima execução
            next_dt = datetime.now() + timedelta(hours=interval)
            with _lock:
                _next_run = next_dt

            logger.info(
                f"[Scheduler] Próxima reindexação em {interval:.1f}h "
                f"({next_dt.strftime('%d/%m %H:%M')})"
            )

            # Dorme em fatias de 30s para reagir rapidamente a mudanças
            remaining: float = interval * 3600
            while remaining > 0:
                _sleep_event.clear()
                chunk   = min(30.0, remaining)
                woken   = _sleep_event.wait(timeout=chunk)

                with _lock:
                    enabled  = _enabled
                    interval = _interval_hours

                if woken or not enabled:
                    break

                remaining -= chunk

            # Re-lê estado para decidir se executa
            with _lock:
                enabled  = _enabled
                nxt      = _next_run

            if enabled and (nxt is None or datetime.now() >= nxt):
                _run_reindex()
        else:
            # Desabilitado: dorme 30s e re-verifica
            with _lock:
                _next_run = None
            _sleep_event.clear()
            _sleep_event.wait(timeout=30)


def _run_reindex() -> None:
    """Executa reindexação num processo isolado, blindando o bot contra falhas de falta de RAM."""
    global _last_run, _last_status, _last_message
    logger.info("[Scheduler] Executando reindexação incremental em termial invisível isolado...")
    try:
        import subprocess
        import sys
        from src.instances_db import get_all_instances
        
        instances = get_all_instances()
        sucessos = 0
        falhas = 0
        
        script_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "reindex_instance.py")
        
        for inst in instances:
            instance_id = str(inst.get("id"))
            logger.info(f"[Scheduler] Lançando terminal fantasma para instância {instance_id}...")
            try:
                result = subprocess.run([sys.executable, script_path, instance_id], capture_output=True, text=True)
                
                if result.returncode == 0:
                    sucessos += 1
                    logger.info(f"[Scheduler] Instância {instance_id} indexada gradualmente com sucesso.")
                    # log da saida apenas se precisar investigar
                    logger.debug(f"[Scheduler] Saída (stdout) {instance_id}:\n{result.stdout.strip()}")
                else:
                    falhas += 1
                    logger.error(f"[Scheduler] Falha isolada na instância {instance_id} (o bot continua de pé). Código {result.returncode}")
                    if result.stderr or result.stdout:
                        logger.error(f"[Scheduler] Detalhes do crash ignorado:\n{result.stderr}\n{result.stdout}")
            except Exception as e:
                falhas += 1
                logger.error(f"[Scheduler] Erro ao criar subprocesso da instancia {instance_id}: {e}")

        msg = f"{sucessos} com sucesso, {falhas} falhas isoladas tratadas"
        with _lock:
            _last_run     = datetime.now()
            _last_status  = "ok" if falhas == 0 else "warning"
            _last_message = msg
        logger.info(f"[Scheduler] Reindexação isolada concluída — {msg}")
    except Exception as e:
        msg = str(e)
        with _lock:
            _last_run     = datetime.now()
            _last_status  = "error"
            _last_message = msg
        logger.error(f"[Scheduler] Erro na orquestração bloqueando tudo: {e}")


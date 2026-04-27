import uvicorn
import os
import sys
import subprocess

# Hack para limpar plugin obsoleto do Pinecone que fica preso no cache do Railway
try:
    subprocess.check_call([sys.executable, "-m", "pip", "uninstall", "-y", "pinecone-plugin-inference"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
except Exception:
    pass

# Adiciona o diretório atual ao sys.path para evitar erros de importação
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.utils.logger_manager import logger

def run_bot():
    """
    Inicia o servidor FastAPI que contém o Webhook e o Dashboard,
    e também sobe o processo do Node (wpp-manager) em background.
    """
    logger.info("Iniciando Sistema JOTA Profissional...")
    
    # Garante que as tabelas SQLite existem para TODAS as instâncias
    from src.instances_db import get_all_instances, create_instance, init_instances_db
    from src.database import init_db
    try:
        init_instances_db()
        insts = get_all_instances()
        if not insts:
            # Se não há instâncias, cria a master (1) pra evitar crash.
            create_instance("Condomínio Master")
            insts = get_all_instances()
        for i in insts:
            init_db(i["id"])
        logger.info(f"[OK] DBs inicializados para {len(insts)} instância(s).")
    except Exception as e:
        logger.error(f"[Erro] Erro ao inicializar DBs de instâncias: {e}")
        
    # 2. Configurações do servidor Python
    host = "0.0.0.0"
    port = 5001
    
    logger.info(f"Dashboard disponível em: http://localhost:{port}")
    logger.info(f"Webhook aguardando em: http://localhost:{port}/webhook")
    
    # 3. Roda o servidor uvicorn
    uvicorn.run("src.webhook:app", host=host, port=port, reload=False)


if __name__ == "__main__":
    try:
        run_bot()
    except KeyboardInterrupt:
        logger.info("Sistema encerrado pelo usuário.")
    except Exception as e:
        logger.error(f"Erro crítico ao iniciar o sistema: {e}")

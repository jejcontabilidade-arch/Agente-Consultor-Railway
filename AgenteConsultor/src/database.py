import sqlite3
import os
from datetime import datetime
from src.utils.logger_manager import logger

def _get_db_path(instance_id: int):
    # Se None, assume a instância base '1'
    idx = instance_id if instance_id else 1
    from src.instances_db import get_instance_by_id
    import re
    try:
        inst = get_instance_by_id(int(idx))
        if inst and inst.get("name"):
            name = re.sub(r'[^a-zA-Z0-9]', '', inst["name"])
            return f"chat_history_{name}.db"
    except Exception:
        pass
    return f"chat_history_{idx}.db"

def _connect(instance_id: int = 1, timeout: float = 10.0) -> sqlite3.Connection:
    """Abre conexão com o histórico da instância."""
    conn = sqlite3.connect(_get_db_path(instance_id), check_same_thread=False, timeout=timeout)
    conn.execute("PRAGMA encoding = 'UTF-8'")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

def init_db(instance_id: int = 1):
    conn = _connect(instance_id)
    cursor = conn.cursor()

    # WAL mode: permite leituras e escritas simultaâneas sem bloqueio (herdado de _connect)
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT,
            username TEXT,
            first_name TEXT,
            role TEXT,
            message TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            first_name TEXT,
            last_seen DATETIME
        )
    ''')

    # Índice para acelerar queries de histórico por usuário
    cursor.execute('''
        CREATE INDEX IF NOT EXISTS idx_messages_user_id
        ON messages (user_id, timestamp DESC)
    ''')

    conn.commit()
    conn.close()

def save_message(user_id, username, first_name, role, message, instance_id: int = 1):
    # BUG 5 fix: try/except + timeout evita lock contention e falhas silenciosas
    try:
        conn = _connect(instance_id=instance_id, timeout=10)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO messages (user_id, username, first_name, role, message)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, role, message))
        
        # Atualiza ou insere usuário
        cursor.execute('''
            INSERT OR REPLACE INTO users (user_id, first_name, last_seen)
            VALUES (?, ?, ?)
        ''', (user_id, first_name, datetime.now()))
        
        conn.commit()
    except Exception as e:
        logger.error(f"[DB] Erro ao salvar mensagem de {user_id}: {e}")
    finally:
        try:
            conn.close()
        except Exception:
            pass

def get_user_count(user_id, instance_id: int = 1):
    conn = _connect(instance_id)
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM messages WHERE user_id = ? AND role = "user"', (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_chat_history(user_id, limit=10, instance_id: int = 1):
    """
    Recupera as últimas mensagens da conversa para contexto da IA.
    Retorna string formatada. Limit padrão = 10 (rápido e suficiente).
    """
    # BUG 5 fix: try/except + timeout
    try:
        conn = _connect(instance_id=instance_id, timeout=10)
        cursor = conn.cursor()
        # Pega as últimas 'limit' mensagens, ordenadas por tempo, mas em ordem cronológica
        cursor.execute('''
            SELECT role, message, timestamp FROM (
                SELECT role, message, timestamp FROM messages 
                WHERE user_id = ? 
                ORDER BY timestamp DESC 
                LIMIT ?
            ) ORDER BY timestamp ASC
        ''', (user_id, limit))
        
        rows = cursor.fetchall()
        conn.close()
        
        formatted_history = ""
        for role, message, ts in rows:
            label = "Usuário" if role == "user" else "Jota"
            try:
                # ts vem do banco como "YYYY-MM-DD HH:MM:SS" (padrão ISO do SQLite CURRENT_TIMESTAMP)
                dt_obj = datetime.strptime(ts, "%Y-%m-%d %H:%M:%S")
                # Converte para dia/mês/ano; hora:minuto:segundo
                br_ts = dt_obj.strftime("%d/%m/%Y %H:%M:%S")
                formatted_history += f"[{br_ts}] {label}: {message}\n"
            except Exception:
                # Fallback caso dê algum erro no parse
                formatted_history += f"[{ts}] {label}: {message}\n"
        
        return formatted_history.strip()
    except Exception as e:
        logger.error(f"[DB] Erro ao buscar histórico de {user_id}: {e}")
        return "Sem histórico anterior."

def get_instance_stats(instance_id: int):
    """
    Retorna o número total de contatos/usuários e mensagens trafegadas na instância.
    """
    try:
        conn = _connect(instance_id=instance_id, timeout=2.0)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM users")
        contacts = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM messages")
        messages = cursor.fetchone()[0]
        
        conn.close()
        return {"contacts": contacts, "chats": contacts, "messages": messages}
    except Exception:
        # DB pode não existir ainda ou erro de conexão
        return {"contacts": 0, "chats": 0, "messages": 0}

if __name__ == "__main__":
    init_db(1)
    print("Banco de dados histórico inicializado com sucesso (Instância 1).")

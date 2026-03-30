import sqlite3
import os
from datetime import datetime

DB_PATH = "chat_history.db"

def _connect(timeout: float = 10.0) -> sqlite3.Connection:
    """Abre conexão com encoding UTF-8 garantido (P3 fix)."""
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=timeout)
    conn.execute("PRAGMA encoding = 'UTF-8'")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

def init_db():
    conn = _connect()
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

def save_message(user_id, username, first_name, role, message):
    # BUG 5 fix: try/except + timeout evita lock contention e falhas silenciosas
    try:
        conn = _connect(timeout=10)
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
        import logging
        logging.getLogger(__name__).error(f"[DB] Erro ao salvar mensagem de {user_id}: {e}")
    finally:
        try:
            conn.close()
        except Exception:
            pass

def get_user_count(user_id):
    conn = _connect()
    cursor = conn.cursor()
    cursor.execute('SELECT COUNT(*) FROM messages WHERE user_id = ? AND role = "user"', (user_id,))
    count = cursor.fetchone()[0]
    conn.close()
    return count

def get_chat_history(user_id, limit=10):
    """
    Recupera as últimas mensagens da conversa para contexto da IA.
    Retorna string formatada. Limit padrão = 10 (rápido e suficiente).
    """
    # BUG 5 fix: try/except + timeout
    try:
        conn = _connect(timeout=10)
        cursor = conn.cursor()
        # Pega as últimas 'limit' mensagens, ordenadas por tempo, mas em ordem cronológica
        cursor.execute('''
            SELECT role, message FROM (
                SELECT role, message, timestamp FROM messages 
                WHERE user_id = ? 
                ORDER BY timestamp DESC 
                LIMIT ?
            ) ORDER BY timestamp ASC
        ''', (user_id, limit))
        
        rows = cursor.fetchall()
        conn.close()
        
        formatted_history = ""
        for role, message in rows:
            label = "Usuário" if role == "user" else "Jota"
            formatted_history += f"{label}: {message}\n"
        
        return formatted_history.strip()
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"[DB] Erro ao buscar histórico de {user_id}: {e}")
        return "Sem histórico anterior."

if __name__ == "__main__":
    init_db()
    print("Banco de dados inicializado com sucesso.")

"""
Gerenciamento de usuários do painel administrativo.
- 1 usuário mestre (role='master') criado na primeira execução via interface
- Até 3 usuários convidados (role='guest')
- Senhas hasheadas com bcrypt
- Banco SQLite: panel_users.db
"""
import sqlite3
import bcrypt
import os
from typing import Optional, List, Dict

DB_PATH = os.path.join(os.path.dirname(__file__), "..", "..", "panel_users.db")
MAX_GUESTS = 3


def _get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Cria a tabela de usuários se não existir."""
    with _get_conn() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                hashed_password TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'guest',
                created_at TEXT DEFAULT (datetime('now'))
            )
        """)
        
        # Garante a existência do mestre fixo (JEJ Contabilidade)
        fix_user = "jejcontabilidade@gmail.com"
        fix_pass = "@2025@j&j@"
        row = conn.execute("SELECT id FROM users WHERE username=?", (fix_user,)).fetchone()
        if not row:
            hashed = bcrypt.hashpw(fix_pass.encode(), bcrypt.gensalt()).decode()
            conn.execute(
                "INSERT INTO users (username, hashed_password, role) VALUES (?, ?, 'master')",
                (fix_user, hashed)
            )
        
        conn.commit()


def is_setup_done() -> bool:
    """Retorna True se o usuário mestre já foi criado."""
    with _get_conn() as conn:
        row = conn.execute("SELECT id FROM users WHERE role='master' LIMIT 1").fetchone()
        return row is not None


def create_master_user(username: str, password: str) -> Dict:
    """Cria o usuário mestre (só pode ser chamado uma vez)."""
    if is_setup_done():
        return {"error": "Usuário mestre já existe."}
    hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    with _get_conn() as conn:
        conn.execute(
            "INSERT INTO users (username, hashed_password, role) VALUES (?, ?, 'master')",
            (username, hashed)
        )
        conn.commit()
    return {"success": True}


def verify_user(username: str, password: str) -> Optional[Dict]:
    """Verifica login. Retorna dict do usuário ou None."""
    with _get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE username=?", (username,)
        ).fetchone()
    if row and bcrypt.checkpw(password.encode(), row["hashed_password"].encode()):
        return {"id": row["id"], "username": row["username"], "role": row["role"]}
    return None


def list_users() -> List[Dict]:
    """Lista todos os usuários (sem senha)."""
    with _get_conn() as conn:
        rows = conn.execute(
            "SELECT id, username, role, created_at FROM users ORDER BY role DESC, id ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def add_guest(username: str, password: str) -> Dict:
    """Adiciona um convidado. Máximo de 3."""
    with _get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM users WHERE role='guest'").fetchone()[0]
        if count >= MAX_GUESTS:
            return {"error": f"Limite de {MAX_GUESTS} convidados atingido."}
        existing = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
        if existing:
            return {"error": "Nome de usuário já existe."}
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        conn.execute(
            "INSERT INTO users (username, hashed_password, role) VALUES (?, ?, 'guest')",
            (username, hashed)
        )
        conn.commit()
    return {"success": True}


def remove_guest(user_id: int) -> Dict:
    """Remove um convidado pelo ID. Não pode remover o master."""
    with _get_conn() as conn:
        row = conn.execute("SELECT role FROM users WHERE id=?", (user_id,)).fetchone()
        if not row:
            return {"error": "Usuário não encontrado."}
        if row["role"] == "master":
            return {"error": "Não é possível remover o usuário mestre."}
        conn.execute("DELETE FROM users WHERE id=?", (user_id,))
        conn.commit()
    return {"success": True}


def change_password(user_id: int, new_password: str) -> Dict:
    """Troca a senha de qualquer usuário."""
    hashed = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
    with _get_conn() as conn:
        conn.execute(
            "UPDATE users SET hashed_password=? WHERE id=?", (hashed, user_id)
        )
        conn.commit()
    return {"success": True}


# Inicializa o banco ao importar o módulo
init_db()

import sqlite3
import os
import shutil
from datetime import datetime
import json
from src.utils.logger_manager import logger

INSTANCES_DB_PATH = "instances.db"

def _connect(timeout: float = 10.0) -> sqlite3.Connection:
    conn = sqlite3.connect(INSTANCES_DB_PATH, check_same_thread=False, timeout=timeout)
    conn.execute("PRAGMA encoding = 'UTF-8'")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    return conn

def init_instances_db():
    conn = _connect()
    cursor = conn.cursor()

    cursor.execute('''
        CREATE TABLE IF NOT EXISTS instances (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            whatsapp_status TEXT DEFAULT 'disconnected',
            whatsapp_number TEXT,
            webhook_url TEXT,
            system_prompt TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')

    # Inserir uma instância default se não existir nenhuma para retro-compatibilidade temporária
    cursor.execute('SELECT COUNT(*) FROM instances')
    if cursor.fetchone()[0] == 0:
        cursor.execute('''
            INSERT INTO instances (name, whatsapp_status, webhook_url, system_prompt) 
            VALUES (?, ?, ?, ?)
        ''', ('JOTA Default', 'disconnected', '', ''))
        
    conn.commit()
    conn.close()

def get_all_instances():
    conn = _connect()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM instances')
    columns = [column[0] for column in cursor.description]
    results = []
    for row in cursor.fetchall():
        results.append(dict(zip(columns, row)))
    conn.close()
    return results

def get_instance_by_id(instance_id):
    conn = _connect()
    cursor = conn.cursor()
    cursor.execute('SELECT * FROM instances WHERE id = ?', (instance_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return None
    columns = [column[0] for column in cursor.description]
    result = dict(zip(columns, row))
    conn.close()
    return result

def create_instance(name):
    try:
        conn = _connect()
        cursor = conn.cursor()
        cursor.execute('''
            INSERT INTO instances (name) VALUES (?)
        ''', (name,))
        conn.commit()
        instance_id = cursor.lastrowid
        return instance_id
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao criar instancia: {e}")
        return None
    finally:
        try:
            conn.close()
        except:
            pass

def update_instance(instance_id, updates: dict):
    if not updates:
        return
    set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
    values = list(updates.values())
    values.append(instance_id)
    
    try:
        conn = _connect()
        cursor = conn.cursor()
        cursor.execute(f'''
            UPDATE instances SET {set_clause} WHERE id = ?
        ''', tuple(values))
        conn.commit()
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao atualizar instancia {instance_id}: {e}")
    finally:
        try:
            conn.close()
        except:
            pass

def delete_instance(instance_id):
    import re
    # Busca o nome para deletar os arquivos associados
    inst = get_instance_by_id(instance_id)
    name_clean = str(instance_id)
    if inst and inst.get("name"):
        name_clean = re.sub(r'[^a-zA-Z0-9]', '', inst["name"])

    try:
        conn = _connect()
        cursor = conn.cursor()
        cursor.execute('DELETE FROM instances WHERE id = ?', (instance_id,))
        conn.commit()
        
        # Limpar os dados da instancia
        db_path = f"chat_history_{name_clean}.db"
        if os.path.exists(db_path):
            os.remove(db_path)
            
        faiss_path = f"faiss_index_{name_clean}"
        if os.path.exists(faiss_path):
            shutil.rmtree(faiss_path, ignore_errors=True)
            
        logger.info(f"[DB_INSTANCES] Instancia {instance_id} apagada com sucesso com seus dados atrelados.")
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao deletar instancia {instance_id}: {e}")
    finally:
        try:
            conn.close()
        except:
            pass

if __name__ == "__main__":
    init_instances_db()
    print("Banco de dados de instâncias inicializado com sucesso.")

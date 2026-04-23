"""
Gerenciamento de usuários do painel administrativo via PostgreSQL.
- 1 ou mais usuários mestres (role='master')
- Até 3 usuários convidados (role='guest')
- Senhas hasheadas com bcrypt
"""
import bcrypt
from typing import Optional, List, Dict
from src.db_core import SessionLocal, PanelUserModel
from src.utils.logger_manager import logger

MAX_GUESTS = 3


def init_db():
    """Garante a existência do mestre fixo na inicialização."""
    fix_user = "jejcontabilidade@gmail.com"
    fix_pass = "@2025@j&j@"
    
    db = SessionLocal()
    try:
        user = db.query(PanelUserModel).filter(PanelUserModel.username == fix_user).first()
        if not user:
            hashed = bcrypt.hashpw(fix_pass.encode(), bcrypt.gensalt()).decode()
            new_user = PanelUserModel(username=fix_user, hashed_password=hashed, role="master")
            db.add(new_user)
            db.commit()
            logger.info(f"[Auth] Usuário mestre {fix_user} criado com sucesso no PostgreSQL.")
    except Exception as e:
        logger.error(f"[Auth] Erro ao criar usuário mestre inicial: {e}")
    finally:
        db.close()


def is_setup_done() -> bool:
    """Retorna True se o usuário mestre já foi criado."""
    db = SessionLocal()
    try:
        user = db.query(PanelUserModel).filter(PanelUserModel.role == 'master').first()
        return user is not None
    except Exception as e:
        logger.error(f"[Auth] Erro ao checar setup: {e}")
        return False
    finally:
        db.close()


def create_master_user(username: str, password: str) -> Dict:
    """Cria o usuário mestre se ainda não existir nenhum."""
    db = SessionLocal()
    try:
        if db.query(PanelUserModel).filter(PanelUserModel.role == 'master').first():
            return {"error": "Usuário mestre já existe."}
            
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        new_master = PanelUserModel(username=username, hashed_password=hashed, role='master')
        db.add(new_master)
        db.commit()
        return {"success": True}
    except Exception as e:
        logger.error(f"[Auth] Erro ao criar master_user: {e}")
        return {"error": str(e)}
    finally:
        db.close()


def verify_user(username: str, password: str) -> Optional[Dict]:
    """Verifica login. Retorna dict do usuário ou None."""
    db = SessionLocal()
    try:
        user = db.query(PanelUserModel).filter(PanelUserModel.username == username).first()
        if user and bcrypt.checkpw(password.encode(), user.hashed_password.encode()):
            return {"id": user.id, "username": user.username, "role": user.role}
        return None
    except Exception as e:
        logger.error(f"[Auth] Erro ao verificar login: {e}")
        return None
    finally:
        db.close()


def list_users() -> List[Dict]:
    """Lista todos os usuários (sem senha)."""
    db = SessionLocal()
    try:
        users = db.query(PanelUserModel).order_by(PanelUserModel.role.desc(), PanelUserModel.id.asc()).all()
        # role.desc() ensures 'master' comes before 'guest'
        return [
            {
                "id": u.id, 
                "username": u.username, 
                "role": u.role, 
                "created_at": str(u.created_at) if u.created_at else ""
            } 
            for u in users
        ]
    except Exception as e:
        logger.error(f"[Auth] Erro ao listar usuários: {e}")
        return []
    finally:
        db.close()


def add_guest(username: str, password: str) -> Dict:
    """Adiciona um convidado. Máximo de 3."""
    db = SessionLocal()
    try:
        guest_count = db.query(PanelUserModel).filter(PanelUserModel.role == 'guest').count()
        if guest_count >= MAX_GUESTS:
            return {"error": f"Limite de {MAX_GUESTS} convidados atingido."}
            
        existing = db.query(PanelUserModel).filter(PanelUserModel.username == username).first()
        if existing:
            return {"error": "Nome de usuário já existe."}
            
        hashed = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
        new_guest = PanelUserModel(username=username, hashed_password=hashed, role='guest')
        db.add(new_guest)
        db.commit()
        return {"success": True}
    except Exception as e:
        logger.error(f"[Auth] Erro ao adicionar guest: {e}")
        return {"error": str(e)}
    finally:
        db.close()


def remove_guest(user_id: int) -> Dict:
    """Remove um usuário pelo ID. Não pode remover o master."""
    db = SessionLocal()
    try:
        user = db.query(PanelUserModel).filter(PanelUserModel.id == user_id).first()
        if not user:
            return {"error": "Usuário não encontrado."}
        if user.role == "master":
            return {"error": "Não é possível remover usuários mestres pela interface."}
            
        db.delete(user)
        db.commit()
        return {"success": True}
    except Exception as e:
        logger.error(f"[Auth] Erro ao remover guest: {e}")
        return {"error": str(e)}
    finally:
        db.close()


def change_password(user_id: int, new_password: str) -> Dict:
    """Troca a senha de qualquer usuário."""
    db = SessionLocal()
    try:
        user = db.query(PanelUserModel).filter(PanelUserModel.id == user_id).first()
        if not user:
            return {"error": "Usuário não encontrado."}
            
        hashed = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
        user.hashed_password = hashed
        db.commit()
        return {"success": True}
    except Exception as e:
        logger.error(f"[Auth] Erro ao alterar senha: {e}")
        return {"error": str(e)}
    finally:
        db.close()


# Já não executamos init_db() aqui na raiz do módulo,
# pois o db_core.py tem que criar a tabela primeiro.
# A chamada de init_db_core() no main.py agora vai criar as tabelas do db_core,
# E em webhook.py ou main.py chamaremos auth_manager.init_db().

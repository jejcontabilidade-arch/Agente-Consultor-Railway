from datetime import datetime
from src.utils.logger_manager import logger
from src.db_core import SessionLocal, MessageModel, UserModel, init_db_core

def init_db(instance_id: int = 1):
    # A estrutura do banco de dados (tabelas) é criada centralmente no db_core.py
    init_db_core()

def save_message(user_id, username, first_name, role, message, instance_id: int = 1):
    try:
        db = SessionLocal()
        
        # Salva a mensagem com o ID da instância atrelado (Multi-Tenant nativo)
        new_msg = MessageModel(
            instance_id=instance_id,
            user_id=user_id,
            username=username,
            first_name=first_name,
            role=role,
            message=message
        )
        db.add(new_msg)
        
        # Atualiza o último acesso do usuário
        user = db.query(UserModel).filter(UserModel.user_id == user_id).first()
        if user:
            user.first_name = first_name
            user.last_seen = datetime.utcnow()
        else:
            new_user = UserModel(user_id=user_id, first_name=first_name, last_seen=datetime.utcnow())
            db.add(new_user)
            
        db.commit()
    except Exception as e:
        logger.error(f"[DB] Erro ao salvar mensagem de {user_id} (Instância {instance_id}): {e}")
        db.rollback()
    finally:
        db.close()

def get_user_count(user_id, instance_id: int = 1):
    try:
        db = SessionLocal()
        count = db.query(MessageModel).filter(
            MessageModel.user_id == user_id,
            MessageModel.instance_id == instance_id,
            MessageModel.role == "user"
        ).count()
        return count
    except Exception as e:
        logger.error(f"[DB] Erro ao contar mensagens do user {user_id}: {e}")
        return 0
    finally:
        db.close()

def get_chat_history(user_id, limit=10, instance_id: int = 1):
    """
    Recupera as últimas mensagens da conversa para contexto da IA.
    Retorna string formatada em ordem cronológica ASC.
    """
    try:
        db = SessionLocal()
        # Busca as últimas N mensagens (DESC), depois inverte no Python para ficar em ordem ASC (Cronológica)
        messages_desc = db.query(MessageModel).filter(
            MessageModel.user_id == user_id,
            MessageModel.instance_id == instance_id
        ).order_by(MessageModel.timestamp.desc()).limit(limit).all()
        
        messages_asc = reversed(messages_desc)
        
        formatted_history = ""
        for msg in messages_asc:
            label = "Usuário" if msg.role == "user" else "Jota"
            # Formata timestamp para padrão BR
            br_ts = msg.timestamp.strftime("%d/%m/%Y %H:%M:%S")
            formatted_history += f"[{br_ts}] {label}: {msg.message}\n"
            
        return formatted_history.strip() if formatted_history else "Sem histórico anterior."
    except Exception as e:
        logger.error(f"[DB] Erro ao buscar histórico de {user_id} na instancia {instance_id}: {e}")
        return "Sem histórico anterior."
    finally:
        db.close()

def get_instance_stats(instance_id: int):
    """
    Retorna estatísticas da instância
    """
    try:
        db = SessionLocal()
        # O número de contatos único na instância
        contacts = db.query(MessageModel.user_id).filter(
            MessageModel.instance_id == instance_id
        ).distinct().count()
        
        messages = db.query(MessageModel).filter(
            MessageModel.instance_id == instance_id
        ).count()
        
        return {"contacts": contacts, "chats": contacts, "messages": messages}
    except Exception as e:
        logger.error(f"[DB] Erro ao buscar stats da instância {instance_id}: {e}")
        return {"contacts": 0, "chats": 0, "messages": 0}
    finally:
        db.close()

if __name__ == "__main__":
    init_db(1)
    print("Banco de dados histórico (SQLAlchemy) inicializado com sucesso (Instância 1).")

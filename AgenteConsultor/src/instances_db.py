from src.utils.logger_manager import logger
from src.db_core import SessionLocal, InstanceModel, init_db_core

def init_instances_db():
    # As tabelas agora são criadas centralmente pelo db_core
    init_db_core()
    
    # Cria instância padrão se não houver nenhuma
    try:
        db = SessionLocal()
        count = db.query(InstanceModel).count()
        if count == 0:
            default_inst = InstanceModel(
                name="JOTA Default",
                whatsapp_status="disconnected",
                webhook_url="",
                system_prompt=""
            )
            db.add(default_inst)
            db.commit()
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro na inicialização: {e}")
    finally:
        db.close()

def get_all_instances():
    try:
        db = SessionLocal()
        instances = db.query(InstanceModel).all()
        # Retorna lista de dicionários para manter compatibilidade com o código antigo
        return [
            {
                "id": i.id,
                "name": i.name,
                "whatsapp_status": i.whatsapp_status,
                "whatsapp_number": i.whatsapp_number,
                "webhook_url": i.webhook_url,
                "system_prompt": i.system_prompt,
                "created_at": i.created_at
            }
            for i in instances
        ]
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao buscar todas as instâncias: {e}")
        return []
    finally:
        db.close()

def get_instance_by_id(instance_id):
    try:
        db = SessionLocal()
        i = db.query(InstanceModel).filter(InstanceModel.id == instance_id).first()
        if not i:
            return None
        return {
            "id": i.id,
            "name": i.name,
            "whatsapp_status": i.whatsapp_status,
            "whatsapp_number": i.whatsapp_number,
            "webhook_url": i.webhook_url,
            "system_prompt": i.system_prompt,
            "created_at": i.created_at
        }
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao buscar instância {instance_id}: {e}")
        return None
    finally:
        db.close()

def create_instance(name):
    try:
        db = SessionLocal()
        new_inst = InstanceModel(name=name)
        db.add(new_inst)
        db.commit()
        db.refresh(new_inst)
        return new_inst.id
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao criar instancia: {e}")
        return None
    finally:
        db.close()

def update_instance(instance_id, updates: dict):
    if not updates:
        return
    try:
        db = SessionLocal()
        db.query(InstanceModel).filter(InstanceModel.id == instance_id).update(updates)
        db.commit()
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao atualizar instancia {instance_id}: {e}")
    finally:
        db.close()

def delete_instance(instance_id):
    try:
        db = SessionLocal()
        # Ao deletar a instância, as mensagens atreladas a ela são apagadas por CASCADE no banco relacional
        db.query(InstanceModel).filter(InstanceModel.id == instance_id).delete()
        db.commit()
        
        # O FAISS era apagado aqui. Com o Pinecone, poderíamos disparar uma exclusão de vectors por namespace
        from src.rag import delete_namespace
        delete_namespace(str(instance_id))
        
        logger.info(f"[DB_INSTANCES] Instancia {instance_id} apagada com sucesso (PostgreSQL e Pinecone).")
    except Exception as e:
        logger.error(f"[DB_INSTANCES] Erro ao deletar instancia {instance_id}: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    init_instances_db()
    print("Banco de dados de instâncias (SQLAlchemy) inicializado com sucesso.")

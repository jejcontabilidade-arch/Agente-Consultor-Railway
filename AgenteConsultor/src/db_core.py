import os
from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, ForeignKey, Index
from sqlalchemy.orm import declarative_base, sessionmaker
from src.utils.logger_manager import logger

# Obtém a URL do banco do ambiente. 
# Importante: O Railway gera postgres:// mas o SQLAlchemy exige postgresql://
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///fallback.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# Se não estiver preenchido o DATABASE_URL com um postgres real (está usando o placeholder do .env),
# usamos sqlite em memória ou local apenas para não crashar na inicialização local
if "containers-us-west-XX" in DATABASE_URL:
    logger.warning("DATABASE_URL configurada como placeholder. Usando SQLite fallback.")
    DATABASE_URL = "sqlite:///fallback.db"

try:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_recycle=1800, pool_size=10, max_overflow=20)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base = declarative_base()
except Exception as e:
    logger.error(f"[DB_CORE] Erro fatal ao criar engine SQLAlchemy: {e}")
    # Fallback extremo para permitir o bot iniciar
    engine = create_engine("sqlite:///fallback.db")
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base = declarative_base()

class InstanceModel(Base):
    __tablename__ = "instances"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String, nullable=False)
    whatsapp_status = Column(String, default="disconnected")
    whatsapp_number = Column(String, nullable=True)
    webhook_url = Column(String, nullable=True)
    system_prompt = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

class UserModel(Base):
    __tablename__ = "users"

    user_id = Column(String, primary_key=True, index=True)
    first_name = Column(String, nullable=True)
    last_seen = Column(DateTime, default=datetime.utcnow)
    # Na nuvem, usuários podem existir em múltiplas instâncias? O ideal seria chave composta,
    # mas para compatibilidade retroativa, vamos manter simples e filtrar nas mensagens.

class MessageModel(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    instance_id = Column(Integer, ForeignKey("instances.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(String, nullable=False, index=True)
    username = Column(String, nullable=True)
    first_name = Column(String, nullable=True)
    role = Column(String, nullable=False) # 'user' ou 'Jota'/'assistant'
    message = Column(Text, nullable=False)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    # Índice composto para buscas rápidas do histórico de um usuário em uma instância
    __table_args__ = (
        Index('idx_instance_user_time', 'instance_id', 'user_id', 'timestamp'),
    )

class KnowledgeMetaModel(Base):
    __tablename__ = "knowledge_meta"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    instance_id = Column(String, nullable=False, index=True) # ID da instância (salvo como string no RAG)
    file_id = Column(String, nullable=False, index=True) # ID do drive ou nome do arquivo
    source = Column(String, nullable=True) # Nome amigável do arquivo
    modified_time = Column(String, nullable=True)
    type = Column(String, nullable=True, default="drive")
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        Index('idx_inst_file', 'instance_id', 'file_id', unique=True),
    )

class ManualKnowledgeModel(Base):
    __tablename__ = "manual_knowledge"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    instance_id = Column(String, nullable=False, index=True)
    content = Column(Text, nullable=False)
    source = Column(String, nullable=True, default="whatsapp")
    type = Column(String, nullable=True, default="conhecimento_local")
    created_at = Column(DateTime, default=datetime.utcnow)

class PanelUserModel(Base):
    __tablename__ = "panel_users"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    username = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False, default='guest')
    created_at = Column(DateTime, default=datetime.utcnow)

def init_db_core():
    """Cria todas as tabelas no PostgreSQL (se não existirem)."""
    try:
        Base.metadata.create_all(bind=engine)
        logger.info("[DB_CORE] Tabelas sincronizadas com sucesso.")
    except Exception as e:
        logger.error(f"[DB_CORE] Erro ao sincronizar tabelas: {e}")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

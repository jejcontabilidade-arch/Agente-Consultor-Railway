import os
import sys

# Garante que as importações funcionem se executado na raiz do projeto
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from src.db_core import SessionLocal, KnowledgeMetaModel, ManualKnowledgeModel
from pinecone import Pinecone

def wipe_knowledge():
    print("Iniciando limpeza profunda de Memória (Postgres e Pinecone)...")
    
    # 1. Limpeza do Postgres
    db = SessionLocal()
    try:
        deleted_meta = db.query(KnowledgeMetaModel).delete()
        deleted_manual = db.query(ManualKnowledgeModel).delete()
        db.commit()
        print(f"[Postgres] Deletados {deleted_meta} registros de knowledge_meta.")
        print(f"[Postgres] Deletados {deleted_manual} registros de manual_knowledge.")
    except Exception as e:
        print(f"[Postgres] Erro ao limpar tabelas: {e}")
        db.rollback()
    finally:
        db.close()
        
    # 2. Limpeza do Pinecone
    api_key = os.getenv("PINECONE_API_KEY")
    index_name = os.getenv("PINECONE_INDEX_NAME", "jota-rag")
    
    if not api_key:
        print("[Pinecone] PINECONE_API_KEY não encontrada no .env. Pulando deleção vetorial.")
        return
        
    try:
        pc = Pinecone(api_key=api_key)
        index = pc.Index(index_name)
        
        # Pinecone permite apagar tudo chamando delete(deleteAll=True, namespace='...')
        # Vamos apagar para as instâncias 1, 2, e "default"
        for ns in ["1", "2", "default"]:
            try:
                index.delete(delete_all=True, namespace=ns)
                print(f"[Pinecone] Namespace '{ns}' deletado completamente.")
            except Exception as e:
                print(f"[Pinecone] Erro ao deletar namespace '{ns}': {e}")
                
    except Exception as e:
        print(f"[Pinecone] Erro na conexão: {e}")
        
    print("Limpeza concluída! Você agora tem um JOTA de 'mente vazia' pronto para aprender coisas fresquinhas.")

if __name__ == "__main__":
    from dotenv import load_dotenv
    # Carrega env da raiz
    load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
    wipe_knowledge()

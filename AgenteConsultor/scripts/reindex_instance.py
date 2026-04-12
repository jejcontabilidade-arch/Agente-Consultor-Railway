import sys
import os

# Adiciona o diretório raiz do projeto ao path para os imports da pasta "src" funcionarem
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.rag import build_brain, invalidate_cache

def main():
    if len(sys.argv) < 2:
        print("Uso: python reindex_instance.py <instance_id>")
        sys.exit(1)
        
    instance_id = str(sys.argv[1])
    print(f"=== Iniciando Reindexacao Isolada (Via Terminal Invisivel) na Instancia {instance_id} ===")
    
    try:
        # Dispara o RAG normal - se quebrar por falta de RAM, quebra so aqui!
        vs, meta = build_brain(instance_id=instance_id, rebuild=False)
        invalidate_cache(instance_id)
        
        n_docs = len(meta) if meta else 0
        print(f"=== SUCESSO: Instancia {instance_id} terminou. Indice atual: {n_docs} arquivos. ===")
        sys.exit(0)
    except Exception as e:
        print(f"=== ERRO FATAL no processo isolado (Instancia {instance_id}): {e} ===")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()

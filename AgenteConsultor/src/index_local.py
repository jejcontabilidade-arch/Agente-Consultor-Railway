import os
import json
import traceback
from src.rag import (
    load_local_knowledge,
    _carregar_vectorstore,
    _salvar_vectorstore,
    _carregar_meta,
    _salvar_meta,
    _split_em_chunks,
    _get_embeddings,
    get_instance_lock,
    invalidate_cache
)
from src.knowledge_indexer import load_behavior_documents

def index_local_files(instance_id: str, force: bool = False) -> int:
    """
    Indexa apenas arquivos locais (.md, .json) e de comportamento na pasta faiss_index_...
    Sem tocar nos arquivos do Google Drive.
    """
    try:
        docs_locais = load_local_knowledge(instance_id)
        docs_comportamento = load_behavior_documents(instance_id)
        
        docs = docs_locais + docs_comportamento
        if not docs:
            print(f"[IndexLocal | {instance_id}] Nenhum arquivo local/comportamento encontrado.")
            return 0

        sucessos = 0
        with get_instance_lock(instance_id):
            vs = _carregar_vectorstore(instance_id)
            meta = _carregar_meta(instance_id)
            
            # Filtrar o que é novo ou modificado
            docs_para_indexar = []
            for d in docs:
                fid = d.metadata.get("id")
                # modifiedTime is typically set to os.path.getmtime in the readers if needed,
                # but if we just rely on force or the lack of it... wait, load_local_knowledge
                # doesn't set 'modifiedTime' metadata explicitly... ah wait!
                
                # Let's get the file stat if modifiedTime isn't there
                mtime = d.metadata.get("modifiedTime", "")
                if not mtime and d.metadata.get("source"):
                    from src.rag import get_vector_store_path
                    try:
                        filepath = os.path.join(get_vector_store_path(instance_id), d.metadata["source"])
                        mtime = str(os.path.getmtime(filepath))
                        d.metadata["modifiedTime"] = mtime
                    except:
                        mtime = "unknown"
                        d.metadata["modifiedTime"] = mtime

                if force or fid not in meta or meta.get(fid, {}).get("modifiedTime") != mtime:
                    docs_para_indexar.append(d)
                    
            if not docs_para_indexar:
                print(f"[IndexLocal | {instance_id}] Nenhum arquivo local mudou ou é novo.")
                return 0
                
            chunks = _split_em_chunks(docs_para_indexar)
            if not chunks:
                print(f"[IndexLocal | {instance_id}] Nenhum texto encontrado após o split.")
                return 0
                
            print(f"[IndexLocal | {instance_id}] Indexando {len(docs_para_indexar)} documento(s) locais ({len(chunks)} chunks)...")
            
            # Deletar chunks antigos antes de sobrepor
            if vs is not None:
                try:
                    ids_to_delete = []
                    # Pega os sources dos documentos a serem reindexados
                    sources_atualizar = [d.metadata.get("source") for d in docs_para_indexar if d.metadata.get("source")]
                    
                    for docstore_id, doc_meta in list(vs.docstore._dict.items()):
                        current_source = doc_meta.metadata.get("source")
                        if current_source and current_source in sources_atualizar:
                            ids_to_delete.append(docstore_id)
                            
                    if ids_to_delete:
                        vs.delete(ids_to_delete)
                        print(f"[IndexLocal | {instance_id}] {len(ids_to_delete)} fragmentos antigos removidos.")
                except Exception as e:
                    print(f"[IndexLocal | {instance_id}] Aviso ao limpar fragmentos: {e}")

            # Adicionar novos chunks
            if vs is None:
                from langchain_community.vectorstores import FAISS
                embeddings = _get_embeddings()
                vs = FAISS.from_documents(chunks, embeddings)
            else:
                vs.add_documents(chunks)
                
            # Atualizar metadata global
            for d in docs_para_indexar:
                fid = d.metadata.get("id")
                if fid:
                    meta[fid] = {
                        "modifiedTime": d.metadata.get("modifiedTime", "N/A"),
                        "source": d.metadata.get("source", "desconhecido"),
                        "type": d.metadata.get("type", "conhecimento_local"),
                        "uploaded": False
                    }
                    
            _salvar_vectorstore(instance_id, vs)
            _salvar_meta(instance_id, meta)
            invalidate_cache(instance_id)
            sucessos = len(docs_para_indexar)
            print(f"[IndexLocal | {instance_id}] Sucesso. Matriz vetorial recarregada em memória.")
            
        return sucessos
    except Exception as e:
        print(f"[IndexLocal | {instance_id}] Erro: {e}")
        traceback.print_exc()
        raise e

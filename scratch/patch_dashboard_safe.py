import re
import os

path = 'C:/Users/jejco/Desktop/Agente Consultor Railway/AgenteConsultor/src/api/dashboard_api.py'
with open(path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Fix the first delete_indexed_doc to handle Pinecone
pinecone_support = '''        # Remove do FAISS
        ids_to_delete = []
        if hasattr(vs, "docstore") and hasattr(vs.docstore, "_dict"):
            for docstore_id, doc_meta in list(vs.docstore._dict.items()):
                doc_file_id = doc_meta.metadata.get("id", "")
                doc_source = doc_meta.metadata.get("source", "")
                # As metadata "id" for chunks is sometimes f"{file_id}_{chunk_index}"
                if file_id in doc_file_id or (source_name and source_name == doc_source):
                    ids_to_delete.append(docstore_id)
                
        if ids_to_delete:
            vs.delete(ids_to_delete)
            _salvar_vectorstore(instance_id, vs)
        elif type(vs).__name__ == "PineconeVectorStore":
            try:
                # Pinecone supports deletion by metadata filter
                if source_name:
                    vs.delete(filter={"source": source_name})
            except Exception as e:
                print(f"Pinecone delete warning: {e}")'''

content = re.sub(
    r'        # Remove do FAISS.*?_salvar_vectorstore\(instance_id, vs\)',
    pinecone_support,
    content,
    flags=re.DOTALL,
    count=1
)

# 2. Remove ONLY the duplicate block of `get_indexed_docs` and `delete_indexed_doc`
# This block starts with @router.get("/api/indexed-docs") and ends before @router.get("/api/instances")
# I will use a regex to match it.
bad_block_regex = r'@router\.get\("/api/indexed-docs"\)\nasync def get_indexed_docs.*?raise HTTPException\(status_code=500, detail=str\(e\)\)\n\n\n'

content = re.sub(bad_block_regex, '', content, flags=re.DOTALL)

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)

print('dashboard_api patched safely')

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

# Replace the specific block
content = re.sub(
    r'        # Remove do FAISS.*?_salvar_vectorstore\(instance_id, vs\)',
    pinecone_support,
    content,
    flags=re.DOTALL
)

# 2. Remove the duplicate routes at the bottom
# Remove the second occurrences of get_indexed_docs and delete_indexed_doc
# We can find the second @router.get("/api/indexed-docs") and slice it off if it's towards the end of the file
# Or just use regex to remove the duplicate block
duplicate_get = content.find('@router.get("/api/indexed-docs")', content.find('@router.get("/api/indexed-docs")') + 10)
if duplicate_get != -1:
    content = content[:duplicate_get]

with open(path, 'w', encoding='utf-8') as f:
    f.write(content)
print('File patched!')

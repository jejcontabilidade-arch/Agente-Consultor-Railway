import os
from dotenv import load_dotenv
load_dotenv()
from src.rag import _carregar_vectorstore

print("Conectando ao Pinecone...")
vs = _carregar_vectorstore("1") # Assuming Real Paris is instance 1
if vs:
    try:
        print("Buscando por 'sindico' no namespace '1'...")
        docs = vs.similarity_search("sindico", k=10)
        for i, d in enumerate(docs):
            print(f"[{i}] SOURCE: {d.metadata.get('source')} | TYPE: {d.metadata.get('type')}")
            print(f"    CONTENT: {d.page_content[:100]}...")
            
        print("\nTestando o filter exato que usamos no rag.py:")
        learned_docs = vs.similarity_search("sindico", k=5, filter={"source": "whatsapp_aprendizado"})
        print(f"Retornou {len(learned_docs)} docs com filtro!")
        for d in learned_docs:
            print(f" -> {d.page_content[:100]}")
    except Exception as e:
        print(f"ERRO: {e}")
else:
    print("Vectorstore não carregado.")

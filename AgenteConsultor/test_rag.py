import os
import sys
# Bypass warning for testing
os.environ["LANGCHAIN_TRACING_V2"] = "false"

def test_rag():
    try:
        from src.rag import get_qa_chain
        chain = get_qa_chain()
        if not chain:
            print("Chain falhou.")
            return
            
        print("Testando busca de saldo...")
        res = chain.invoke({
            "query": "qual foi o saldo no mês 12/2020?",
            "chat_history": "",
            "user_name": "Testador"
        })
        
        print("\n=== RESPOSTA DO RAG ===")
        print(res.get("result", ""))
        
        print("\n=== FONTES RECUPERADAS ===")
        for d in res.get("source_documents", []):
            print(f"- {d.metadata.get('source')} | Tipo: {d.metadata.get('type')}")
            print(d.page_content[:150] + "...\n")
            
    except Exception as e:
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    test_rag()

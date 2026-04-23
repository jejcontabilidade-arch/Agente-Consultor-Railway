import os
from typing import TypedDict, List, Literal, Annotated
from langchain_core.messages import HumanMessage, AIMessage, AnyMessage
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate
from src.rag import get_qa_chain

# --- 1. Definição do Estado ---
class AgentState(TypedDict):
    messages: List[AnyMessage]
    instance_id: str
    user_name: str
    intent: str
    final_response: str
    source_documents: List[dict]

# --- 2. Roteador (Supervisor) ---
def router_node(state: AgentState) -> AgentState:
    print(f"[LangGraph | {state['instance_id']}] Analisando intenção...")
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0)
    
    ultima_mensagem = state["messages"][-1].content
    
    router_prompt = ChatPromptTemplate.from_messages([
        ("system", """Você é um roteador de intenções para um bot de condomínios.
Sua única função é ler a mensagem do usuário e retornar exatamente UMA das seguintes palavras:
- financial: Se o usuário estiver perguntando sobre saldo, balancete, gastos, receitas, despesas, dinheiro, boletos, inadimplência, ou matemática.
- semantic: Se o usuário estiver perguntando sobre regras, regimento, leis, manuais, procedimentos, horários, ou dúvidas gerais sobre o condomínio.
- chat: Se for apenas um cumprimento (bom dia, olá), agradecimento (obrigado, valeu), ou conversa fiada que não exige busca no banco de dados.

Responda APENAS com a palavra da intenção, sem pontuação."""),
        ("user", "{input}")
    ])
    
    chain = router_prompt | llm
    resultado = chain.invoke({"input": ultima_mensagem})
    
    intent = resultado.content.strip().lower()
    if intent not in ["financial", "semantic", "chat"]:
        intent = "semantic"  # Fallback seguro
        
    print(f"[LangGraph | Router] Intenção detectada: {intent.upper()}")
    return {"intent": intent}

def route_next(state: AgentState) -> str:
    return state["intent"]

# --- 3. Nó de Chat Básico ---
def chat_node(state: AgentState) -> AgentState:
    print(f"[LangGraph | Chat Node] Respondendo diretamente...")
    llm = ChatOpenAI(model="gpt-4o-mini", temperature=0.7)
    
    prompt = ChatPromptTemplate.from_messages([
        ("system", f"Você é o assistente virtual do condomínio. Seja educado, curto e amigável. O nome do usuário é {state.get('user_name', 'Usuário')}."),
        ("user", "{input}")
    ])
    
    chain = prompt | llm
    resultado = chain.invoke({"input": state["messages"][-1].content})
    return {"final_response": resultado.content}

# --- 4. Nó Semântico (RAG Pinecone) ---
def semantic_node(state: AgentState) -> AgentState:
    print(f"[LangGraph | Semantic Node] Buscando regras no Pinecone...")
    qa_chain = get_qa_chain(state["instance_id"])
    
    # Prepara o histórico no formato que a JotaChain antiga espera (uma string)
    hist_text = ""
    for m in state["messages"][:-1]:
        prefix = "Usuário:" if isinstance(m, HumanMessage) else "JOTA:"
        hist_text += f"{prefix} {m.content}\n"
    if not hist_text:
        hist_text = "Sem histórico."
        
    resultado = qa_chain.invoke({
        "query": state["messages"][-1].content,
        "chat_history": hist_text,
        "user_name": state["user_name"]
    })
    
    return {"final_response": resultado["result"], "source_documents": resultado.get("source_documents", [])}

# --- 5. Nó Financeiro (Text-to-SQL + Memórias) ---
def financial_node(state: AgentState) -> AgentState:
    print(f"[LangGraph | Financial Node] Analisando dados financeiros...")
    
    # ATUALMENTE: Vamos reaproveitar o Semantic RAG porque ele puxa memórias financeiras.
    # NA PRÓXIMA ITERAÇÃO: Vamos conectar o LangChain SQLDatabaseToolkit aqui.
    qa_chain = get_qa_chain(state["instance_id"])
    
    hist_text = ""
    for m in state["messages"][:-1]:
        prefix = "Usuário:" if isinstance(m, HumanMessage) else "JOTA:"
        hist_text += f"{prefix} {m.content}\n"
    if not hist_text:
        hist_text = "Sem histórico."
        
    # Adiciona contexto extra para forçar o foco financeiro
    query_modificada = f"[FOCO FINANCEIRO/MATEMÁTICO] {state['messages'][-1].content}"
        
    resultado = qa_chain.invoke({
        "query": query_modificada,
        "chat_history": hist_text,
        "user_name": state["user_name"]
    })
    
    return {"final_response": resultado["result"], "source_documents": resultado.get("source_documents", [])}

# --- 6. Compilando o Grafo ---
def get_agent_graph():
    workflow = StateGraph(AgentState)
    
    # Adiciona nós
    workflow.add_node("router", router_node)
    workflow.add_node("chat", chat_node)
    workflow.add_node("semantic", semantic_node)
    workflow.add_node("financial", financial_node)
    
    # Ponto de entrada
    workflow.set_entry_point("router")
    
    # Roteamento condicional
    workflow.add_conditional_edges(
        "router",
        route_next,
        {
            "chat": "chat",
            "semantic": "semantic",
            "financial": "financial"
        }
    )
    
    # Fim
    workflow.add_edge("chat", END)
    workflow.add_edge("semantic", END)
    workflow.add_edge("financial", END)
    
    return workflow.compile()

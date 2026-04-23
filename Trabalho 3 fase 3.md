# Plano de Implementação: Fase 3 (Agentic RAG com LangGraph)

Este plano detalha a transição do fluxo linear de RAG do JOTA para uma arquitetura distribuída em **Supervisores de Agentes** utilizando o LangGraph, conforme descrito no Master Plan.

## User Review Required

> [!WARNING]
> Esta é uma mudança estrutural pesada. A forma como o JOTA "pensa" será alterada. Antes de prosseguirmos, verifique e aprove o plano abaixo.

## Objetivo
Atualmente, qualquer mensagem que o cliente envia passa pelo mesmo túnel (busca no Pinecone -> OpenAI). Com o LangGraph, teremos um "Gerente" que lê a mensagem primeiro e decide qual especialista acionar, o que zera alucinações (especialmente em matemática/finanças).

## Proposed Changes

### Dependências
#### [MODIFY] [requirements.txt](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/AgenteConsultor/requirements.txt)
- Adicionar a biblioteca oficial `langgraph` e `langchain-experimental` (para Text-to-SQL).

---

### Core Agentic RAG
#### [NEW] [src/agentic_rag.py](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/AgenteConsultor/src/agentic_rag.py)
Criação do cérebro do Grafo.
- **State:** Definição do estado da conversa (`messages`, `intent`, `context`, `instance_id`).
- **Node: Router:** Um prompt ultrarrápido usando `gpt-4o-mini` que lê a última mensagem e classifica em `['semantic', 'financial', 'chat']`.
- **Node: Semantic RAG:** Aciona a busca no Pinecone (Regras e Manuais).
- **Node: Structured SQL:** Aciona um Agente Text-to-SQL que tem permissão **apenas de leitura** no PostgreSQL para vasculhar tabelas de balancetes/receitas.
- **Node: Chat:** Responde normalmente com base no histórico.
- **Grafo:** Conecta Router -> Nodes Específicos -> Fim.

---

### Integração
#### [MODIFY] [src/webhook.py](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/AgenteConsultor/src/webhook.py)
- Em vez de chamar `JotaChain.invoke()`, chamaremos o novo grafo copilando as etapas do LangGraph: `graph.invoke({"messages": [HumanMessage(content=query)]})`.

#### [MODIFY] [src/rag.py](file:///c:/Users/jejco/Desktop/Agente%20Consultor%20Railway/AgenteConsultor/src/rag.py)
- O `JotaChain` deixará de ser o centro do universo. Ele será convertido em uma Tool/Node consumida pelo `agentic_rag.py`.

## Verification Plan
### Automated Tests
1. Testar intenção financeira: "Qual foi o gasto com água em janeiro?" -> Deve ser roteado para o banco SQL e retornar números precisos.
2. Testar intenção semântica: "Qual a multa por barulho?" -> Deve ser roteado para o Pinecone.
3. Testar intenção chitchat: "Bom dia Jota!" -> Deve responder direto sem gastar dinheiro com buscas de banco de dados.

# Task List - Fase 3 (Agentic RAG / LangGraph)

- `[x]` 1. **Dependências**
  - `[x]` Adicionar `langgraph` e `langchain-experimental` ao `requirements.txt`.
- `[x]` 2. **Core Agentic RAG**
  - `[x]` Criar `src/agentic_rag.py`.
  - `[x]` Definir Estado (State) da conversa.
  - `[x]` Criar Node Router (classificador de intenção).
  - `[x]` Criar Node Semantic RAG.
  - `[x]` Criar Node Structured SQL (Text-to-SQL).
  - `[x]` Conectar o Grafo.
- `[x]` 3. **Integração**
  - `[x]` Modificar `src/bot.py` para usar o novo grafo.
  - `[x]` Garantir isolamento de `instance_id` (Multi-Tenant).
- `[x]` 4. **Testes e Deploy**
  - `[x]` Validar importações.
  - `[x]` Enviar novo commit para o Railway.

# Task List - Fase 3 (Agentic RAG / LangGraph)

- `[/]` 1. **Dependências**
  - `[ ]` Adicionar `langgraph` e `langchain-experimental` ao `requirements.txt`.
- `[ ]` 2. **Core Agentic RAG**
  - `[ ]` Criar `src/agentic_rag.py`.
  - `[ ]` Definir Estado (State) da conversa.
  - `[ ]` Criar Node Router (classificador de intenção).
  - `[ ]` Criar Node Semantic RAG.
  - `[ ]` Criar Node Structured SQL (Text-to-SQL).
  - `[ ]` Conectar o Grafo.
- `[ ]` 3. **Integração**
  - `[ ]` Modificar `src/webhook.py` para usar o novo grafo.
  - `[ ]` Garantir isolamento de `instance_id` (Multi-Tenant).
- `[ ]` 4. **Testes e Deploy**
  - `[ ]` Validar importações.
  - `[ ]` Enviar novo commit para o Railway.

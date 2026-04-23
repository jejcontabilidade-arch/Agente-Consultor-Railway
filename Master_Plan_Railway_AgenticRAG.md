# MASTER PLAN: Migração Nuvem (Railway) e Agentic RAG (JOTA Enterprise)

Este documento atua como o **Blue Print Definitivo** da arquitetura do Agente JOTA, focado inteiramente na transição do projeto local (Windows/PM2) para uma solução multi-tenant escalável, em nuvem (Railway), multimodal (texto e áudio) e distribuída baseada no formato de Agentes Supervisor (LangGraph). 

> **Aviso para o Agente de IA em sessões futuras:** Leia este arquivo inteiro como fonte da verdade (`source_of_truth`) antes de iniciar codificação estrutural de nuvem ou atualização no `rag.py`.

---

## 1. Topologia da Infraestrutura (Alvo: Railway)

Todo o ecossistema será empacotado e virtualizado para rodar nos provedores PaaS da Railway, aproveitando custos baixos, resiliência serverless e fiação interna (Rede Privada) dos bancos de dados.

### A. Serviços a serem *Provisionados* na Railway:
1. **App 1: JOTA Core AI (Python FastAPI)**
   - Hospedado por `Dockerfile`.
   - Gerencia LangGraph, Pinecone API calls, OpenAI LLM, Text-to-SQL.
2. **App 2: JOTA WPP Gateway (Node.js)**
   - Hospedado por `Dockerfile`.
   - Roda o painel de QR Code e Baileys. WebSockets isolados por instância. Envia payloads (Áudio/Texto) via webhook/API para o JOTA Core AI.
3. **Database 1: PostgreSQL Cloud**
   - Substitui o `instances.db`, `chat_history.db` e `panel_users.db`.
   - Armazenará as tabelas operacionais e as tabelas estruturadas com balancetes convertidos de JSON (`Text-to-SQL`).
4. **Database 2: Redis Cloud**
   - Atuará como Broker do Celery / BackgroundTasks, como banco de sessões efêmeras do WhatsApp, e limitador de taxa (Rate Limiting).

---

## 2. Padrões Multi-Tenant Avançados (Isolamento de Condomínios)

Para garantir segurança e performance para "milhares de pessoas", adota-se os seguintes filtros:

- **Bancos Relacionais (PostgreSQL):** Todas as tabelas no banco de dados devem, obrigatoriamente, possuir a coluna `tenant_id` (que reflete o `instance_id`). Acesso é filtrado por queries com cláusulas implícitas de tenant ou Row-Level Security (RLS).
- **Banco Vetorial (Pinecone):** Os vetores de manuais, convenções e regimentos (`semantic_rag`) vão para o **Pinecone Cloud**. Cada condomínio usa o conceito nativo de `Namespace = instance_id`. Nenhuma busca cruza namespaces.

---

## 3. Arquitetura "Agentic RAG" e LLM Routing

Chega de busca em texto plano (FAISS -> String Dumping). Mudaremos para o LangGraph (Supervisores + Grafo Reativo).

### O Fluxo (LangGraph Runtime)
1. **Entrada do WPP:** A mensagem entra no Grafo pelo Node principal. O `tenant_id` é o contexto persistente.
2. **Agent Roteador (Supervisor):** Uma requisição LLM ultrarrápida e barata (GPT-4o-mini) apenas classifica a intenção.
   - Intenção *Consultar Regras*: Delega para o Agent de RAG Vetorial.
   - Intenção *Questão Financeira*: Delega para o Agent Matemático.
   - Intenção *Uso Diário / Batepapo*: Agente Genérico responde por histórico.
3. **Sub-Agente 1: RAG Semântico (Geral/Atas):** 
   - Busca no Pinecone com Namespace trancado. Traz blocos da Convenção.
   - **Self-Reflection:** Se os chunks voltarem com score de similaridade baixo (re-ranked com FlashRank), o Agente pede internamente uma nova variação da frase (Semantic Expansion) ou busca em BM25 (caso configurado globalmente em cache Node).
4. **Sub-Agente 2: RAG Estruturado / Text-to-SQL (Balancetes):** 
   - A IA ganha uma `Tool` (função invocável) chamada `fetch_finances(periodo_data)`.
   - Ela fará conversão `Text-to-SQL` executando queries no PostgreSQL para responder coisas como *"Qual conta de água foi maior, Jan ou Fev de 2026?"*. 
   - Ao puxar a tabela bruta de PostgreSQL, **zera a alucinação de somas matemáticas**.

---

## 4. Integração Multimodal (Escopo de Áudio Nativo)

A base final do JOTA contará com recepção imediata de voz.

1. **Recepção:** O cliente envia Voz no WhatsApp.
2. **Interceptação no Baileys:** O `jota-wpp-manager` reconhece e baixa o buffer `.ogg/.mp3`.
3. **Transcrição Whisper (Asynchronous):** O Node dispara o buffer em Base64 para a rota do FastAPI responsável.
   O Worker (via `BackgroundTasks` + Redis ou threading assíncrono interno para contornar Windows/Cloud limiters) usa OpenAi Whisper para gerar o Transcrit (__STT - Speech to Text__).
4. **Sequência Lógica:** A transcrição substitui a string textual e desce no LangGraph idêntico (Router -> Sub-Agentes). O histórico grava ambas a marcação de áudio + texto.

---

## 5. Próximos Passos para Execução (Checklist DevOps)

Quando o projeto for retomado, a sequência de refatoração deve ser EXATAMENTE a seguinte, nesta ordem técnica (Não pular camadas base):

- [ ] **Fase 1: Containerização + Docker Compose OGG** 
  - Subir `Dockerfile` pro Node, `Dockerfile` pro FastAPI e `docker-compose.yml`. Configurar Redis e Postgres containers subidos locamente para testar o isolamento.
- [ ] **Fase 2: Expurgando SQLite e FAISS**
  - Refatorar o `instances_db.py`, `dashboard_api` e log de `chat_history` via SQLAlchemy + Postgres. 
  - Fazer bind pro Pinecone Index.
- [ ] **Fase 3: Refatoração do RAG para Agentes (LangGraph)**
  - Trocar as chains lineares por um Grafo, criando Tools de Text-to-SQL, integrando o JSON de Balancete importado como tabela SQL.
- [ ] **Fase 4: Whisper Multimodal** 
  - Incluir webhook para `.ogg` Base64 decoding, conectá-lo a Engine de STT do Whisper.
- [ ] **Fase 5: Railway Deployment** 
  - Migrar env vars, empurrar os repositórios/Containers pra Railway `railway up` nos serviços vinculados.



vamos iniciar a implementação da verção: git@github.com:jejcontabilidade-arch/Agente_Consultor_3.3.git

C:\Users\jejco\Desktop\Agente Consultor Railway\Master_Plan_Railway_AgenticRAG.md

ative as memorias de implantação avançada com doker redis JOTA Multi-Tenant

![alt text](image.png) -> C:\Users\jejco\Desktop\Agente Consultor Railway\railway.png
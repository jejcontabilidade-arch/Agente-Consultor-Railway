# Plano de Implementação: JOTA Enterprise Architecture (Multi-Tenant & Multi-Modal)

Este plano detalha a migração do Agente JOTA de uma solução local monolítica para uma **Arquitetura Corporativa de Agentes**. 

A revisão foi conduzida considerando padrões modernos de **Sistemas Multi-Tenant** e **Agentes Multi-Modais** (capazes de orquestrar dados estruturados, não-estruturados, voz e imagem no WhatsApp), garantindo isolamento total de dados entre condomínios, tolerância a falhas e controle rígido de custos (limites de API).

## User Review Required

> [!IMPORTANT]
> A transição introduzirá o conceito avançado de **Agent Supervisor (via LangGraph)** e **Isolamento de Tenant**. Essa camada é complexa e alterará a forma como o JOTA "pensa" e acessa os arquivos. Aprova prosseguirmos com esses padrões de nível enterprise?

## Proposed Changes

### 1. Hard Multi-Tenancy (Isolamento de Dados) e Estado
Para comportar milhares de usuários simultâneos no WhatsApp e evitar que um síndico do Condomínio A visualize os dados financeiros do Condomínio B (Corrupção de Contexto):
- **PostgreSQL com Row-Level Security (RLS) ou Tenant-ID:** Migrar o `instances.db` e `chat_history.db` para PostgreSQL. O histórico conversacional (`Memory`) usará Checkpoints relacionais (ex: uso do PostgreSQLSaver do LangGraph), injetando o `instance_id` como chave principal em todas as operações.
- **Isolamento no Banco Vetorial:** Adoção do **Pinecone** utilizando a *Feature* nativa de `Namespaces`. Cada condomínio será um Namespace restrito. A IA terá amnésia sobre qualquer outro namespace que não o do usuário requisitante.
- **Redis para Sessão em Tempo Real:** Uso de Redis em Nuvem gerenciar as sessões dinâmicas do Baileys/WhatsApp e para *Rate Limiting* (evitar que ataques de spam esgotem sua API Key da OpenAI).

### 2. Multi-Agent RAG System (LangGraph) & Text-to-SQL
A busca linear será substituída pelo paradigma de **Roteamento Inteligente (Agent Supervisor)**:
- **[NOVO] Agente Supervisor (Router):** Avalia a intenção do usuário do WhatsApp usando um modelo ultraleve, rápido e barato (GPT-4o-mini ou Llama-3). O roteador despacha o usuário para os subagentes.
- **[NOVO] Financial Sub-Agent (Agentic Text-to-SQL):** Especialista em matemática condominial. Possui ferramentas (`Tools`) para invocar queries diretas no banco de dados estruturado (PostgreSQL) onde os JSONs dos Balancetes estarão tabelados. **Garante zero alucinação numérica.**
- **[NOVO] Policy Sub-Agent (Vector RAG):** Especialista nos normativos. Consulta ativamente o Pinecone (Regimento Interno e Convenções), avaliando re-ranqueamento dos resultados antes de montar a fala do WhatsApp. Se falhar, faz *self-reflection* e tenta mudar as palavras de busca.

### 3. Escalabilidade Multi-Modal (Textos, Áudios e Imagens)
Os moradores frequentemente enviam áudios e fotos de problemas ou comprovantes via WhatsApp.
- **Pipeline de Ingestão de Áudio:** O Gateway Node.js intercepta áudios do Baileys, dispara assincronamente para a API de transcrição (Whisper) e injeta o texto gerado no longo pipeline do LangGraph como se o usuário tivesse digitado.
- **Vision RAG Opcional:** Preparar a estrutura de estado do modelo para receber imagens (comprovantes de depósitos/multas) repassando o Base64 ao GPT-4Vision acoplado ao `tenant_id` correto.

### 4. Containerização Serverless (Docker)
Eliminação das quebras sistêmicas causadas pelo limitador de filas nativo do Windows:
- Desacoplar os micro-serviços em `Dockerfiles` atômicos: 
  - `jota-gateway` (Node/Baileys - Gerencia apenas canais de entrada).
  - `jota-core-ai` (Python/FastAPI - Roda o LangGraph e os Agents).
  - `jota-workers` (Tarefas pesadas Celery ou BackgroundTask assíncrono - Ingestão paralela de Embeddings e Transcrições).
- Facilita o *Deploy* em 1-clique (Docker Compose para uso próprio e GitHub Actions para Pushes na Railway/AWS).

---

## Open Questions

> [!WARNING]
> 1. **Canais de Voz (Áudios):** Devemos incluir nativamente na fase 1 a funcionalidade de transcrever os Áudios enviados pelo WhatsApp via AI Whisper, ou podemos focar primariamente na camada de RAG Financeiro/Texto 100% livre de alucinações?
> 2. **Hospedagem:** Com a adoção de Docker e PostgreSQL, a **Railway** é, do ponto de vista de arquitetura de software atual, o local de implantação de melhor custo-benefício e menor complexidade DevOps (`Infra as Code`). Posso travar a arquitetura focada neles?

## Verification Plan

### Validação da Arquitetura Ciber-Física (Localmente em Conteiner)
1. Rodar localmente via `docker-compose up` subindo: 1) Nó do Baileys; 2) API Python/LangGraph; 3) PostgreSQL Local; 4) Redis.
2. Injetar simuladamente dezenas de mensagens simultâneas (*Load Testing*) contendo solicitações de diferentes instâncias/condomínios no Websocket.
3. Checar a precisão do **Financial Agent** provando que um síndico não acessa valores do balancete vizinho, e que a matemática dos balancetes não seja gerada equivocadamente pelo **Policy Agent**.

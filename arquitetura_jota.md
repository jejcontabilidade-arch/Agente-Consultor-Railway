# Arquitetura do Sistema: Agente JOTA (Multi-Instância)

Este documento descreve a arquitetura funcional, modelo de dados e o novo fluxo de interação e aprendizado para o "Agente JOTA", seguindo as melhores práticas de desenvolvimento de IA e Engenharia de Software para escalabilidade e alta disponibilidade.

## 1. Visão Geral do Sistema
O Agente JOTA é um sistema multi-tenancy (multi-instância) focado em atuar como um assistente virtual inteligente via WhatsApp. O grande diferencial é a capacidade de **aprendizado customizado e parametrizado por instância**, gerido manualmente por meio de um Painel de Configuração.

### Objetivos Críticos de Escala:
- Suportar **+500 usuários simultâneos** trocando mensagens.
- Impedir estouro de memória e limites de API processando o limite máximo de **5 arquivos simultaneamente** em *background*.
- Abolir rotinas de varredura temporais (cron de 6 em 6 horas) em favor de uma **Indexação Assíncrona via gatilho manual** a partir do Painel do Usuário.

---

## 2. Arquitetura Funcional

A arquitetura do projeto é dividida em **3 Módulos Principais**, orquestrados para balancear a carga de processamento de IA e a I/O de mensagens.

### A. WPP-Manager (Serviço de Mensageria - Node.js)
- **Papel:** Gerenciar sessões do WhatsApp via Baileys, ouvir eventos de mensagens e enviá-las ao motor lógico. 
- **Multi-Instância:** Cada cliente/conta do painel mapeia para uma Sessão exclusiva de WhatsApp em memória/banco. aprendisagem exclusiva.
- **Webhook Securitizado:** Transmite as mensagens recebidas para a API de IA através de endpoints internos validados com tokens.

### B. Core AI Backend (Serviço de Inteligência e RAG - FastAPI / Python)
- **Papel:** Responsável pelo processamento lógico, RAG (Retrieval-Augmented Generation) e comunicação com a LLM (Gemini/OpenAI).
- **Gerenciamento de Contexto:** Puxa o histórico do banco de dados correspondente àquela instância/telefone, gera os vetores de consulta e produz respostas.
- **Processamento em Fila (Worker Queue):** Utiliza ferramentas como Redis Queue (RQ) com limite de concorrência (`max_workers=5`) para a fase de aprendizado (Embedding/OCR).

### C. Painel de Controle (Dashboard UI)
- **Papel:** Onde o usuário gerencia o seu agente.
- **Funcionalidades:** 
  - Geração de QRCode e reconexão.
  - Ajuste de Prompts, Persona e Tom de Voz do agente.
  - **Módulo de Aprendizado:** Envio de arquivos (PDF, Docs, Imagens para OCR), links do Google Drive, ou criação de artigos manuais. O usuário clica em "Aprender" para disparar a fila de ingestão.

---

## 3. Fluxograma de Interação e Aprendizado

### A. Processo de Aprendizado (Atualização de Conhecimento)
O fluxo atual foi modificado para ser acionado *estritamente* pelo usuário ou administrador através do painel:

1. **Ingestão (Upload):** O usuário carrega documentos (.pdf, .docx, .png, links de Drive) na plataforma.
2. **Fila de Tarefas (Task Queue):** O backend enfileira as requisições. O worker processa **no máximo 5 tarefas simultâneas**.
3. **Conversão e OCR:** O arquivo original é limpo e convertido para um formato padronizado textual (`JSON`). Imagens ou PDFs não-selecionáveis passam por OCR (Google Vision / Tesseract / Gemini Pro Vision).
4. **Chunking Avançado:** O texto padronizado é particionado em pedaços (Chunks) semanticamente coerentes (ex: `RecursiveCharacterTextSplitter` com *overlap* de controle).
5. **Embedding e Indexação:** Passagem das strings convertidas pelo modelo de *Embedding* configurado, gravando-os num Vector Store (Fazemos a separação de *namespaces* ou criação de `faiss_index/<id_instancia>` isolados).
6. **Sinalização UI:** Sistema avisa o Dashboard (via Polling ou WebSocket) que a nova base do agente X "terminou de aprender".

### B. Processo de Resposta via WhatsApp (RAG em Tempo Real)
1. Cliente envia mensagem para o número da Instância #102.
2. `WPP-Manager` intercepta e manda via Webhook para a rota `/webhook/whatsapp` do motor FastAPI.
3. FastAPI carrega a base de vetores (Vector Store) **específica da Instância #102** (utilizando cache LRU em memória para não carregar o banco a cada mensagem).
4. Ocorre a **Busca Semântica** cruzando a dúvida do cliente com os Documentos Indexados.
5. O Prompt Mestre concatena: `Persona + Histórico Restrito do Usuário + Contexto Recuperado do RAG`.
6. LLM gera a resposta e a motor FastAPI delega de volta a `WPP-Manager` o envio da mensagem ao respectivo cliente final.

---

## 4. Esquema de Banco de Dados

A arquitetura sugere um banco de metadados relacional (Ex: PostgreSQL) e um banco Vetorial.

### Bancos Relacionais (Metadados do Sistema)

**Tabela `instances` (Instâncias do Cliente)**
- `id`: UUID (PK)
- `name`: String
- `phone_number`: String (Unique)
- `session_status`: Enum (CONNECTED, DISCONNECTED)
- `system_prompt`: Text
- `vector_store_path_or_id`: String (Referência ao vetor indexado desta instância)

**Tabela `learning_files` (Rastreamento de Aprendizado)**
- `id`: UUID (PK)
- `instance_id`: UUID (FK)
- `source_type`: Enum (UPLOAD, G_DRIVE, TEXT)
- `raw_path_or_url`: String
- `status`: Enum (PENDING, PROCESSING, COMPLETED, FAILED)
- `error_log`: Text
- `uploaded_at`: Timestamp

**Tabela `chat_history` (Histórico de Conversas com o Agente)**
- `id`: UUID
- `instance_id`: UUID (FK)
- `user_phone`: String (Número pessoal do cliente acionando o bot)
- `role`: Enum (USER, ASSISTANT)
- `content`: Text
- `timestamp`: Timestamp

### Banco Vetorial (Vector Store)
Para o isolamento dos dados dos múltiplos inquilinos sem sobreposição:
- **Se Arquivos Físicos (FAISS/ChromaDB):** 1 diretório isolado por instância (`/indexes/instance_{UUID}/`).
- **Se Cloud (Pinecone/Qdrant):** 1 Collection ou Namespace por Instância (Ex: `namespace="instance_uuid"`).

---

## 5. Melhores Práticas de IA e Escalabilidade

1. **Gestão do Cache dos Índices (RAM Guard):** Com 500 ou mais usuários o carregamento do `FAISS` ou `Chroma` inteiro na RAM não é viável. Utilizar um **Mecanismo de LRU Cache (Least Recently Used)** no Python: mantendo quente apenas os índices dos 100 clientes que interagiram nos últimos x minutos. Carregar do disco interações em clientes adormecidos.
2. **Limitador de Paralelismo (Rate Limiting Seguro):** Ao indexar documentos via embeddings da OpenAI ou Gemini API, utilizar `asyncio.Semaphore(5)` ou `Redis Queue (RQ/Celery)` com `max_workers=5`. Isso garante que se 50 usuários apertarem "Aprender base" simultaneamente, o processamento respeite o *throughput* seguro evitando bloqueios e banimentos por `TooManyRequests 429`.
3. **Conversão Unificada (JSON Estruturado):** Independentemente da fonte (txt, link, pdf, ocr_image), padronizar um JSON intermediário em disco como `{"doc_id": "x", "content": "teor do texto limpo", "metadata": {"source": "site/pdf/pagina4"}}`. A IA consome isso universalmente durante o chunking, facilitando a limpeza se a Extração não ficar perfeita.
4. **Isolamento e Segurança (Data Privacy):** Nunca misturar IDs vetoriais na mesma chave sem *namespace* forte. Isso previne que a IA do "Cliente A" acidentalmente responda citando dados privados da empresa do "Cliente B" caso ocorra uma colisão semântica.
5. **Observabilidade e Logs Míticos:** O processamento agendado por upload precisa alimentar uma visualização dos LOGS no Dashboard (ex: "Processando arquivo X.PDF" -> "Falha no OCR da página 2... Ignorando"). Isso dará autonomia ao dono do agente saber o que funcionou sem chamar suporte técnico.

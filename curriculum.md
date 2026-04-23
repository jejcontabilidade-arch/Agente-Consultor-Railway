# Experiência de Desenvolvimento - Agente JOTA (Consultor)

## Resumo Profissional do Projeto / Portfólio

**Projeto:** Agente JOTA / Agente Consultor
**Atuação:** Arquitetura de Software Sustentável, Integração de IA e Automação Multi-Tenant
**Modelo de Operação:** Sistema autônomo e altamente escalável para atendimento automatizado de condomínios e clientes no WhatsApp.

O projeto consistiu em construir não apenas um "bot de WhatsApp", mas um **orquestrador cognitivo em larga escala**. Através da arquitetura *Multi-Tenant* (Múltiplas Instâncias), foi possível projetar um ecossistema rodando sob **um único backend inteligente (Python + Node.js)** capaz de operar dezenas de contas de WhatsApp em paralelo de maneira rigorosamente isolada, onde as bases de dados e memórias não se misturam.

---

## Stack Tecnológico Dominado

- **Backend e API:** Python 3 (FastAPI, Uvicorn, Asyncio, Pydantic)
- **Integração e Filas:** Node.js, Biblioteca `@whiskeysockets/baileys` (Conexão WebSocket WPP), RQ (Redis Queue) e chamadas em Background.
- **Inteligência Artificial (RAG):** LangChain (v0.3), FAISS (Vector Store local), OpenAI GPT (LLMs), Embeddings e Modelos de ranqueamento cruzado (BM25, FlashRank, Docling).
- **Processamento de Dados e Cloud:** Google Drive API (Ingestão automática de documentos), OCR e Visão Computacional.
- **Bancos de Dados:** SQLite (com múltiplos contêineres e isolamento por inquilino).
- **Gerenciamento de Processos (DevOps):** PM2 (`ecosystem.config.js`), orquestração assíncrona, ambiente de terminal (PowerShell/WSL).

---

## Principais Realizações e Entregas de Alto Nível

### 1. Arquitetura Orientada a Microsserviços
Divisão e refatoração do sistema monolítico original para um ecossistema com instâncias auto-recuperáveis e isoladas, divididas pelo gerenciador **PM2**:
- **`jota-fastapi`**: Cérebro da IA, servidor da WEB (Painel RAG) de alta velocidade. 
- **`jota-wpp-manager`**: Motor especializado no NodeJS em captar o túnel WebSocket com servidores do WhatsApp. Focado em "pescar" a mensagem e lançar imediatamente um Webhook para o Python, sem risco de gargalo.
- **`jota-rq-worker`**: *Worker* assíncrono para abstrair as tarefas lentas de processamento e treinamento RAG de OpenAI. A interface de interação nunca congela quando o Agente JOTA precisa treinar megabytes de material novo.

### 2. Motor de Recuperação e Geração de IA Avançado (RAG)
- Criação e governança de um **subsistema offline vetorizado por projeto**, utilizando o FAISS-CPU localmente para poupar custos corporativos em buscas milionárias em vetores na nuvem.
- Construção de mecanismo dinâmico para leitura e segmentação de documentação (TXT, PDFs, Planilhas), puxando o conteúdo via nuvem usando autenticação OAuth2 do Google Drive, formatando textos longos com "Sentence Transformers", com o índice de cada instância de inteligência protegido por travas em *threading*.
- Design inteligente com camada de Cache em Memória (`LRUCache`), servindo buscas posteriores de conhecimento de 4x a 10x mais rápido. 

### 3. Segurança e Confiabilidade da Operacionalização
- **Gerenciador Multi-Database Privado:** Desenvolvimento de lógica relacional híbrida. O sistema constrói e roteia um novo arquivo SQLite (`chat_history_X.db`) dinamicamente sob demanda sempre que um novo inquilino escaneia um QR Code.
- Garantia de que Prompts Sistemáticos e Limites de atuação da Inteligência obedeçam rigidamente as diretrizes criadas pela sua respectiva sub-instância de condomínio.

---

## Habilidades Fortalecidas e Diferenciais

- **Capacidade Analítica:** Proficiência absoluta em debugar vazamentos lógicos entre camadas de microsserviços comunicantes via HTTPs locais (A injeção do tráfego Node -> API Python via Webhook).
- **Compreensão Fina do Multiprocessing:** Expertise na gestão crítica de ambientes Python isolados convivendo com instâncias Windows/WSL no gerenciamento pesado de filas (RQ) sem *deadlocks*.
- **Visão de Produto Escalável:** Criação de arquiteturas robustas em estado-da-arte, priorizando o custo nulo recorrente ao optar por tecnologias como *Local Vector Stores* e roteamento em PM2 grátis no lugar de componentes caríssimos engessantes (como PaaS na AWS para DB de vetores simples).

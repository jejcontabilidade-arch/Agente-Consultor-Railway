# Análise Profunda do Sistema: Agente JOTA (Mult-Instâncias)

*Status do Documento: AS-BUILT (Atualizado pós-migração PM2 e Filas Redis)*

Com base na arquitetura definitiva do **AgenteConsultor**, elaboramos este relatório detalhando a arquitetura atualizada para altíssima escala e estabilidade contra travamentos.

---

## 1. Arquitetura Geral do Sistema (Multi-Tenant & Tarefas em Fila)

O sistema foi transformado de uma estrutura "single-tenant" monorolítica para um modelo "multi-tenant distribuído". Com um único servidor físico ou virtual, o sistema consegue hospedar vários "Agentes Condominiais" independentes sem mistura de dados e sem travar em processamentos simultâneos.

O Isolamento Total de cada Instância compreende:
- Banco de dados próprio para histórico de chat (`chat_history_{id}.db`).
- Banco vetorial focado em consulta local (`faiss_index_{id}`).
- Uma sessão independente de WhatsApp gerenciada na memória Node.js/Baileys.
- Configuração de _Prompt de Sistema_ apartada no banco de dados Master (`instances.db`).

Para não misturar as tarefas nem travar conexões, a arquitetura agora é trifásica (Orquestrada pelo **PM2** via `ecosystem.config.js`):

1. **Servidor API Web (`jota-fastapi` / `main.py`):** Motor principal (Uvicorn porta 5001). Escuta webhooks de WhatsApp, exibe o painel de administração e repassa mensagens normais para a AI responder. Qualquer tarefa longa é delegada para o Worker.
2. **Filtrador de Tarefas (`jota-rq-worker` / `worker.py`):** Processo em background puro atrelado ao **Redis**. Fica permanentemente ouvindo uma fila para realizar o escaner massivo de RAG e Embeddings do Google Drive, assim o tráfego do WhatsApp nunca atrasa.
3. **Serviços de Conexão Nativos (`jota-wpp-manager` / `server.js`):** Processo em NodeJS (Porta 8080). Emula o antigo Evolution. Ele abstrai WebSockets do WhatsApp Web. Recebe as conversas limpas e ejeta como requisições REST POST (Webhook) para o Motor DB/Python, blindado agora com **Tolerância a Falhas Múltiplas** (Retry + Exponential Backoff).

---

## 2. Engrenagens Críticas Atualizadas

### `src/webhook.py` e `src/bot.py`
A interface por onde as mensagens do WhatsApp entram. Processam Textos, Imagens (OpenAI Vision), Áudios (Whisper) e Docs.
- **Micro-Bloqueio de Fila:** Continua usando `asyncio.Lock` por Usuário. Evita clonagem de chat. Se o usuário digitar 5 vezes num ataque ansioso, ele retém as mensagens sequenciais.

### `src/rag.py` (Conhecimento Múltiplo e Defesa Anti-Corrupção)
É o núcleo pensante RAG (_Retrieval-Augmented Generation_).
- Usa **Hybrid Search**: O motor conjuga indexação local lexical (`BM25Okapi`), sintática e semântica com Rerank FlashRank no final.
- **Proteção I/O em Threads (Disk Lock):** Implementamos um sofisticado `threading.Lock()` segmentado por Instância (`_get_io_lock(instance_id)`). Isso bane perigosamente a corrupção do disco caso dois ou mais locatários simultâneos leiam do FAISS enquanto o Worker principal reindexa PDFs atualizados deles. A memória também é otimizada sob cache modular Rápido (`cachetools.LRUCache`).

### Painel Web e Dashboard (`src/api/dashboard_api.py` & `src/ui/index.html`)
- **Tolerância de FrontEnd:** Toda operação UI carrega _Try/Catch_ polido. Se o `jota-fastapi` reiniciar por um _hot-reload_ no servidor, o navegador dos gerentes do condomínio piscará "Reconectando..." mas não perderá a renderização (Polling inteligente de API de Status).
- Delegação imediata: Quando o usuário aperta "Extrair Google Drive", o Backend agora submete `BackgroundTasks` pro Redis, ao invés de atrelar e enforcar o Server Python em `threading` bruto global.

---

## 3. Caminho da Nova Automação

1. **O Gatilho Constante PM2:**
   O Servidor liga os 3 componentes de uma só vez (ignorando CMDs visíveis caso utilize o pythonw.exe do ecosistema final).
2. **A Conversação sem Perdas:**
   *Celular > Node.js (wpp-manager)*. Se o servidor Python falhar neste décimo de segundo (estiver reiniciando por exemplo), o Node.js **aguarda e repete o Webhook** (3x backoff loop) para assegurar que o evento não suma.
3. **Indexação Delegada Automática:**
   Arquivos vindos do condomínio ou do Google Drive vão pro Redis (`rq_worker`) e ficam aguardando a CPU baixar, lendo calmamente centenas de laudas e só retornando ao final do ciclo a confirmação para a UI.

> [!TIP]
> A implementação da dupla arquitetura `BackgroundTasks` + `pm2` foi essencial porque permite atualizações ou reiniciamentos rápidos de parte específica do bot (`jota-wpp-manager`, se a atualização fosse na lib baileys) sem afetar processamentos vitais de inferência IA do FastAPI!

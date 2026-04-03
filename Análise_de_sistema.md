# Análise Profunda do Sistema: Agente JOTA (Mult-Instâncias)

Com base na leitura e análise estrutural do código-fonte do **AgenteConsultor**, elaboramos este relatório detalhando a arquitetura, as lógicas de funcionamento, a automação e como as engrenagens se conectam.

---

## 🏗️ 1. Arquitetura Geral do Sistema (Multi-Tenant)

O sistema foi transformado de uma estrutura "single-tenant" para "multi-tenant" (Múltiplas Instâncias). Isso significa que, com um único servidor rodando, o sistema consegue hospedar vários "Agentes Condominiais" virtuais independentes (ex: Real Paris, Verdes Mares).

Cada Instância possui **isolamento total**:
- Um banco de dados próprio para histórico de chat (`chat_history_{id}.db`).
- Um banco vetorial próprio de conhecimento (Embeddings FAISS em `faiss_index_{id}`).
- Uma sessão independente de WhatsApp (gerenciada por Node.js/Baileys).
- Uma configuração de _Prompt de Sistema_ (comportamento da IA) separada.

A arquitetura é dividida em dois grandes "motores":
1. **Motor Python (Backend AI & Painel):** Escrito em FastAPI (Porta 5001/5000), gerencia os neurônios da IA, RAG, Webhooks e a interface de Dashboard de gerenciamento.
2. **Motor Node.js (`wpp-manager`):** Executa em background (Porta 8080) usando a biblioteca Baileys. Ele cria sessões virtuais do WhatsApp Web sem a necessidade de abrir um navegador pesado, mantendo as conexões nativas.

---

## ⚙️ 2. Lógica de Funcionamento e Arquivos Principais

### `main.py`
É o ponto de entrada da aplicação.
- **Função:** Inicializa os bancos de dados de todos os clientes/instâncias de forma preventiva.
- **Automação:** Ele invoca silenciosamente como um sub-processo o `server.js` do Node.js (na pasta `wpp-manager`). Se a aplicação crashear ou for finalizada (Ctrl+C), ele encerra a árvore de shell do Node amigavelmente para evitar processos zumbis na memória.
- Sobe o servidor web **Uvicorn** rodando o `src.webhook:app`.

### `src/webhook.py`
A interface por onde as mensagens do WhatsApp entram.
- **Função:** Expõe a rota `/webhook/{instance_id}`.
- Sempre que o WPP-Manager (Node) recebe um zap novo de um cliente, ele lança um webhook pra cá.
- Realiza sanitização: descarta logo de cara mensagens enviadas pelo próprio robô (`fromMe=True`), recusa pacotes sem dados, decodifica mídia em base64 e despacha o conteúdo usando uma fila (`BackgroundTasks`) assíncrona para não travar quem mandou o webhook.

### `src/bot.py` (O Cérebro Operacional Médio)
Onde o evento bruto do whatsapp torna-se inteligência.
- O Bot processa os tipos de input: **Textos, Imagens, Áudios e Documentos (PDFs)**.
- **Bloqueio de Fila:** Cria uma "variável de locação" (Lock Assíncrono com limite global de 500 usuários) para garantir que se o usuário mandar 5 zaps num segundo, o bot processem as mensagens em fila ordenada sem bugar a memória do RAG.
- **Imagens:** Transforma as fotos em Base64, salva temporariamente e usa `src.vision` para pedir ao modelo de visão (Visão Múltipla AI) que a descreva antes de injetar na conversa.
- **Áudios:** Salva áudios .ogg na pasta `temp/`, usa Whisper (`src.stt`) para transformar voz em texto, e envia para a fila de texto dizendo "🎤 *Ouvi seu áudio:*".
- **Documentos:** Baixa o doc, usa um OCR/Extração em `src.document_processor`, lê as primeiras paginas e entrega para o RAG responder dúvidas sobre o pdf!
- Executa também comandos de engenharia no próprio chat: `/rebuild` e `/refresh` reconstruindo as memórias.

### `src/rag.py` (A Alma de Inteligência - "Retrieval-Augmented Generation")
É o script mais complexo. Não é apenas enviar pro ChatGPT, tem pipeline pesado de busca lógica.
- Utiliza **Hybrid Search** para precisão máxima: 
  1. Primeiro converte a pergunta do usuário para as melhores variações jurídicas e de busca.
  2. Bate na busca semântica FAISS (Baseado no significado da palavra).
  3. Bate no índice `BM25Okapi` (Busca lexical / exata por palavras-chaves).
  4. Junta e remove repetições e submete a um **FlashRank** local (`ms-marco-MiniLM-L-12-v2`).
- **Respeito com Dinheiro:** O `rag.py` tem regras pesadas `if top_n` forçado para que "arquivos de finanças/memória_financeira" SEMPRE ganhem precedência no rank pra garantir que respostas financeiras nunca sejam puladas pelos rerankers gringos.
- Usa **Singletons**: VectorStores ficam em RAM cache (`_vs_cache`). Custa muita RAM gerenciar multi-instâncias, então ele invalida apenas a instância recarregada pra não encarecer a máquina virtual de produção.

### `src/whatsapp_client.py` 
A interface SDK. Em vez de o python criar websockets com o Baileys, ele manda Requests (GET/POST) HTTP usando a lib assíncrona `httpx` para comunicar com o `wpp-manager`. Assim eles operam em micro-serviços. Lê status, desloga e envia mensagens pra lá.

### Painel (Dashboard / UI) - `src/api/dashboard_api.py` & `src/ui/index.html`
- A função serve todas as telas (Configuração, Monitor de Logs, Conexões de WhatsApp).
- Quando você clica em "Mudar Instância" pelo menu, você altera um Token globalmente ou de sessão gerando as visões adaptadas apenas e puramente para a FAISS desta nova view, garantindo segurança (cliente A não ver dados do B).

---

## 🤖 3. Como se comporta a Automação do Sistema?

1. **Ativação e Gatilho Inicial:**
   O sistema é um Listener. Ao entrar no dashboard e ler o QR Code da aba instâncias, o `wpp-manager` acorda, cria as chaves de whatsapp no celular e fica na escuta persistente de bateria.

2. **Caminho da Mensagem:**
   Um condômino digita: *"Quero a segunda via do boleto"*.
   *Celular > Node.js (wpp-manager) > POST Webhook (FastAPI: porta 5000) > `webhook.py` analisa JSON base64 e despacha > `bot.py` aplica Lock nesse Condômino, puxa histórico de DB local >  `rag.py` cria 2 formatações da busca > `rag.py` busca no Vector FAISS os boletos/infos sobre a tesouraria local isolada dele > ChatGPT avalia documentos cruciais e formata uma resposta enxuta > `whatsapp_client.py` manda um POST HTTP de volta > Node.js > Celular do Usuário.*

3. **Reindexação Automática:**
   Em `main.py` roda uma task temporizada pelo script `src.scheduler` (a cada X horas), que engatilha o método `build_brain`. Esse método apaga conhecimentos desatualizados e relê tudo para manter os condomínios engatilhados com as atas recentes baixadas do Drive sem o dono da agência intervir.

> [!TIP]
> A implementação do `asyncio.Lock` restrito a uma chave de UID resolve o problema crítico clássico ("usuário ansioso manda 5 mensagens e responde 5 vezes"). Isso força o bot a responder compassadamente, garantindo que a Memória do Chat na DB mantenha a cronologia.

> [!IMPORTANT]
> Note The Memory Optimization Limitation: Em `bot.py`, existe a trava limitadora global `_USER_LOCKS_MAX = 500`. Se sua aplicação hospedar dezenas de condomínios com mais de 500 usuários ativos "simultaneamente ou recém ativos", uma das sessões poderá resetar. Isso está correto para estabilidade temporária, mas numa escalada massiva será interessante usar o Redis para manter a lock flag.

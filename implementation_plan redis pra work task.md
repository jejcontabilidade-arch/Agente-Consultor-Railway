# Substituição da Fila Redis por Fila Nativa Assíncrona no Windows

Esta implementação visa resolver a incompatibilidade da biblioteca `rq` (Redis Queue) no Windows e remover a dependência de um servidor Redis externo (Memurai/WSL), tornando o Agente JOTA 100% nativo em Windows.

## User Review Required
> [!IMPORTANT]
> A remoção do Redis significa que as tarefas enviadas para segundo plano (como processamento de dezenas de mensagens por segundo do WhatsApp) residirão na memória RAM do processo FastAPI. Se o servidor for reiniciado bruscamente, as tarefas que estavam aguardando na fila de memória serão perdidas. No entanto, para o cenário do WhatsApp com webhook, o Baileys costuma entregar novamente se não houver processamento, e o ganho de estabilidade no Windows compensa essa troca. 
> Por favor, aprove o plano abaixo para eu começar as alterações.

## Proposed Changes

### Queue Manager e Worker
Nós iremos eliminar a necessidade de um processo Worker separado (o que causava o erro do `fork`) e integrar tudo ao ciclo de vida do próprio servidor principal (FastAPI).

#### [MODIFY] `src/webhook.py`
- Adicionaremos uma `asyncio.Queue` local configurada durante o evento de `@app.on_event("startup")`.
- Criaremos a função `worker_task` que consumirá os itens dessa fila respeitando um nível de simultaneidade seguro (ex: `Semaphore(5)` ou 5 worker threads coroutines rodando simultaneamente), de forma a evitar Rate Limit da OpenAI.
- O endpoint `/webhook/{instance_id}` irá jogar as tarefas (`msg_to_process`) diretamente nessa memória `async_queue.put(...)` rapidamente e retornar HTTP 200, exatamente como o Redis fazia.

#### [DELETE] `src/queue_manager.py`
- Excluiremos o arquivo que usava a biblioteca `rq` baseada em Redis.

#### [DELETE] `src/worker.py`
- Excluiremos o arquivo que controlava o _jota-rq-worker_.

### Process Manager e Dependências

#### [MODIFY] `ecosystem.config.js`
- Removeremos o bloco referente ao `jota-rq-worker` do PM2, de forma que o `pm2 start ecosystem.config.js` inicie apenas o Backend FastAPI e o Node WPP Manager.

#### [MODIFY] `requirements.txt`
- Removeremos os pacotes `rq` e `redis`.

## Open Questions

> [!TIP]
> **Ativação de Skills Realizada!** 🧠
> Li e carreguei para minha memória de contexto as rotinas de **LangChain/LangGraph Agent Development** e **Backend Feature Development**. Estamos prontos para usar essas arquiteturas e melhorar seu sistema RAG (Retriever-Augmented Generation) do JOTA!
>
> Você aprova que eu efetue a limpeza do Redis e implemente o sistema de filas nativas no back-end primeiro, antes de começarmos a mexer no código do RAG propriamente dito?

## Verification Plan

### Manual Verification
1. Subir o sistema via pm2 sem o Redis ativo.
2. Injetar mensagens de texto como teste via WhatsApp.
3. Observar os logs para confirmar que a `asyncio.Queue` captura e enfileira a execução da mensagem de forma limpa, sem estourar o limite de conexões.

# Avaliação Periódica do Sistema - Agente JOTA (Consultor)

**Data da Avaliação:** 20 de Abril de 2026

**Sistema:** Agente Consultor
**Instâncias:** Agente JOTA Instâncias Múltiplas (Multi-Tenant)

Esta avaliação analisa o estado atual do sistema, sua arquitetura, fluxos de trabalho e aponta áreas críticas de melhoria visando maior estabilidade, escalabilidade e manutenibilidade.

---

## 1. Arquitetura e Orquestração (PM2, FastAPI, Baileys)

**Ponto Forte:**
O uso de uma arquitetura baseada em microsserviços (FastAPI cuidando do LLM/RAG e Node.js/Baileys gerenciando o WhatsApp via WebSocket) é a abordagem correta para separar gargalos de I/O de rede do carregamento pesado de embeddings. O uso do PM2 facilita manter os processos no ar.

**O que melhorar:**
- **Inconsistência no PM2:** O `ecosystem.config.js` atual declara apenas o `jota-fastapi` e o `jota-wpp-manager`. O motor de processamento em fila (`worker.py` para tarefas assíncronas como o treinamento de documentos no FAISS) aparenta não estar orquestrado automaticamente pelo PM2, causando a sensação de que o treinamento "trava" ou nunca finaliza se não for rodado manualmente.
- **Portabilidade:** Atualmente o sistema roda nativamente dependendo do PM2 via Node/Windows. Usar um `docker-compose.yml` encapsulando Redis, Node (Baileys) e Python (FastAPI + RQ) padronizaria a implantação em qualquer VPS ou plataforma Cloud (ex: Railway), fugindo da dependência estrita do Windows/WSL.

---

## 2. Filas de Processamento e Redis no Windows

**O Problema (Visto em falhas recentes):**
O sistema adota filas assíncronas para processamentos pesados. Trabalhar com Redis e o módulo `multiprocessing`/`rq` nativo do Python no Windows costuma gerar diversos problemas e crashes de contexto (como o `ImportError` ou falhas de *forking*).

**Soluções Sugeridas:**
1. **Ambiente:** Migrar a execução do backend Redis + Worker 100% para dentro do WSL2 (quando em Windows) ou utilizar o **Memurai** (port do Redis nativo do Windows).
2. **Alternativa Async:** Substituir o uso do RQ/Redis para indexação por `BackgroundTasks` nativas do FastAPI combinadas com `asyncio`, ou utilizar ferramentas como `Celery` com o broker `RabbitMQ`. Se o fluxo puder ser mantido numa mesma *thread pool* do FastAPI em vez de processos separados problemáticos no Windows, será mais estável rodando localmente.

---

## 3. Banco de Dados e Vetorização (SQLite + FAISS)

**Estado Atual:**
O sistema usa Múltiplos bancos de dados SQLite para as instâncias (`instances.db`, `chat_history.db`, etc) e armazena os embeddings offline via FAISS (`faiss_index_*`).

**O que melhorar:**
- **Lidando com Concorrência no SQLite:** O SQLite trava o arquivo (`database is locked`) em altas taxas de leitura/escrita. Com a proposta de "altamente escalável", se muitas pessoas enviarem mensagens num intervalo curto para o WhatsApp, o banco de dados falhará.
  - *Sugestão:* Migrar o banco de dados principal (Instâncias, Configurações, Permissões) para um **PostgreSQL**.
- **Travas no RAG (FAISS):** O `README` pontua o uso de `threading.Lock` para evitar corrupção do arquivo `.faiss`. Isso funciona apenas em *single-worker*. Se o sistema for escalado para múltiplas threads de Processamento via PM2 ou contêineres, o Lock falhará e o índice se corromperá.
  - *Sugestão:* Mudar o Vector DB para um serviço dedicado que trate paralelismo nativamente, como o **Qdrant** (local via docker) ou **Pinecone** (nuvem).
- **Indexação Local Dinâmica e Duplicação:** Foi reportado recentemente problemas na indexação do arquivo `correcoes_whatsapp.md` (Aprender Local). O atual pipeline precisa garantir que a atualização pontual (*upsert*) não recrie o índice do zero e sim injete o novo documento. Ter identificações únicas por chunk vetorial (ID) para exclusão e atualização evita lixo nos chunks, melhorando as respostas e impedindo repetições.

---

## 4. Segurança e API de Upload

**Estado Atual:**
Recentemente observou-se problemas de autorização (`401 - Token ausente`) na rota `/api/upload`. Isso acusa que os middlewares de JWT ou as chamadas de API do frontend para o backend não estão alinhadas no envio do header `Authorization`.

**O que melhorar:**
- Revisar criticamente o fluxo de autenticação do painel (geralmente envolvendo `sessionStorage`/`localStorage` e interceptors do Axios).
- Implementar o padrão `Bearer: <token>` consistentemente em todas as rotas restritas via FastAPI dependencies.
- Reforçar o tratamento de exceções de permissão para devolver respostas de erro bem estruturadas em vez de falhar o processo do Uvicorn no log.

---

## 5. Observabilidade, Logs e Tratamento de Erros

**Estado Atual:**
Arquivos isolados pontuais, como `push_error.txt`, `push_output.txt` e `logs.txt`, além dos logs crus gerados no terminal pelo PM2.

**O que melhorar:**
- O sistema é multi-tenant. Identificar de *qual* instância ocorreu uma falha nas centenas de logs flutuantes do PM2 pode ser um pesadelo.
- **Sugestão:** Implementar a biblioteca genérica de log (ex: `Loguru`) e gravar os *traces*, formatando com o ID da Instância sempre antes da mensagem.
- Adicionar uma camada de Observabilidade como **Sentry** na aplicação de produção, o que informará remotamente os gargalos silenciosos do sistema do que ter de ler arquivos de texto.

---

## Resumo das Prioridades de Próximos Passos (Ação Recomendada):

1. **Alta Prioridade:** Adicionar a configuração do `worker.py` (ou script equivalente de processamento de fila) no `ecosystem.config.js` com reinício automático, caso ele ainda use processamento separado.
2. **Alta Prioridade:** Resolver definitivamente as injeções de contexto do Windows ao rodar bibliotecas Multiprocessing do Python, ou validar o setup de fila do Redis Windows (WIP).
3. **Média Prioridade:** Validar e padronizar middlewares de Frontend/Backend (Upload falhando por token JWT).
4. **Média Prioridade:** Iniciar a conversão aos poucos do banco de dados relacional principal de SQLite para PostgreSQL para suportar as requisições massivas citadas no *pitch* do projeto.
5. **Baixa Prioridade:** Empacotar tudo no `docker-compose.yml` para se ver livre para rodar em nuvens, como AWS, Railway ou Vercel/Render com facilidade.

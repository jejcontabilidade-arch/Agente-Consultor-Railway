# Tarefas: Deploy Cloud Native (Railway)

- [x] **1. Dockerizar a API Python (FastAPI)**
  - [x] Criar `Dockerfile` na raiz de `AgenteConsultor/`.
  - [x] Adicionar dependências (`redis`, `asyncpg`, `psycopg2-binary`) no `requirements.txt`.
- [x] **2. Dockerizar o Gateway WhatsApp (Node.js)**
  - [x] Criar `Dockerfile` na pasta `AgenteConsultor/wpp-manager/`.
  - [x] Garantir que o `package.json` possui os scripts de start apropriados.
- [x] **3. Preparar Variáveis de Ambiente (.env)**
  - [x] Configurar a leitura de `REDIS_URL` e banco de dados para suportar a conexão com a nuvem da Railway.
- [x] **4. Estruturar Deploy na Railway**
  - [x] Arquivos baseados em Cloud Native prontos para as duas aplicações.
- [ ] **5. Commit e Push**
  - [ ] Enviar as alterações para o repositório `Agente_Consultor_3.3`.

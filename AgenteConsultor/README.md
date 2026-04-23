# 🤖 Agente JOTA - Sistema Multi-Tenant Inteligente

O **Agente JOTA** é um assistente de inteligência artificial (IA) avançado e de atendimento no WhatsApp, construído especificamente para escalar. Essa plataforma funciona no modelo *Multi-Tenant* (Múltiplas Instâncias), o que significa que o sistema roda **um único backend inteligente (Python + Node)**, mas é capaz de gerenciar **inúmeras contas do WhatsApp de condomínios independentes simultaneamente**, isolando completamente os seus dados, memórias e personalidades.

---

## 🚀 Como Rodar o Projeto (Nova Arquitetura Estável)

O projeto foi migrado para um ambiente robusto regido pelo **PM2** e filas **Redis (RQ Worker)**, impedindo gargalos em tarefas pesadas (como reindexação e leitura de embeddings).

**Pré-requisitos:**
- [Node.js e PM2](https://pm2.keymetrics.io/) instalados globalmente (`npm install -g pm2`).
- [Redis Server](https://redis.io/) ativo na máquina ou rodando via WSL/Docker.
- Ambiente Python configurado (`venv`) com todas dependências (`pip install -r requirements.txt`).

1. **Abra o terminal e acesse a raiz do projeto:**
   ```powershell
   cd AgenteConsultor
   ```

2. **Garanta que o Servidor Redis está rodando:**
   *(O Redis é obrigatório para processamento assíncrono das filas do AI Worker).*
   ```bash
   redis-server
   ```

3. **Inicie Todos os Serviços via PM2:**
   O arquivo `ecosystem.config.js` está preparado para ligar automaticamente as três camadas do projeto (FastAPI, Webhook Manager e RQ-Worker).
   ```powershell
   pm2 start ecosystem.config.js
   ```

4. **Para checar o status e logs do sistema:**
   ```powershell
   pm2 logs
   # ou
   pm2 status
   ```

5. **Acesse o painel pelo seu navegador:**
   **`http://localhost:5001`**.

---

## 🏗️ Estrutura de Microsserviços e Componentes

A plataforma agora atua subdividida em três processos independentes orquestrados pelo PM2:

1. **`jota-fastapi` (`main.py`)**: 
   Servidor do Painel Web de UI, Banco de Dados SQLite, e API de Administração RAG. Roteia requisições do gestor e envia tarefas demoradas para a Fila do Redis.
2. **`jota-wpp-manager` (Node.js - `server.js`)**: 
   Mantém a lib `@whiskeysockets/baileys` rodando constantemente para múltiplas instâncias de WhatsApp localmente através de Websockets, despachando `messages.upsert` de forma super ágil para o backend via chamadas POST. Possui tolerância a falhas na entrega (retry + backoff).
3. **`jota-rq-worker` (`worker.py`)**:
   Trabalhador focado somente em pescar as tarefas de fila (RAG e indexação do OpenAI) e mastigá-las em plano de fundo sem travar a interface visual nem a recepção do servidor REST de WhatsApp.

---

## 🧠 Arquitetura: Cérebros, Instâncias e Aprendizado

A verdadeira força do Agente JOTA está na arquitetura isolada do seu conhecimento e no seu núcleo inteligente baseados em **RAG** (*Retrieval-Augmented Generation*). Ele não é um agente de regras fixas, ele é um **agente cognitivo** que aprende com os documentos que você envia.

### 1. Sistema de Instâncias Isoladas (Multi-Tenant)
- Cada condomínio ou projeto é registrado no painel como uma nova **"Instância"**.
- Ao criar uma instância real, o Agente a isola computacionalmente, de modo que cada instância possa escanear **o seu próprio QR Code**, enviar **as suas próprias mídias e documentos** e utilizar **os seus próprios tokens e arquivos credenciais**.
- O sistema intercepta mensagens de qualquer WhatsApp rodando, detecta automaticamente o "Dono da Instância" e roteia a resposta para o *cérebro* correto mediante o ID.

### 2. Memória e Segurança
- O histórico curto/médio é separado em bancos de dados distintos.
- **Data Locks Concorrentes:** Toda leitura ou gravação pesada de metadados FAISS é estritamente travada por `threading.Lock` para impedir corrupção das partições do conhecimento caso múltiplas mensagens RAG entrem paralelamente.
- O Frontend é tolerante a falhas, com painéis se reconectando sozinhos em micro-quedas através do mecanismo de polling inteligente.

### 3. O "Cérebro" de Aprendizado e o RAG (Conhecimento Profundo)
- **Alimentação (Google Drive):** Cada instância possui uma vinculação ao ID de uma Pasta do seu Google Drive.
- **Processamento:** Quando você clica em "Treinar", o RQ-Worker entra em ação via `BackgroundTasks` e faz Segmentação dos arquivos.
- **Cache Rápido (LRUCache):** Os vetores em disco (`faiss_index_ID`) ficam em uma memória Cache dinâmica LRU para responder perguntas quase que instantaneamente após a primeira consulta.

### Prompts de Sistema
Moldagem do Agente: Nome fictício, tom de voz ou limitações de respostas separadas por instância.

---

## ⚙️ Como Operar a Plataforma

1. **Instâncias:** Inicie clicando em "+ Nova Instância". Geração do perfil isolado. 
2. **Contexto Ativo:** Sempre que você for operar o Agente JOTA, na tela principal das instâncias, clique em `Selecionar Mudar Contexto`. Isso é imperativo!
3. **Credenciais OpenAI & Drive:** Navegue pelo menu e adicione suas chaves Secretas da OpenAI e o ID da pasta.
4. **Alimentando o Cérebro:** Acesse a Indexação de Arquivos RAG e clique no Botão "Importar do Google Drive e Atualizar Cérebro FAISS".
5. **Automação Disparada:** Vá até "WhatsApp Connect (QR Code)" e escaneie. 

A partir do momento que registrar *"Conectado!"* na cor verde, está finalizado e pronto! O seu Agente está online atuando com a máxima estabilidade corporativa proporcionada pelas filas de background + Nodejs autônomo.



Como Ligar:
Basta buscar no seu Windows Explorer e dar um clique duplo no arquivo local que já configurei para você aí na raiz do projeto:

Processo manual por terminal:

entrar no diretorio certo: cd/AgenteConsultor
ativar o ambiente virtual: venv\Scripts\activate
rodar com : python main.py

Processo pelo start.bat:

👉 start.bat   ou pelo terminal: .\start.bat

pm2 restart all
pm2 status
pm2 logs
pm2 stop all
pm2 start all
pm2 save
pm2 delete all



Ao executar este arquivo, ele ativará o PM2 e iniciará três serviços em background de forma silenciosa e resiliente (ou seja, se um deles cair, o PM2 religa automaticamente):

jota-fastapi: O seu servidor principal de IA (Python) e o Dashboard WEB.
jota-wpp-manager: O motor Baileys/Node.js que orquestra e dispara os WhatsApps.
jota-rq-worker: O processador de filas assíncrono que processa webhooks velozmente.
✅ Como verificar se está tudo online perfeitamente:
Se você quiser ver o "Console" com os códigos da matriz correndo (logs) e atestar de perto os processamentos assíncronos que fizemos trabalhando:

Abra um terminal/PowerShell na pasta do projeto.
Digite: pm2 status para ver se os 3 módulos aparecem verdinhos (online).
Digite: pm2 logs ou pm2 log jota-fastapi para poder espionar em tempo real todas as queries e ações acontecendo no servidor!
Para acessar o painel agora, basta abrir seu navegador em: http://localhost:8000 e fazer login com sua senha Master.

Pode apertar o Play! 🚀 Sugiro subir o Dashboard pelo http://localhost:8000, engatar o celular no QR Code, e mandar um /aprender @2025@j&j@ seguido da correção que você imaginar, pra ver o Async trabalhar ao vivo!
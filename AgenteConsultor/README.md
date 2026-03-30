# Agente Consultor - Telegram Bot + Google Drive RAG

Este bot do Telegram permite que você converse com os arquivos do seu Google Drive.

## 1. Configuração

### Pré-requisitos

- Python 3.8+ instalado.
- Conta no Google Cloud Plataform.
- Conta no Telegram.

### Passo 1: Credenciais do Google Cloud

1. Acesse o [Google Cloud Console](https://console.cloud.google.com/).
2. Crie um novo projeto.
3. No menu, vá em **APIs e Serviços** > **Biblioteca**.
4. Pesquise e ative a **Google Drive API**.
5. Vá em **APIs e Serviços** > **Credenciais**.
6. Clique em **Criar Credenciais** > **Conta de Serviço**.
7. Dê um nome (ex: `agente-drive`).
8. Após criar, clique na conta de serviço criada (no email dela).
9. Vá na aba **Chaves** > **Adicionar Chave** > **Criar nova chave** > **JSON**.
10. Um arquivo `.json` será baixado. Renomeie-o para `credentials.json`.
11. **IMPORTANTE**: Coloque o arquivo `credentials.json` dentro da pasta `AgenteConsultor` (junto com o `main.py`).
12. **COMPARTILHAMENTO**: Abra o arquivo `credentials.json`, copie o `client_email` e vá no seu **Google Drive**. Compartilhe a pasta que você quer que o bot leia com esse email.

### Passo 2: Token do Telegram

1. No Telegram, procure por `@BotFather`.
2. Envie `/newbot`.
3. Siga as instruções para criar o bot.
4. Ao final, ele te dará um **HTTP API Token**.
5. Abra o arquivo `.env` na pasta `AgenteConsultor`.
6. Cole o token na variável `TELEGRAM_TOKEN`.

## 2. Instalação e Execução

### Instalar dependências

Abra o terminal na pasta `AgenteConsultor` e execute:

```bash
pip install -r requirements.txt
```

### Rodar o bot

```bash
python main.py
ngrok http --domain=jota.realparis.ngrok.app 5000
```

## 3. Uso

- No Telegram, inicie uma conversa com seu bot (`/start`).
- Na primeira vez (ou quando adicionar arquivos novos), envie `/refresh` para o bot aprender o conteúdo da pasta.
- Depois, basta perguntar!



usando **doker** pra subir limpo: 



docker compose down -v
docker rm -f evolution_api evolution_postgres evolution_redis 2>$null
docker network rm agenteconsultor_evolution_network 2>$null
docker compose up -d
docker logs -n 200 evolution_api


Login com QR Code do WhatsApp na Inicialização – Implementação e Guia
📌 Visão Geral

Esta atualização permite que o sistema “Agente Consultor” verifique automaticamente o status da conexão do WhatsApp durante a inicialização.

Se a instância do WhatsApp não estiver conectada, o sistema irá automaticamente solicitar o QR Code à Evolution API e abri-lo no navegador padrão do usuário para escaneamento — reproduzindo a experiência do WhatsApp Web.

🛠 Plano de Implementação – Login com QR Code na Inicialização

O sistema agora verifica automaticamente a conexão com o WhatsApp ao iniciar.

Caso não esteja conectado, ele:

Obtém o QR Code da Evolution API

Gera um HTML temporário

Abre automaticamente o QR Code no navegador

🔧 Alterações Propostas
📦 Componente: Integração com Evolution API

[MODIFICAR] evolution.py

Adicionado get_connection_status()
→ Verifica se a instância está aberta/conectada.

Adicionado get_connect_data()
→ Recupera os dados de conexão, incluindo o QR Code em Base64.

🚀 Componente: Lógica de Inicialização

[MODIFICAR] bot.py

Atualizado run_bot() (evento de startup) para:

Verificar o status da conexão

Caso não esteja conectado, buscar os dados de conexão

Gerar um arquivo HTML temporário contendo o QR Code

Abrir automaticamente o arquivo no navegador utilizando o módulo webbrowser do Python

🔄 Funcionamento – Login Automático com QR Code

Agora o processo de conexão com o WhatsApp é totalmente automatizado.

Ao iniciar o sistema:

Ele verifica automaticamente se a instância está conectada

Se estiver conectada → o bot inicia normalmente

Se estiver desconectada → o navegador abre automaticamente com o QR Code

Esse comportamento replica o fluxo do WhatsApp Web.

🧱 Alterações Realizadas
1️⃣ Atualização do Cliente Evolution API

📄 src/evolution.py

Inclusão do método get_connection_status()
→ Verifica o estado atual da instância.

Inclusão do método get_connect_data()
→ Recupera o QR Code em Base64 da Evolution API.

2️⃣ Aprimoramento da Lógica de Inicialização

📄 src/bot.py

Modificação do run_bot() para realizar verificação de conexão no evento de inicialização.

Criação da função open_qr_code() que:

Gera um arquivo HTML temporário

Centraliza e estiliza o QR Code

Abre automaticamente no navegador padrão do sistema usando webbrowser

🧪 Como Testar
1️⃣ Certifique-se de que a Evolution API está em execução
docker compose up -d
2️⃣ Inicie o Bot
python main.py
3️⃣ Observe o Terminal

O sistema exibirá:

Verificando conexão com WhatsApp...

Se já estiver conectado:

WhatsApp já está conectado!

Se estiver desconectado:

Instância não conectada. Buscando QR Code...

Nesse caso, o navegador abrirá automaticamente exibindo o QR Code.

Após escanear com o celular, os logs deverão indicar conexão bem-sucedida e o sistema começará a receber mensagens.

✅ Plano de Verificação
🔎 Verificação Manual

Desconecte a instância na Evolution API (ou utilize um novo nome de instância).

Execute:

python main.py

Verifique se:

O navegador abre com o QR Code.

Após escanear, o sistema exibe “Connected” ou começa a receber mensagens.

🤖 Testes Automatizados

Foi adicionado o script:

📄 src/test_evolution.py

Esse script valida:

Detecção correta do status da instância

Recuperação adequada do QR Code

Exemplo de saída:
Verificando instância: WBO
Status: open
WhatsApp já está conectado!

A lógica de conexão foi validada com sucesso.

🎯 Resultado Final

✔ Verificação automática da conexão ao iniciar
✔ Recuperação automática do QR Code
✔ Abertura automática no navegador
✔ Fluxo de autenticação profissional
✔ Validação manual e automatizada

Memória de elefante ativada! 🐘🧠

O JOTA agora consegue lembrar das últimas 30 mensagens trocadas com você. Isso significa que ele não vai mais esquecer seu nome, seu bloco ou o que vocês acabaram de discutir.

O que eu fiz:

Recuperação Inteligente: O JOTA agora consulta o banco de dados antes de cada resposta para entender o contexto anterior.
Prompt Dinâmico: O histórico é enviado para o "cérebro" da IA, permitindo que ele responda coisas como: "Como eu disse antes..." ou "Sim, você mencionou que seu prato favorito é lasanha".

Como Executar Corretamente
Para que o sistema configure o Webhook corretamente, a ordem ideal é:

docker compose up -d (Inicia os serviços da API Evolution)
ngrok http --domain=jota.realparis.ngrok.app 5000 (Inicia o túnel. Certifique-se de que a URL gerada está no seu 
.env
)
python main.py (Inicia o bot e abre o Painel de Controle no navegador)

Reestruturação Profissional JOTA
Este plano visa transformar o projeto atual em uma aplicação robusta e profissional, com uma interface administrativa (Dashboard) completa para monitoramento em tempo real e configuração dinâmica.

Objetivos
Dashboard Premium: Interface moderna para ver logs, mensagens, status de conexão e gerenciar o bot.
Configuração Dinâmica: Editar variáveis do 
.env
 e prompts diretamente pela interface.
Arquitetura Limpa: Organização modular do código para facilitar manutenção e estabilidade.
Monitoramento: Logs persistentes e visualização de tráfego de mensagens.
Arquitetura Proposta
Usuário WP
Evolution API
FastAPI Webhook
Lógica do Bot
Sistema RAG
SQLite
Navegador Admin
Painel Administrativo
Gerenciador de Config
.env File
Componentes a Serem Criados/Refatorados
1. Novo Dashboard (Frontend)
Uma interface de página única (SPA) embutida no FastAPI usando HTML/CSS moderno:

Resumo de Status: Cards com status da Evolution API, Ngrok e RAG.
Terminal de Logs: Visualização em tempo real do que o bot está fazendo.
Histórico de Mensagens: Tabela/Lista com as últimas interações.
Aba de Configurações: Formulários para editar chaves de API, URLs e Links do Drive.
Aba de Prompts: Editor de texto para os arquivos na pasta Prompt/.
2. Backend Modular
app.core: Gerenciamento de tokens e carregamento de configurações.
app.api: Rotas do FastAPI (Webhook + Dashboard API).
app.services: Lógica de negócio (WhatsApp, RAG, OpenAI).
app.db: Persistência de logs e histórico de chat.
Plano de Verificação
Testes de Integração
Validar se a alteração de uma chave no Dashboard reflete no 
.env
 e reinicia os serviços necessários.
Verificar se os logs do terminal do bot são transmitidos corretamente para o Dashboard via WebSockets ou Long Polling.
Verificação Manual
O usuário deve conseguir abrir http://localhost:5000 e ver o status como "Online".
Ao enviar uma mensagem no WhatsApp, o log deve aparecer instantaneamente no Dashboard.

Como Usar o Novo Sistema
Inicie o Bot: No terminal, rode python main.py.
Inicie o Ngrok: Em outro terminal, rode ngrok http --domain=jota.realparis.ngrok.app 5000.
Acesse o Painel: Abra seu navegador em http://localhost:5000.
Teste no WhatsApp: Mande uma mensagem e veja o log aparecer no painel em tempo real!
✅ Status Final: Sistema reestruturado, interface ativa e webhook integrado.

http://api.expertautomacoes.com.br/manager
# Guia de Implantação: Agente JOTA em um Novo Computador (Windows)

Este documento descreve o passo a passo exato para copiar, configurar e rodar o projeto **Agente JOTA** em uma máquina Windows limpa, partindo do zero, até a inicialização completa do sistema.

---

## 1. Instalação dos Pré-requisitos (Uma única vez no PC Novo)

Antes de iniciar o projeto, certifique-se de que os seguintes programas estão instalados no novo computador:

1. **Python (3.10 ou superior):** [Baixe e instale](https://www.python.org/downloads/). Durante a instalação, **marque a opção "Add Python to PATH"**.
2. **Node.js (LTS):** [Baixe e instale](https://nodejs.org/). Ele já inclui o `npm`.
3. **Redis Server:** O sistema de filas exige o Redis. Como o Redis nativo é para Linux, no Windows você tem duas opções:
   - **Opção A:** Instalar o [Memurai](https://www.memurai.com/) (um Redis nativo para Windows muito fácil de instalar). Após instalação ele rodará automaticamente como serviço.
   - **Opção B:** Instalar o **WSL (Windows Subsystem for Linux)** e rodar o `redis-server` via Ubuntu.
4. **Ngrok:** (Opcional, se testar localmente com Webhooks externos) [Baixe o ngrok](https://ngrok.com/download), extraia e autentique sua conta.

---

## 2. Preparação do Projeto e Ambiente

Copie a pasta inteira do seu projeto (ex: `Agente JOTA instancias mulltiplas`) para o novo PC. 

Abra o Terminal (PowerShell ou CMD) e navegue até a subpasta principal do serviço onde os arquivos residem (normalmente `AgenteConsultor`):

```powershell
# Acesse o diretório do projeto
cd "C:\Caminho\Para\A\Pasta\Copiada\AgenteConsultor"
```

### 2.1 Configurando o Backend (Python)

Agora vamos isolar e baixar as bibliotecas do núcleo de IA:

```powershell
# 1. Crie o ambiente virtual (venv) do zero:
python -m venv venv

# 2. Ative o ambiente virtual:
# (Se der erro de permissão no PowerShell, rode antes: Set-ExecutionPolicy Unrestricted -Scope CurrentUser)
.\venv\Scripts\activate

# 3. Instale as dependências listadas:
pip install -r requirements.txt
```

### 2.2 Configurando o Serviço de Mensageria (Node.js)

Vamos baixar as dependências do servidor do WhatsApp (Baileys) e instalar o gerenciador de processos globais:

```powershell
# 1. Acesse a pasta do wpp-manager:
cd wpp-manager

# 2. Baixe os pacotes:
npm install

# 3. Retorne para a pasta principal:
cd ..

# 4. Instale o orquestrador PM2 globalmente em seu Node:
npm install -g pm2
```

---

## 3. Configuração de Credenciais (.env)

Abra o arquivo `.env` (que está na pasta raiz `AgenteConsultor`) usando um bloco de notas ou editor (ex: VSCode).
Certifique-se de que todas as chaves estão corretas. Exemplos do que conferir:
- `OPENAI_API_KEY` e `GOOGLE_API_KEY`.
- Se você usar ngrok, deve configurar a rodar o ngrok e pegar a URL lá: `NGROK_WEBHOOK_URL="https://sua-url-ngrok.app"`
- Verifique se os caminhos dos bancos (como `instances.db`) não estão referenciando o disco `C:` antigo de forma estrita.

*Nota:* Não esqueça de também garantir que o arquivo de credenciais do google (`credentials.json` ou `token.json` etc.) foi copiado com sucesso se o sistema for ler a API do Google Drive.

---

## 4. Inicializando o Sistema

Com todas as dependências baixadas e o Redis rodando no plano de fundo, o sistema está pronto para ser despertado. O projeto usa o **PM2** para gerenciar o servidor Web Python, o worker de tarefas e o Node WhatsApp.

Ainda no terminal da pasta `AgenteConsultor`, basta dar o comando:

```powershell
# Opção 1: Usar o arquivo em lote facilitador
.\start.bat

# Opção 2: Ou diretamente pelo PM2 (O que o start.bat faz por baixo dos panos):
pm2 start ecosystem.config.js
pm2 save
```

### Verificando a Saúde dos Serviços
Para ter certeza de que nada deu erro (ex: falta de bibliotecas), rode:
```powershell
pm2 status
```
Você deverá ver 3 serviços listados como "online" ou "verdinhos":
- `jota-fastapi`
- `jota-wpp-manager`
- `jota-rq-worker`

Para verificar os bastidores e processamentos funcionando em tempo real, use o comando de monitoramento:
```powershell
pm2 logs
```

---

## 5. Primeiro Acesso e Configuração Final

1. Abra o seu navegador web favorito no novo PC.
2. Acesse a URL do painel de administração da interface FastApi/Streamlit do sistema:
   **[http://localhost:5001](http://localhost:5001)** *(ou `http://localhost:8000` conforme a sua porta ativa atual).*
3. Acesse com sua senha master e navegue nas instâncias existentes (ou crie novas).
4. Selecione abrir uma instância e faça a leitura do novo **QR Code** no aparelho celular desejado, clicando em conectar WhatsApp.

A partir de agora, o Agente JOTA estará implantado, escutando mensagens pelo WhatsApp, repassando para o AI Backend e em total capacidade de acessar embeddings ou importar novos conhecimentos via Task Worker!

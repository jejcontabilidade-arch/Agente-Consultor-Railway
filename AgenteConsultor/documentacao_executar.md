# Sistema JOTA — Agente Consultor via WhatsApp

O sistema foi completamente reestruturado para oferecer uma experiência premium, estável e fácil de gerenciar.

---

## Novidades Principais

### 1. Dashboard Administrativo (Painel Visual)
Acompanhe tudo pelo navegador acessando **http://localhost:5000** (ou pelo domínio público do Ngrok).

- **Monitoramento em Tempo Real:** Veja as mensagens chegando e as respostas da IA instantaneamente.
- **Status do Sistema:** Acompanhe se o cérebro da IA e a Evolution API estão online.
- **Logs Técnicos:** Console profissional integrado para ver exatamente o que o bot está fazendo.

> **Dica de performance:** Feche o painel quando não estiver monitorando. As requisições automáticas de atualização (`/api/logs` e `/api/index-status`) consomem recursos que podem ser usados exclusivamente pelas respostas da IA.

### 2. Configuração via Interface
Não é mais necessário abrir arquivos de texto para mudar senhas ou chaves.

- **Aba Configurações:** Altere `OPENAI_API_KEY`, `EVOLUTION_API_URL` e `WEBHOOK_URL` diretamente pelo painel e salve com um clique.

### 3. Startup Simplificado
O sistema é unificado. Para rodar tudo, você precisa de apenas **dois comandos** em terminais separados.

---

## Guia de Execução Diária

Siga estes passos toda vez que ligar o computador.

### Passo 1: Subir a Infraestrutura (Banco de Dados e API)
Abra um terminal (PowerShell) na pasta do projeto e execute:

```powershell
.\start_infra.ps1
```

*Este comando liga o **Postgres**, **Redis** e a **Evolution API** automaticamente.*

---

### Passo 2: Ativar o Ambiente e Iniciar o Bot
No mesmo terminal (ou em um novo), execute:

```powershell
# Ativar o ambiente virtual (caso ainda não esteja ativo)
.\venv\Scripts\Activate.ps1

# Iniciar o sistema principal
python main.py
```

---

### Passo 3: Iniciar o Túnel Público (Ngrok)
Em um **novo terminal separado**, execute:

```powershell
ngrok http --domain=jota.realparis.ngrok.app 5000
```

---

### Passo 4: Acessar o Painel
Abra o navegador e acesse uma das opções abaixo:

| Acesso | URL |
|--------|-----|
| 🏠 Local (mesmo PC) | http://localhost:5000 |
| 🌐 Público (qualquer lugar) | https://jota.realparis.ngrok.app |

---

### ✅ Teste Final
Envie uma mensagem no WhatsApp para o número conectado ao agente e observe o log aparecer no painel em tempo real!

---

## 🛠️ Dicas Úteis

| Serviço | Porta |
|---------|-------|
| Dashboard / Bot Flask | `5000` |
| Evolution API | `8085` |
| Ngrok (túnel público) | `jota.realparis.ngrok.app` |

- **"Connection Closed"**: Verifique se o WhatsApp continua conectado no Dashboard. Se não, escaneie o QR Code novamente.
- **Webhook URL**: Sempre que o Ngrok reiniciar com novo domínio, atualize o webhook na Evolution API. Com o domínio fixo `jota.realparis.ngrok.app`, isso não é mais necessário.
- **Painel fechado = mais performance**: O bot funciona 100% sem o painel aberto, respondendo mensagens via webhook.

Comando	O que faz
/refresh	Reindexação incremental (só documentos novos/alterados)
/rebuild	Reindexação completa do zero

Limitação real a considerar
Durante o /rebuild (reindexação total), aquele usuário específico que digitou o comando ficará aguardando a resposta de "Rebuild concluído!", pois a chamada é síncrona (não usa asyncio.run_in_executor). Isso pode levar alguns minutos se houver muitos documentos.

Para os outros usuários, o bot responde normalmente com o índice anterior durante esse tempo — portanto sem impacto nas demais conversas.
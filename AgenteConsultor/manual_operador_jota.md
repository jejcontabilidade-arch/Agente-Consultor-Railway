# Manual do Operador: Sistema JOTA

Bem-vindo ao **Painel Administrativo do Sistema JOTA**! Este manual foi criado para treinar novos operadores e administradores, cobrindo o funcionamento de cada tela, botões principais e como a inteligência artificial do JOTA processa e aprende com os arquivos enviados.

---

## 🔐 1. Tela de Autenticação (Login)
Ao acessar o painel, você verá a tela de **Login** (Setup/Auth).
- **Função:** Garantir que apenas pessoal autorizado acesse o cérebro e as configurações do JOTA.
- **O que fazer:** Insira suas credenciais cadastradas (Usuário e Senha) e clique em `Entrar`.

---

## 📊 2. Visão Geral (Dashboard)
Após o login, a tela principal (Dashboard) é exibida. Aqui você acompanha a "saúde" do sistema em tempo real.

### Cards de Estatísticas:
- **Status das Instâncias:** Mostra quantos números de WhatsApp (condomínios) estão online/conectados (verde) ou offline/desconectados (vermelho) pela Evolution API.
- **Memória Total (FAISS):** Mostra quantos *chunks* (fragmentos de conhecimento) a IA tem armazenado no cérebro atualmente.
- **Últimos Eventos (Console Log):** Um terminal escuro na tela que mostra tudo o que o JOTA está fazendo agora (ex: "Arquivo lido com sucesso", "Mensagem respondida", "Erro de conexão").

---

## 🧠 3. Telas de Aprendizado e Processamento
Para que o JOTA responda as dúvidas dos condôminos, ele precisa ser alimentado com documentos (manuais, regimentos, tabelas). Isso é feito no painel em tempo real, **sem precisar reiniciar o sistema**.

O JOTA extrai dados usando as seguintes lógicas (Pipeline RAG):
1. Você envia o arquivo.
2. O sistema lê o texto (usando extratores como `pdfplumber` para PDFs, `pandas` para planilhas CSV/Excel ou OCR para Imagens).
3. O texto é "**fatiado**" em pequenos blocos (chunks) de 1600 caracteres.
4. Esses blocos viram **Vetores** (Embeddings) e vão para o cérebro do JOTA (FAISS).
5. O cache é limpo (*invalidate_cache*) automaticamente e o JOTA **já pode responder sobre esse assunto no WhatsApp imediatamente**.

Veja como usar os botões para cada fonte de dados:

### A. Botão "Fazer Upload Direto" 📤
- **O que faz:** Permite que você envie um arquivo do seu computador direto para a memória do JOTA.
- **Como usar:** Clique no botão, selecione o arquivo (PDF, TXT, CSV, DOCX, ou Imagens) e confirme.
- **Como processa:** O arquivo é salvo na pasta `faiss_index/uploads/`, lido pelo extrator correto e salvo na base vetorial no mesmo instante.

### B. Módulo "Google Drive" ☁️
- **O que faz:** Faz o JOTA ler todos os arquivos contidos em uma pasta no seu Google Drive.
- **Como usar:** Cole o **ID da Pasta do Drive** no campo designado e clique em `Sincronizar` (ou Re-indexar).
- **Como processa:** O JOTA conecta no Drive, lista todos os arquivos, faz o download temporário, processa os textos, joga na memória vetorial e depois apaga o download temporário.

### C. Botão "Aprender Local" 📂
- **O que faz:** Escaneia a pasta local do servidor do JOTA procurando arquivos `.txt`, `.md` ou `.json` que foram adicionados manualmente lá dentro por desenvolvedores.
- **Como usar:** Basta clicar no botão.
- **Como processa:** É uma leitura ultrarrápida (incremental). Ele só processa os arquivos novos que ainda não estavam na memória antes, ignorando o que ele já sabe.

---

## ⚙️ 4. Configurações (Settings)
Esta aba controla como o JOTA se comunica com as engrenagens externas.

### A. Webhook
- **O que é:** O endereço (Ngrok) para onde a Evolution API manda a mensagem do cliente para o JOTA responder.
- **Como alterar:** No formulário de configurações, existe um campo URL. Insira o domínio atual atualizado (ex: `https://jota.realparis.ngrok.app/webhook/condo1`) e clique em **Salvar**. Se o painel alertar sobre falha na conexão, atualize esse campo.

### B. Gerenciamento de Instâncias (WhatsApp) 📱
- Você verá botões listados por nome (ex: `JOTA_Real_Paris`) indicando a situação do robô.
- **Botões de Ação na Instância:**
  - `Reconectar`: Tenta forçar a API a reestabelecer a conexão.
  - `Ver QR Code`: Se a instância desconectar do celular, você clica aqui, pega seu celular com o WhatsApp Business do condomínio e escaneia o QRCode para o robô assumir o controle novamente.
  - `Desconectar/Excluir`: Remove o acesso do bot àquele aparelho.

---

## 🛠️ Resolução Rápida (Troubleshooting) para Operadores

1. **O JOTA parou de responder a todos! O que eu faço?**
   - Verifique a tela inicial: O botão de *Webhook* ou da instância está verde? Vá na aba Configurações e veja se o Ngrok reiniciou (se sim, cole o novo link no painel da Evolution e Webhook).
2. **Subi um Regimento Interno em PDF, mas ele disse que não sabe a resposta.**
   - Fique de olho no console da tela principal (Dashboard) na hora do Upload. Podem ter ocorrido páginas protegidas por senha ou falha no OCR. Tente subir o mesmo arquivo em formato `.txt` para ver se ele processa corretamente.
3. **Mudei o comportamento (Prompt), mas ele continua antigo.**
   - Embora dinâmico, certas diretrizes presas exigem uma limpeza manual de conversa ou que você suba um documento novo, o que força um *invalidate_cache* limpando os fantasmas da máquina.

---
> **Conclusão:** Opere com tranquilidade. O JOTA foi desenhado para ser auto-curável. Errou no envio de um arquivo? Suba a versão corrigida que os "pesos" da busca híbrida darão preferência à melhor resposta!

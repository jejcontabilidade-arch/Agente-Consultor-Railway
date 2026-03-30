# 🤖 Agente JOTA - Sistema Multi-Tenant Inteligente

O **Agente JOTA** é um assistente de inteligência artificial (IA) avançado e de atendimento no WhatsApp, construído especificamente para escalar. Essa plataforma funciona no modelo *Multi-Tenant* (Múltiplas Instâncias), o que significa que o sistema roda **um único backend inteligente (Python + Node)**, mas é capaz de gerenciar **inúmeras contas do WhatsApp de condomínios independentes simultaneamente**, isolando completamente os seus dados, memórias e personalidades.

---

## 🚀 Como Rodar o Projeto

Para executar o JOTA localmente ou no servidor, você precisará configurar e ligar as dependências corretas, ativando o serviço Python que internamente subirá e orquestrará a conexão NodeJS (WhatsApp).

1. **Abra o terminal e acesse a raiz do projeto:**
   ```bash
   cd AgenteConsultor
   ```

2. **Ative o seu ambiente virtual Python:**
   *(Garante que todas as bibliotecas necessárias - FastAPI, Langchain, etc. - sejam carregadas)*
   ```bash
   .\venv\Scripts\activate
   ```

3. **Inicie o Servidor Principal (Backend UI + Agente):**
   ```bash
   python main.py
   ```
   *(Ele ativará automaticamente no fundo, via subprocesso, o seu serviço de WhatsApp "wpp-manager" rodando em NodeJS e liberará o painel administrativo na porta 5001).*

4. **Inicie o Túnel Ngrok (Opcional, em outro terminal):**
   Para expor chamadas de Webhook (se houver alguma dependência externa), abra **outro prompt**:
   ```bash
   ngrok http --domain=calista-agitatorial-overenthusiastically.ngrok-free.dev 5001
   ```

5. Acesse o painel pelo seu navegador: **`http://localhost:5001`**.

---

## 🧠 Arquitetura: Cérebros, Instâncias e Aprendizado

A verdadeira força do Agente JOTA está na arquitetura isolada do seu conhecimento e no seu núcleo inteligente baseados em **RAG** (*Retrieval-Augmented Generation*). Ele não é um agente de regras fixas, ele é um **agente cognitivo** que aprende com os documentos que você envia.

### 1. Sistema de Instâncias Isoladas (Multi-Tenant)
- Cada condomínio ou projeto é registrado no painel como uma nova **"Instância"**.
- Ao criar uma instância real, o Agente a isola computacionalmente, de modo que cada instância possa escanear **o seu próprio QR Code**, enviar **as suas próprias mídias e documentos** e utilizar **os seus próprios tokens e arquivos credenciais**.
- O sistema intercepta mensagens de qualquer WhatsApp rodando, detecta automaticamente o "Dono da Instância" e roteia a resposta para o *cérebro* correto mediante o ID.

### 2. A Memória Transacional Diária (Chat History)
- A memória do curto/médio prazo (histórico das mensagens entre os condôminos e o Agente JOTA) é separada rigorosamente.
- Para cada instância existe um arquivo de banco de dados exclusivo (por exemplo: `chat_history_RealParis.db`).
- Isso garante que a IA **nunca** cruze os moradores de "Real Paris" com um morador de "Condomínio Flores", impedindo problemas drásticos de segurança de LGPD ou contexto alucinado nas mensagens contínuas da conversa.

### 3. O "Cérebro" de Aprendizado e o RAG (Conhecimento Profundo)
A Inteligência Artificial do JOTA funciona como um *Aluno que Lê Regulamentos*:
- **Alimentação (Google Drive):** Cada instância possui uma vinculação ao ID de uma Pasta do seu Google Drive.
- **Processamento:** Quando você clica em "Treinar / Fazer Download" no painel, o painel do Backend acessa remotamente aqueles PDFs, DOCX, e TXT do Drive correspondente, converte essas vastas páginas de manuais de regras e atas condominiais para formatação legível, e entra em processo de segmentação (Chunking).
- **Vetorização (Embeddings):** Os segmentos de documentos são empacotados matematicamente usando modelos como o OpenAI Embeddings em repositórios independentes para cada condomínio (`faiss_index_ID`). Nós chamamos isso de "Cérebro".
- **Busca:** Toda vez que um morador pergunta: *"A que horas abre a piscina?"*, o agente analisa quem é, vai na gaveta física (`faiss_index`) exclusiva dele e "recupera" os documentos antes de processar pelo Modelo da OpenAI, o que faz os agentes responderem com embasamento 100% certeiro sobre regras e documentos restritos.

### Prompts de Sistema
Você pode configurar os "Módulos de Reação" também separadamente (Prompts). O painel entrega uma aba inteira na qual você molda como aquele Agente se apresenta: qual o seu nome fictício, tom de voz ou se ele tem limitações sobre que tipo de dúvida deve se redimir de responder. E sim, isso é separado por instância.

---

## ⚙️ Como Operar a Plataforma

Para garantir que cada novo cliente/condomínio esteja ativo operando sob a máxima inteligência artificial da plataforma, o seu "Checklist de Ativação" no painel deve ser:

1. **Instâncias:** Inicie clicando em criar "+ Nova Instância". O sistema irá pedir o Nome e o Número de telefone e gerar o perfil isolado. 
   *(Importante: ao logar no QR Code no sistema de 'WhatsApp Connect', o número detectado substitui/confirma dinamicamente o número salvo no banco).*
2. **Contexto Ativo:** Sempre que você for operar o Agente JOTA, na tela principal das instâncias, selecione o Botão que define a Instância atual (`Selecionar Mudar Contexto`). Tudo que for alterado no menu lateral daqui para a frente afetará apenas aquela instância selecionada.
3. **Credenciais OpenAI & Drive:** Navegue pelo menu e adicione suas chaves Secretas da OpenAI e o ID da pasta do Regulamento no Google Drive daquele cliente. 
4. **Alimentando o Cérebro:** Acesse a Indexação de Arquivos RAG e clique no Botão "Importar do Google Drive e Atualizar Cérebro FAISS".
5. **Automação Disparada:** Vá até "WhatsApp Connect (QR Code)" e utilize o aparelho que rodará a API do Whatsapp desse condomínio para gerar o código e escaneá-lo. 

A partir do momento que registrar *"Conectado!"* na cor verde, está finalizado e pronto! O seu Agente está online atuando, e você não presenciará atrasos nas mensagens graças ao serviço robusto do `wpp-manager` NodeJS rodando o Baileys nos bastidores, tudo sendo mostrado métricas dinâmicas (chats, mensagens) ali na tela do Dashboard!
# Plano de Implementação: Arquitetura Multi-Instâncias (JOTA)

Com base na análise da estrutura atual (`main.py`, `webhook.py` com FastAPI, e o frontend em `index.html`), o sistema foi desenhado inicialmente para uma operação centralizada (*single-tenant*). O objetivo desta refatoração é pivotar a arquitetura para um sistema **Multi-Tenant (Múltiplas Instâncias)**, onde cada condomínio atua como um "mini-JOTA" autônomo, e substituindo a dependência do Evolution API por conexões de WhatsApp Web locais nativas, gerenciáveis pelo próprio painel.

## 📍 Fase 1: Arquitetura e Banco de Dados 
**Objetivo:** Preparar a base de dados e a estrutura de pastas para isolar o contexto de cada condomínio.

1. **Novo Modelo de Banco de Dados (`instances_db`):**
   - Criaremos a tabela de `Instancias` no SQLite (ou PostgreSQL, se formos escalar massivamente).
   - **Campos:** `id`, `nome_condominio` (ex: Real Paris, Verdes Mares), `status_whatsapp` (Desconectado/Conectado), `telefone_vinculado`.
   - Referências de arquivos: Cada ID de instância carregará caminhos únicos para o banco de dados de histórico (`chat_history_{id}.db`) e de FAISS embeddings (`faiss_index_{id}/`).

2. **Isolamento de Estado em Memória (Backend):**
   - No Python (FastAPI), substituiremos variáveis globais de configurações `config.py` por uma classe gerenciadora `InstanceManager`. Tudo o que for instanciado (Agente, Memória e RAG) passará a utilizar a chave única (ex: `instance_id`) recebida na requisição do Webhook.

## 📍 Fase 2: Reforma do Dashboard e Experiência do Usuário (UI)
**Objetivo:** Renderizar dinamicamente os menus dependendo da "Instância Ativa".

1. **Novo Menu Global (Instâncias):**
   - Criação do botão **"Instâncias"** no topo esquerdo do painel, diretamente acima de "Geral".
   - Este botão levará a uma tela principal ("Grid de Condomínios"), onde será possível ver a lista de agentes criados e criar um novo agente.
   
2. **Navegação Contextualizada (Onde eu estou?):**
   - Ao selecionar uma instância (Ex: "JOTA - Real Paris"), o logo superior esquerdo mudará para mostrar o condomínio atual.
   - Todo o restante do menu (**Dashboard, Logs, Google Drive, Prompt, Voz**) agora lerá e aplicará as modificações **apenas para a instância selecionada no momento.**
   - O frontend passará `instance_id` em toda chamada para o backend FastAPI.

## 📍 Fase 3: Substituição da Evolution API (Integração WhatsApp Web Nativa)
**Objetivo:** Remover provedores terceiros pagos mensalmente de WhatsApp e unificar o disparo na infraestrutura local do Servidor via bibliotecas de WhatsApp Web.

1. **Gestor de Sessões de WhatsApp Web:**
   - Adicionaremos uma biblioteca especialista em persistência de multissessões do WhatsApp Web. Podemos implementar através de um pequeno microserviço em Node.js usando `Baileys` (padrão-ouro sem necessidade de navegador Chrome) ou uma biblioteca Python purista. 
2. **Nova Tela de QR Code Direto no Painel:**
   - Em "Configurações > WhatsApp Web" do painel, substituiremos o Evolution pela geração de **QR Code local**. 
   - Ao ler o QR code, a instância atual vincula o número automaticamente e cria seu "próprio web hook" de escuta internamente.
3. **Escuta Multi-Webhook (Mensageria Dinâmica):**
   - O novo serviço local escutará os eventos e irá disparar gatilhos para o backend no formato `/webhook/{instance_id}`.
   - Toda resposta (Reply) e disparo passa a referenciar este `instance_id` e a "session" correta para enviar mensagens.

## 📍 Fase 4: O Cérebros Individuais (Skills, Prompts e RAG)
**Objetivo:** Garantir que o condomínio A não responda com dados do condomínio B.

1. **Treinamento Multidisciplinar (Index e Drive):**
   - Ao treinar os botões de "Google Drive" e "OCR/Prompt", os embeddings serão salvos separadamente: `faiss_index/condo_1`, `faiss_index/condo_2`.
   - Modificação no `rag.py` e `document_processor.py` para injetar esse caminho no carregador da LangChain dependendo da requisição de webhook originária.
2. **Skills Específicos por Condomínio:**
   - Cada instância terá um local na UI (Prompt & IA) onde as personalidades e ordens específicas (`Prompt de Sistema`) serão guardadas no DB referenciados atrelados diretamente a ela.
   
## Conclusão: O que muda para o Operador JOTA?
Na prática, ao logar no sistema, a visão de entrada será **sua carteira de Condomínios**. Você clicará em **JOTA Real Paris** > O menu se encolherá àquela visão > Você pode abrir o WhatsApp Web por ali, escanear, enviar os PDFs do Drive referentes àquele condomínio e fechar. Depois vai em "Instâncias", muda para **JOTA Verdes Mares** e faz a sua própria configuração lá, operando até infinitos Múltiplos Condomínios debaixo do mesmo backend e com custo extremamente otimizado.

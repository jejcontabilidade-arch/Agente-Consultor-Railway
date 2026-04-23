# Goal: Implementação da Fase 2 - Expurgando SQLite e FAISS + Configuração de Pastas e Rede (PostgreSQL + Pinecone)

O objetivo desta fase é migrar a estrutura para serviços reais em nuvem (**PostgreSQL** e **Pinecone**) e **ajustar as rotas de pastas e URLs** para que os contêineres se encontrem corretamente dentro do ambiente da Railway.

## User Review Required

> [!IMPORTANT]
> **Sobre o Pinecone (Banco Vetorial):**
> Você não respondeu se já tem a chave do Pinecone. Para conectarmos o RAG na nuvem, precisaremos inserir `PINECONE_API_KEY` e `PINECONE_INDEX_NAME` no seu `.env`. Por favor, me confirme se você já tem isso criado ou se quer que eu deixe a estrutura pronta aguardando as chaves.

> [!WARNING]
> **Sobre as Pastas no Railway:**
> Como o seu repositório raiz tem a pasta `AgenteConsultor` dentro, você precisará configurar o **Root Directory** (Diretório Raiz) lá no painel da Railway:
> 1. No serviço do Python (FastAPI): Mudar o Root Directory para `/AgenteConsultor`
> 2. No serviço do Node (Gateway): Mudar o Root Directory para `/AgenteConsultor/wpp-manager`

## Proposed Changes

### 1. Comunicação entre Contêineres (Rede Railway)
#### [MODIFY] `AgenteConsultor/.env`
- Atualizar `MANAGER_URL` de `http://127.0.0.1:8080` para a URL interna da Railway (ex: `http://jota-wpp-manager.railway.internal:8080`).
- Atualizar `WEBHOOK_URL` para a URL pública ou interna do FastAPI no Railway.

### 2. Infraestrutura de Banco Relacional (PostgreSQL)
#### [NEW] `AgenteConsultor/src/db_core.py`
- Criar motor SQLAlchemy conectado à variável `DATABASE_URL`.
- Definir os modelos (Tabelas) `Instance`, `Message`, e `User`.

#### [MODIFY] `AgenteConsultor/src/instances_db.py` e `database.py`
- Migrar o salvamento e resgate de histórico de chat e instâncias para usar as tabelas unificadas do PostgreSQL.

### 3. Infraestrutura Vetorial Nuvem (Pinecone)
#### [MODIFY] `AgenteConsultor/requirements.txt`
- Adicionar `pinecone-client` e `langchain-pinecone`.
#### [MODIFY] `AgenteConsultor/src/rag.py`
- Substituir o FAISS local por `PineconeVectorStore`. O isolamento das instâncias será feito usando a variável de `namespace` do Pinecone (cada cliente terá seu próprio namespace dentro do mesmo Index).

## Verification Plan
1. Após essas alterações, faremos um `git commit` e a Railway fará o *build* usando as pastas corretas (`/AgenteConsultor` e `/AgenteConsultor/wpp-manager`).
2. Testaremos se o WPP Manager consegue enviar o webhook para o Python através da rede privada.


 "Estou construindo um projeto pequeno ou pessoal" (ou a opção comercial se preferir, a única diferença costuma ser as perguntas que eles fazem depois).

O importante é que, na próxima tela, ao criar o seu Index (banco de dados), você DEVE preencher com essas configurações exatas:

Index Name: jota-rag (ou qualquer nome de sua preferência)
Dimensions: 768 (ISSO É MUITO IMPORTANTE! Nosso modelo de IA local usa exatamente 768 dimensões. Se colocar outro número, vai dar erro).
Metric: Cosine
Cloud / Region: Pode escolher AWS e a região gratuita que estiver disponível (geralmente us-east-1 ou similar). 
Depois que ele criar o Index, vai aparecer uma tela com a sua API Key (chave da API). Assim que você tiver essa chave e o nome do seu index, me avise ou cole eles no seu arquivo .env, nas seguintes linhas (que vamos criar):

env
PINECONE_API_KEY=pcsk_3ZzXeu_E2HGYivxZYrLsmg4gR9Zgajo27BztUWq9YGQX9xfnqS554c65mEFkMbRfuHURNQ
PINECONE_INDEX_NAME=jota-rag
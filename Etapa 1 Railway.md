# Goal: Implementação da Fase 1 - Containerização e Redis (JOTA Multi-Tenant)

O objetivo desta fase é iniciar a reconstrução do projeto rumo à nuvem (Railway) seguindo o `Master_Plan_Railway_AgenticRAG.md`. O foco será provisionar a arquitetura base em Docker com Redis, preparando o sistema para o isolamento Multi-Tenant e filas assíncronas robustas, sem depender das limitações do Windows.

## User Review Required

> [!IMPORTANT]
> Vou iniciar a criação dos arquivos de contêiner (`Dockerfile`, `docker-compose.yml`) e preparar a base para usar **Redis** e **PostgreSQL** localmente via Docker. Isso exigirá que você tenha o **Docker Desktop** instalado no seu Windows para testar.
> 
> Além disso, o novo repositório `git@github.com:jejcontabilidade-arch/Agente_Consultor_3.3.git` já foi configurado na pasta. Após esta fase, o código estará pronto para ser commitado lá.

## Open Questions

> [!WARNING]
> 1. Você já possui o Docker Desktop rodando no seu computador para testarmos o `docker-compose up`?
> 2. Podemos manter o SQLite temporariamente nesta fase 1 apenas para os bancos legados enquanto subimos a infraestrutura Docker, migrando-os para o PostgreSQL apenas na Fase 2?

## Proposed Changes

### Docker e Infraestrutura
#### [NEW] `AgenteConsultor/docker-compose.yml`
Criar a orquestração que subirá:
- Redis (para filas Celery/BackgroundTasks e Rate Limiting)
- PostgreSQL (preparação para os bancos multi-tenant)
- jota-fastapi (Backend Python)
- jota-wpp-manager (Node.js Baileys)

#### [NEW] `AgenteConsultor/Dockerfile` (Backend FastAPI)
Instruções para empacotar o Python, instalar dependências (`requirements.txt`), e iniciar o Uvicorn.

#### [NEW] `AgenteConsultor/wpp-manager/Dockerfile` (Node.js Gateway)
Instruções para empacotar o ambiente Node, instalar pacotes (`npm install`) e iniciar o servidor do WhatsApp.

### Adaptação de Código para Nuvem
#### [MODIFY] `AgenteConsultor/.env`
Adicionar variáveis de ambiente apontando para os serviços do Docker (ex: `REDIS_URL=redis://redis:6379/0`).

#### [MODIFY] `AgenteConsultor/requirements.txt`
Garantir que as bibliotecas para comunicação com Redis (ex: `redis`, `aioredis` ou `rq` se for o caso) e Postgres (`psycopg2-binary`, `asyncpg`) estejam mapeadas.

## Verification Plan

### Automated / Infra Tests
- Executar `docker-compose build` para garantir que as imagens compilam com sucesso.
- Executar `docker-compose up -d` e verificar se os containers (redis, db, api, wpp) sobem sem erros (Status `Running`).

### Manual Verification
- Injetar mensagens via WhatsApp simulado e verificar se a API processa a fila internamente usando a infraestrutura do Redis no container em vez da memória do Windows.

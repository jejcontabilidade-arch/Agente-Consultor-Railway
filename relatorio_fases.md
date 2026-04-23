# Relatório de Fases de Desenvolvimento: Agente JOTA Consultor

Este documento consolida todas as etapas, arquiteturas e refatorações realizadas até a presente data, formalizando a transição de um sistema local de processamento para uma arquitetura em nuvem escalável e tolerante a falhas, utilizando RAG Avançado e Multi-Agentes.

---

## 1. Fase 1: Arquitetura Base e Persistência na Nuvem

O objetivo primário desta fase foi estruturar a comunicação básica com o WhatsApp e resolver os gargalos de armazenamento local, uma vez que a aplicação estava projetada para depender de um banco SQLite hospedado em uma máquina volátil.

*   **Migração de Banco de Dados:** Substituição de múltiplos arquivos `.db` do SQLite por um cluster de PostgreSQL na nuvem (Railway). Criação do arquivo `db_core.py` implementando o SQLAlchemy como ORM para garantir resiliência e integridade referencial.
*   **Fila Assíncrona e Webhooks:** Substituição do processamento síncrono direto que travava o painel do FastAPI pelo uso de filas assíncronas do Redis gerenciadas via `BackgroundTasks` e instâncias do `RQ`. Implementação de logs robustos para diagnóstico de perda de pacotes e payloads vazios na comunicação entre o Node.js e o Python.
*   **Painel Administrativo:** Evolução do frontend (Dashboard FastAPI) com rotas seguras e suporte inicial para gerenciamento de configurações por instância.

## 2. Fase 2: Transição para Banco de Vetores Profissional

A fim de sustentar as intenções do usuário de criar capacidades complexas de análise de documentos financeiros, a persistência do conhecimento base (RAG) sofreu uma drástica elevação técnica.

*   **Abandono do FAISS Local:** A estrutura original utilizando o FAISS causava corrupção de índice a cada deploy, travando a curva de aprendizado dinâmico do agente. A biblioteca foi removida do núcleo.
*   **Adoção do Pinecone:** Implementação da API do Pinecone com indexação via LangChain (`PineconeVectorStore`). Agora todos os dados do banco vetorial ficam permanentemente armazenados na nuvem.
*   **Otimização do Processador (ETL):** Os arquivos textuais e PDFs passam a ser roteados com `Docling`, fornecendo maior inteligência na divisão semântica (chunks) antes do armazenamento vetorial.

## 3. Fase 3: Roteamento Inteligente (LangGraph) e Otimização Extrema (Deploy)

A inteligência de diálogo sofreu o seu principal upgrade: de uma Chain monolítica simples para uma "Teia de Agentes", separando competências como se fossem diferentes profissionais em um escritório.

*   **LangGraph Multi-Agente:** Implementação de nós especializados e um coordenador central (Router). 
    *   `Nó Especialista Contábil`
    *   `Nó de Cobrança`
    *   `Nó Financeiro` (preparatório para SQL)
    *   `Nó de Conversa Fiada` (Fallback)
*   **Otimização Extrema de RAM (OOM Killer):** Durante a subida da arquitetura na Railway (plano Developer 1 GB), a máquina falhou devido ao carregamento dos pesados embeddings do HuggingFace e reranker do FlashRank para a memória local do contêiner.
*   **Terceirização de ML:** Substituímos o processamento local (que gerava sobrecarga e lentidão no build do Docker) por processamento via API nativa da OpenAI (`text-embedding-3-small` forçado a 768 dimensões). O uso de RAM despencou e o Dockerfile passou a gerar compilações limpas, usando a ferramenta rápida de gerenciamento `uv`.
*   **Migração de Autenticadores:** Como último ponto de segurança e confiabilidade, o banco local de logins (SQLite `panel_users.db`) também foi finalmente migrado para o PostgreSQL (criando a `PanelUserModel`), viabilizando a configuração definitiva de múltiplos mestres coexistentes de forma persistente.

---

## Próximos Passos (Backlog Ativo)

Com a arquitetura escalável comprovada online e o Dashboard rodando seguro:

1.  **Fase 4 - Text-to-SQL (Financeiro):** Conectar os agentes a uma base estruturada ou Data Warehouse para realizar análises e relatórios preditivos diretos a partir de linguagem natural sem gerar *hallucinations*.
2.  **Fase 5 - Whisper Áudio:** Implementar o suporte bidirecional de mensagens de áudio entre o WhatsApp e o bot, convertendo streams .ogg para texto, reencaminhando ao LangGraph, e (opcionalmente) gerando áudio sintético em resposta.

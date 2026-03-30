# Documentação: Como a IA Aprende e Processa Dados

O sistema **JOTA** possui uma arquitetura de aprendizado contínuo (RAG - *Retrieval-Augmented Generation*) projetada para ser **100% dinâmica**. A adição de novos conhecimentos ocorre em tempo real, sem a necessidade de reiniciar o servidor, acessar o terminal ou realizar processos manuais complexos.

## 📚 Fontes de Conhecimento e Indexação Dinâmica

O sistema processa e assimila informações de três origens principais, todas gerenciáveis diretamente pelo **Painel de Controle**:

| Fonte | Como Funciona | Processamento Dinâmico |
|-------|--------------|-------------------------|
| **Google Drive** | O JOTA monitora pastas configuradas (via IDs no painel). | Ao clicar em "Re-indexar" ou adicionar links/IDs, o sistema baixa automaticamente os arquivos na nuvem, processa e os adiciona à memória vetorial. |
| **Uploads Diretos** | O usuário envia arquivos (PDF, TXT, CSV, etc.) através do painel. | O arquivo é salvo localmente (`faiss_index/uploads/`). O conteúdo é extraído, fatiado e inserido na memória vetorial no mesmo instante. |
| **Arquivos Locais** | Arquivos `.txt`, `.md` e `.json` salvos diretamente no sistema. | Através do botão "Aprender Local" no painel, o sistema varre a pasta e indexa todos os arquivos de forma automática e incremental. |
| **Comportamento** | Regras e personalidade em `Prompt/exemplos.md` e `refinamento.md`. | O bot absorve instantaneamente o estilo e o tom esperados. |

> [!TIP]
> **Sem Reboots!** No fim de cada um desses processos de aprendizado, o sistema executa silenciosamente o comando `invalidate_cache()`. Isso limpa o cache antigo e força o bot a carregar imediatamente a nova memória (FAISS). **O JOTA já fica capaz de ler, buscar e responder com base no documento recém-adicionado na mesma hora pelo WhatsApp.**

---

## 📄 Formatos Suportados e Motores de Extração

| Formato | Como a inteligência extrai o conteúdo |
|---------|--------------------------------|
| **PDF Textual** | `pdfplumber` — leitura direta e estruturada de textos. |
| **PDF Escaneado** | OCR via API especializada (Extração de texto em imagens). |
| **Imagens (PNG/JPG)** | OCR Integrado — o JOTA "enxerga" imagens enviadas no WhatsApp e painel. |
| **DOCX** (Word) | `python-docx` — lê parágrafos de arquivos do Office. |
| **XLSX & CSV** | `pandas` — lê todas as planilhas, tabelas e estruturação de dados. |
| **JSON / YAML** | Converte matrizes de dados (ex: financeiro) para perguntas/respostas legíveis. |
| **TXT / MD** | Leitura limpa com decodificação automática (UTF-8). |
| **PPTX** (PowerPoint)| `python-pptx` — lê textos presentes em cada slide. |
| **HTML / EML** | `BeautifulSoup` — remove formatação de sites/e-mails e filtra o conteúdo puro. |

---

## ⚙️ O Pipeline de Aprendizagem (Indexação)

Quando qualquer arquivo é enviado ou uma pasta do Drive é processada, eis o que acontece nos bastidores:

```mermaid
graph TD;
    A[Recepção do Arquivo via Painel ou Drive] --> B[Extração de Texto por Formato];
    B --> C[Divisão em Chunks de 1600 caracteres + 160 de sobreposição];
    C --> D[Geração de Embeddings: HuggingFace Multilingual Local];
    D --> E[Salvo no Banco Vetorial FAISS];
    E --> F[Cache Invalidado: Novo Conhecimento Imediatamente Ativo no WhatsApp!];
```

---

## 🔍 O Pipeline de Resposta (Durante o Atendimento)

Quando um cliente envia uma mensagem no WhatsApp, o sistema procura respostas na memória recém-adquirida:

1. **Expansão de Pergunta (Query Expansion):** A IA gera variações da pergunta do usuário para não perder nenhum contexto oculto.
2. **Busca Híbrida (Hybrid Search):** 
   - *FAISS-MMR:* Busca vetorial/semântica procurando significados parecidos.
   - *BM25:* Busca reversa exata por palavras-chave.
3. **Reranker (FlashRank):** Os 15-25 resultados brutos encontrados passam por uma inteligência local que os re-ordena do mais importante ao menos importante, filtrando o "Top 6".
4. **Context Compression:** A LLM descarta blocos de texto que não respondem à pergunta do cliente.
5. **Geração Final:** O `GPT-4o-mini` estrutura a resposta baseada exclusivamente nas informações da memória filtrada, enviando de volta via Evolution API.

---

## 🗂️ Arquivos do Core

Para desenvolvedores, eis os arquivos que gerenciam a orquestração do aprendizado:

- `src/rag.py`: Controlador de toda a rotina de Embeddings, FAISS, e busca Híbrida.
- `index_local.py`: Scanner otimizado e incremental responsável pela leitura ultra-rápida de novos arquivos locais (`.txt`, `.json`, `.md`), sem precisar reprocessar os antigos.
- `src/document_processor.py`: Biblioteca central para extração (o componente que decide se vai usar `pandas`, `pdfplumber`, etc).
- `src/api/dashboard_api.py`: As engrenagens do Painel Web (quem recebe os Uploads, links do Drive e chama a indexação em background).
- `faiss_index/index_meta.json`: O "Cérebro Meta"—o catálogo em tempo real para a Interface do Painel saber exatamente o que o JOTA tem na memória atualmente.
# Jornada de Trabalho - 27/04/2026

## 🎯 Tasks
- [x] Aplicar Metodologia "Willian Trabalhando".
- [x] Adicionar Regra de GitHub na Skill.
- [ ] Testar ingestão isolada via Link do Google Drive (Anti-OOM).

## 🛠️ Implementação
**Demanda:** O usuário solicitou o teste do processo de "Aprender via Link do Drive", utilizando o link de compartilhamento de um PDF pesado que anteriormente causava estouro de memória (OOM).

**Lógica Inicial:** O método `_extrair_id_drive` em `drive_loader.py` utiliza a expressão regular `r"/file/d/([a-zA-Z0-9_-]+)"` para capturar exatamente o ID do arquivo. Se o arquivo for gigante (>15MB), o *Escudo Anti-OOM* é ativado.

**Problema Detectado no Teste 1:** O container do Railway sofreu OOM novamente. Ao analisar os logs, descobri que a API do Google Drive frequentemente **omite o campo `size`** nos metadados quando o download é feito via link de compartilhamento. Isso fazia com que o sistema achasse que o arquivo tinha `0 MB`, burlando o Escudo Anti-OOM e jogando o PDF de 53MB direto na memória RAM.
**Correção Aplicada:** Modifiquei o `drive_loader.py` para recalcular o tamanho real (`tamanho_real_mb`) somente após o download para o disco rígido usando `os.path.getsize(pdf_tmp_path)`.

**Problema Detectado no Teste 2:** A proteção funcionou e o arquivo começou a ser extraído via PyMuPDF. Porém, a OpenAI retornou o erro: `Requested 537764 tokens, max 300000 tokens per request`. Como o arquivo tinha muito texto, ele gerou milhares de *chunks*, e a biblioteca Langchain tentou mandar todos de uma só vez para o motor de *Embeddings* da OpenAI.
**Correção Aplicada:** No arquivo `src/rag.py` (linha 237), adicionei o parâmetro explícito `chunk_size=100` na classe `OpenAIEmbeddings`. Isso garante que o sistema quebre o envio para a OpenAI em lotes menores, evitando o estouro de requisição máxima da API e mantendo a estabilidade.

## 🚀 Works
*(Aguardando o Teste 3 do usuário no ambiente de produção do Railway após o novo deploy)*

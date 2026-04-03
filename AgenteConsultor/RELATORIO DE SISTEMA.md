# Relatório de Auditoria do Sistema

Abaixo está o detalhamento estruturado dos arquivos analisados, focado exclusivamente em apontamentos críticos (falhas de lógica, repetição de código, e bugs sistêmicos) encontrados no projeto "Agente JOTA Instâncias Múltiplas".

---

## 1. Módulo Principal (`main.py` vs `src/bot.py`)

- **Falhas/Erros Identificados:** 
  - **Função duplicada/inativa:** `bot.py` possui uma função `run_bot()` que tenta iniciar o uvicorn na porta `5000`. O `main.py` também possui um `run_bot()` definido, que inicia o uvicorn na porta `5001`. A função dentro de `bot.py` é código inativo e causará confusão se importada incorretamente.
- **Ação Recomendada:** Remover `run_bot()` do arquivo `bot.py` e mover qualquer lógica residual de startup para os eventos do FastAPI no arquivo onde as rotas são injetadas ou manter 100% no `main.py`.

---

## 2. Processamento do Bot (`src/bot.py`)

- **Falhas de Lógica e Bugs Identificados:**
  - **Crash Fatal de Variável (Bug Crítico):** Na linha `74`, durante a extração de imagens (`elif "imageMessage" in message:`), o código verifica `if res and "base64" in res:`. No entanto, a variável `res` **não foi definida** porque a linha `res = await whatsapp_client.download_media(...)` foi esquecida para a tratativa de imagens. Se o usuário enviar uma imagem, causará um `NameError` crashando a comunicação.
  - **Código Desativado:** O fluxo de TTS (conversão de texto em áudio) está implementado mas comentado permanentemente a partir da linha 234.
  - **Variável Isolada / WeakRef:** Foi deixado um comentário explicando que não se pôde usar referências fracas para *Locks* locais, mantendo o dicionário com limite hardcoded (`_USER_LOCKS_MAX`).
- **Ação Recomendada:** Inserir a chamada assíncrona do `download_media` dentro do bloco de tratamento de imagens, assim como foi feito para documento e áudio. Excluir comentários legados e códigos desativados do fluxo final para limpeza. Limpar caracteres mal convertidos (ex: `\u00cd`).

---

## 3. Pipeline de Conhecimento RAG (`src/rag.py`)

- **Funções Inativas/Sem Uso:**
  - `_compress_docs`: Implementada com desativação manual (retorna a própria string de `docs` que entra, com um comentário afirmando que o LLMChainFilter piorava a performance).
- **Lógica Suja e Processos:**
  - Carregamento repetitivo de lógicas de "Fallback" do Indexador (nas linhas 167 e 651). O ideal é abstrair isso para que não polua tanto o `get_qa_chain` quanto a função construtora.
  - Há uma busca `similarity_search` explícita por metadado (fallback) hardcoded com a string `"saldo receita despesa " + query` que força o vetor retornar relatórios sempre que houver falha no filter.
- **Ação Recomendada:** Remover `_compress_docs` de vez caso não vá ser utilizado. Refatorar as chamadas condicionais de Embeddings para um Helper único no `utils/`.

---

## 4. Integração Google Drive (`src/drive_loader.py`)

- **Lógica Orfã / Dead Code:**
  - As linhas 145-151 inicializam a variável `_openai_client` com uma factory (`_get_openai_client`). No entanto, a API da OpenAI **nunca mais é utilizada** ao longo do arquivo inteiro (a versão 3.0 migrou do ChatGPT Vision para `EasyOCR` como escrito nos cabeçalhos e documentação interna). As variáveis continuam carregadas mas estão inativas.
- **Ação Recomendada:** Remover toda a vinculação e importação de `openai` do cabeçalho deste arquivo para poupar memória do processo.

---

## 5. Extração e OCR (`src/document_processor.py`)

- **Problemas Lógicos e Discrepâncias:**
  - Este script tem uma função (`_ocr_pdf_google_vision` e `_ocr_imagem_google_vision`) que utiliza o `google.cloud.vision`. Entretanto, a estrutura raiz do RAG foi desenhada especificamente informando na documentação ("EasyOCR gratuito para imagens") que o Google Vision deixaria de ser utilizado pelas cobranças. 
  - Possui a função privativa `_normalizar_texto` que está replicada e duplicada identicamente com o script `drive_loader.py`.
- **Ação Recomendada:** Consolidar importações em comum como `_normalizar_texto` no repósitorio global (ex: `/utils/text.py`). Validar se o Google Vision realmente ainda precisa estar acionado no extrator de PDFs se o `Docling` / `EasyOCR` preenchem os requisitos de não-custo do projeto.

---

## 6. Rotinas de Banco de Dados (`src/database.py` e `src/instances_db.py`)

- **Falhas de Lógica e Processos:**
  - O arquivo de instâncias tem a função `delete_instance(instance_id)`. Apesar dela excluir do SQLite com êxito, **não há uma limpeza estrutural** das pastas relativas à instância deletada. Como consequência, pastas (`faiss_index_Nome`) e o histórico (`chat_history_Nome.db`) viram arquivos órfãos não rastreados que pesam eternamente no sistema.
  - Ambos os scripts possuem declaração local incorreta de loggers usando `import logging` dentro da exceção em vez do gerenciador global do sistema (`src.utils.logger_manager.logger`).
- **Ação Recomendada:** Centralizar os "logs de error" dos arquivos DB para o logger padrão do escopo (importado no cabeçalho). Otimizar `delete_instance` para varrer e invocar limpeza de disco ou exclusão dos `.db` relativos da mesma instância afetada.

---

## 7. Cliente de Integrações (`src/whatsapp_client.py`)

- **Falhas/Erros Identificados:** 
  - **Argumento inativo:** No pacote payload para chamada de URL `download_media` (linha 63), a montagem lê `getattr(data, "message", data)`. No entanto, como `data` é construído no FastApi Webhook e lido no fluxo como `dict`, `getattr()` não extrai de dicts e isso torna a função vulnerável.
- **Ação Recomendada:** Limpar requisições mortas (ex: `send_audio` retornando Hardcoded `not_implemented` para dar espaço de processamento futuro que efetivamente mande áudio no nodeJS). Melhorar verificação de dados em JSON nas requests POST.

---

### Observações Finais de Processamento Rápido
**O projeto conta com rotinas maduras (`psutil` monitorando memória dinamicamente, limite de Locks de requisições wpp e sistema hierárquico).** Contudo, as refatorações manuais e pontuais descritas acima (como o conserto **Crítico** da variável `res` apagada na consulta de imagem) já trarão muito maior estabilidade de servidor a longo prazo.

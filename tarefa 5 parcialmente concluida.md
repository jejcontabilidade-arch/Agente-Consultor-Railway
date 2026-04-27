# Auditoria e Plano de Refatoração: Sistema de Aprendizado e Desaprendizado (JOTA)

Esta é a auditoria completa das capacidades atuais de RAG (Retrieval-Augmented Generation) do Agente JOTA e o plano para a criação do "melhor agente de IA controlável", focando especificamente no gerenciamento da base de conhecimento (Aprender e Desaprender).

## Auditoria do Sistema Atual

Atualmente, o JOTA possui três principais formas de injetar conhecimento (Aprender):

1. **Upload de Arquivos Locais (PDF, JSON, CSV, XLSX, etc.):**
   - Os arquivos são salvos fisicamente na pasta `faiss_index_{instancia}/uploads/`.
   - O sistema lê esses arquivos e extrai os textos, segmentando-os (chunks) e salvando no banco de dados vetorial FAISS.
2. **Aprendizado via Links do Google Drive (Arquivos Individuais):**
   - Através do endpoint `/api/drive-learn`, o usuário cola um link do Google Drive.
   - O sistema usa a API do Google para baixar o arquivo, extrair o texto, gerar os vetores e inserir no FAISS, atualizando o `index_meta.json`.
3. **Aprendizado em Massa via Pastas do Google Drive:**
   - O usuário pode configurar IDs de pastas. O JOTA varre as pastas regularmente e indexa tudo. Esses IDs ficam salvos no `drive_config.json`.

### O Problema Identificado (Falha no "Desaprender")

O endpoint de exclusão de conhecimento (`DELETE /api/indexed-docs/{file_id}`) no painel atualmente possui uma **falha lógica grave**:
- Ele remove os fragmentos do documento apenas do banco de dados FAISS (vetores) e do `index_meta.json`.
- **Porém**, ele não apaga o arquivo físico da pasta `uploads/` nem remove o link do arquivo do `drive_config.json`.
- Como o JOTA possui um "Scheduler" (agendador de reindexação automática) ou quando o usuário clica em "Reconstruir Índice", o sistema encontra o arquivo físico ou o link do drive novamente e **reaprende** o que foi apagado! Isso cria um "agente teimoso" que se recusa a desaprender algo.

---

## User Review Required

> [!IMPORTANT]
> Aprovação do Plano de Ação
> Por favor, revise o plano de implementação abaixo. Ele propõe alterar a forma como os arquivos são removidos e como o painel interage com a base de conhecimento. Se concordar, prosseguiremos com a execução.

---

## Proposed Changes

Para tornar o sistema de aprendizado do JOTA cirúrgico, robusto e perfeitamente controlável pelo painel, implementaremos as seguintes mudanças:

### 1. Refatoração do Endpoint de Exclusão (Backend)
Modificaremos a lógica de desaprendizado em `src/api/dashboard_api.py` para garantir a **Erradicação da Fonte**:

#### [MODIFY] `src/api/dashboard_api.py`
- Na rota `@router.delete("/api/indexed-docs/{file_id}")`:
  - **Se for arquivo local:** Além de remover do FAISS, identificar o caminho do arquivo (`doc_meta.metadata.get("source")`) e aplicar `os.remove(caminho_fisico)` para apagar o arquivo permanentemente da pasta `uploads/`.
  - **Se for link do Google Drive:** Identificar se o ID do arquivo ou pasta consta no arquivo `drive_config.json` da instância. Se sim, removê-lo da lista e re-salvar o JSON, garantindo que o Agendador nunca mais o procure.

### 2. Aprimoramento da Interface do Painel (Frontend)
O painel precisa fornecer total transparência sobre o que o Agente sabe.

#### [MODIFY] `src/ui/templates/dashboard.html` e `src/ui/static/js/dashboard.js`
- **Tabela de Conhecimentos Segmentada:** Criar abas ou colunas visuais que diferenciem "Arquivos Locais", "Links do Drive" e "Memórias Financeiras".
- **Lixeira Funcional:** O botão de exclusão (lixeira) irá chamar o novo endpoint refatorado. Implementar uma caixa de confirmação (ex: *"Tem certeza que deseja fazer o agente desaprender este documento?"*).
- **Feedback Visual Instantâneo:** Após a exclusão, a interface atualizará a tabela sem precisar de F5 e mostrará um aviso (Toast) confirmando que os vetores e a fonte foram erradicados.

### 3. Melhoria na Auditoria e Logs do Aprendizado
#### [MODIFY] `src/rag.py` e `src/drive_loader.py`
- Adicionar validações mais estritas para evitar "sobreposição" de conhecimento: se um documento atualizado for aprendido, o sistema garantirá a limpeza automática da versão antiga antes de inserir a nova (Evitando canibalização de contexto e alucinações).

---

## Verification Plan

### Automated Tests
1. Fazer upload de um arquivo de teste e verificar se ele aparece no painel.
2. Clicar na "Lixeira" no painel.
3. Verificar no servidor se o arquivo sumiu fisicamente da pasta `uploads/`.
4. Disparar um comando de "Rebuild" e confirmar que a informação deletada **não voltou** à memória do agente.

### Manual Verification
1. Colar um Link do Google Drive para aprendizado.
2. Confirmar que o JOTA aprende e responde sobre ele.
3. Clicar na lixeira.
7. Tentar fazer uma pergunta sobre o arquivo e confirmar que o JOTA "esqueceu" a informação, respondendo que não sabe.

---

## Progresso da Implementação

### Passo 1: Refatoração do Endpoint de Exclusão (Concluído)
- **Arquivo:** `src/api/dashboard_api.py`
- **Ação:** Atualizada a rota `DELETE /api/indexed-docs/{file_id}`.
- **Implementação:** Agora, além de remover os fragmentos do FAISS/Pinecone e os arquivos físicos correspondentes no diretório `uploads/`, o sistema acessa o `drive_config.json` e remove ativamente o `file_id` das listas `file_ids` e `folder_ids`. Isso garante a **Erradicação da Fonte**, impedindo que o agendador reindexe arquivos do Google Drive que foram explicitamente apagados pelo usuário no painel.

### Passo 2: Aprimoramento da Interface do Painel (Concluído)
- **Arquivo:** `src/ui/index.html`
- **Ação:** Atualizada a função de renderização `loadIndexedDocs()` e a ação `deleteIndexedDoc()`.
- **Implementação:** Foi adicionada a coluna **"Tipo"** na interface com badges visuais que classificam automaticamente cada conhecimento ("Local", "Drive", "Financeiro"). O botão de lixeira agora exige confirmação com aviso sobre a erradicação permanente. Além disso, a remoção da linha acontece instantaneamente (`row.remove()`) exibindo um "Toast" (notificação visual de sucesso) sem exigir reload da página (F5).

### Passo 3: Melhoria na Auditoria e Prevenção de Canibalização (Concluído)
- **Arquivo:** `src/api/dashboard_api.py`
- **Ação:** Atualizada a lógica de reindexação individual na função `_run_reindex_single()`.
- **Implementação:** Inserida uma verificação antes da indexação: se o documento já constar na base de conhecimento (meta-dados existentes), o sistema buscará os "chunks" (fragmentos) anteriores no vectorstore e fará um `vs.delete(ids_to_delete)`. Somente depois disso a nova versão do arquivo é aprendida. Isso extirpa completamente o risco de sobreposição de versões (onde o Agente saberia as duas versões e poderia "alucinar" respostas).

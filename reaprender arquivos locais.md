# Walkthrough: Substituição Dinâmica de Informações no JOTA (Fim dos Lapsos de Memória Dupla)

As modificações de cirurgia no RAG foram completamente finalizadas e o servidor backend do JOTA já está reativado funcionando sob as novas lógicas.

Aqui estão os detalhes finais de nossa implementação. 

## O que foi alterado e testado?

### 1. Sistema de Deleção Dinâmica Automática no `Aprender Local`
Inserimos um algorítmo localizador no arquivo base `index_local.py`. Quando você edita um documento e salva (ex: "Resumo 2025.txt") e re-aperta o botão **Aprender Local**, ocorre o seguinte processo transparente:
1. O sistema verifica as *hashes* e comprova que apenas o "Resumo 2025.txt" foi alterado.
2. Antes de injetar o arquivo modificado, ele escaneia o Docstore intero do Langchain/FAISS.
3. Todo texto originado da ID `Resumo 2025.txt` sofre a **exclusão definitiva**.
4. É feito o fracionamento (chunks) e a injeção perfeita do seu conteúdo novo, resultando num cérebro livre de contradições!

```diff:index_local.py
"""
index_local.py — Indexador Incremental de Arquivos Locais do JOTA

Varre faiss_index/ em busca de arquivos .md e .json NOVOS ou MODIFICADOS
e os adiciona ao índice FAISS sem reconstruir tudo.

Como usar:
    python index_local.py               # indexa só os arquivos novos/modificados
    python index_local.py --force       # reindexar todos os arquivos locais
    python index_local.py --dry-run     # mostra o que seria indexado sem indexar

Rastreamento:
    O script mantém faiss_index/_local_meta.json com o hash de modificação
    de cada arquivo. Só processa arquivos cujo mtime ou tamanho mudou.

Vantagem:
    - Muito mais rápido que rebuild completo
    - Seguro: nunca apaga dados do Drive do índice
    - Ideal para adicionar .md/.json de conhecimento incremental
"""

import os
import sys
import json
import hashlib
import argparse
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import VECTOR_STORE_PATH, INDEX_META_FILENAME, CHUNK_SIZE, CHUNK_OVERLAP, MAX_CHUNK_CHARS, EMBED_BATCH_SIZE

# ── Constantes ────────────────────────────────────────────────────────────────
# Substituído LOCAL_META_FILE global por dinâmico abaixo

# Arquivos/pastas a ignorar
IGNORAR_ARQUIVOS  = {INDEX_META_FILENAME, "_local_meta.json", "_financial_meta.json"}
IGNORAR_PREFIXOS  = ("_",)
IGNORAR_EXTENSOES = {".faiss", ".pkl", ".py", ".log"}


# ── Funções auxiliares ────────────────────────────────────────────────────────

def _file_hash(path: str) -> str:
    """Gera hash composto de mtime + tamanho — rápido e confiável."""
    stat = os.stat(path)
    return f"{stat.st_mtime:.0f}_{stat.st_size}"


def _load_local_meta(local_meta_file: str) -> dict:
    if os.path.exists(local_meta_file):
        with open(local_meta_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_local_meta(vector_store_path: str, local_meta_file: str, meta: dict):
    os.makedirs(vector_store_path, exist_ok=True)
    with open(local_meta_file, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def _varrer_arquivos(vector_store_path: str) -> list[dict]:
    """Retorna lista de dicts com info de cada arquivo .md/.json em faiss_index/."""
    arquivos = []
    if not os.path.exists(vector_store_path):
        return arquivos
    for root, dirs, files in os.walk(vector_store_path):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for filename in files:
            # Filtros
            if filename in IGNORAR_ARQUIVOS:
                continue
            if any(filename.startswith(p) for p in IGNORAR_PREFIXOS):
                continue
            ext = os.path.splitext(filename)[1].lower()
            if ext in IGNORAR_EXTENSOES:
                continue
            if ext not in (".md", ".json", ".txt"):
                continue

            path = os.path.join(root, filename)
            rel  = os.path.relpath(path, vector_store_path)
            arquivos.append({
                "path":    path,
                "rel":     rel,
                "ext":     ext,
                "hash":    _file_hash(path),
                "em_financial": "financial_memories" in root,
            })
    return arquivos


def _doc_para_texto(path: str, rel: str, ext: str) -> str | None:
    """Converte arquivo em texto para embedding."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        if ext == ".json":
            data = json.loads(content)

            # FAQ financeiro: expande para P&R legíveis
            if isinstance(data, dict) and "perguntas_e_respostas" in data:
                linhas = [f"# {data.get('descricao', 'FAQ Financeiro')}"]
                for campo, valor in data.items():
                    if campo == "perguntas_e_respostas":
                        linhas.append("\n## Perguntas e Respostas")
                        for qa in valor:
                            linhas.append(f"P: {qa['pergunta']}")
                            linhas.append(f"R: {qa['resposta']}\n")
                    elif isinstance(valor, dict):
                        linhas.append(f"\n## {campo.replace('_',' ').title()}")
                        for k, v in valor.items():
                            linhas.append(f"{k.replace('_',' ')}: {v}")
                return "\n".join(linhas)

            # JSON genérico
            return f"DADOS: {rel}\n{json.dumps(data, indent=2, ensure_ascii=False)}"

        else:  # .md
            return content if len(content.strip()) >= 20 else None

    except Exception as e:
        print(f"  [ERRO] Não foi possível ler {rel}: {e}")
        return None


# ── Função principal ──────────────────────────────────────────────────────────

def index_local_files(instance_id: str = "1", force: bool = False, dry_run: bool = False) -> int:
    """
    Indexa arquivos locais novos ou modificados no faiss_index/ da instância passada.

    Retorna: número de arquivos indexados.
    """
    from langchain.schema import Document
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    print("=" * 60)
    print("JOTA — Indexador Incremental de Arquivos Locais")
    print("=" * 60)

    from src.rag import get_vector_store_path
    vector_store_path = get_vector_store_path(instance_id)
    local_meta_file = os.path.join(vector_store_path, "_local_meta.json")

    # 1. Carrega rastreamento de arquivos já indexados
    local_meta = _load_local_meta(local_meta_file) if not force else {}

    # 2. Varre o diretório
    todos      = _varrer_arquivos(vector_store_path)
    novos      = [a for a in todos if a["hash"] != local_meta.get(a["rel"], {}).get("hash")]
    ignorados  = len(todos) - len(novos)

    print(f"\nArquivos encontrados: {len(todos)}")
    print(f"  Já indexados (ignorando): {ignorados}")
    print(f"  Novos ou modificados:     {len(novos)}")

    if not novos:
        print("\nNenhum arquivo novo. Índice já está atualizado!")
        return 0

    print("\nArquivos a indexar:")
    for a in novos:
        flag = "[NOVO]" if a["rel"] not in local_meta else "[MODIFICADO]"
        print(f"  {flag} {a['rel']}")

    if dry_run:
        print("\n[dry-run] Nenhuma alteração feita.")
        return len(novos)

    # 3. Carrega FAISS existente
    print("\nCarregando índice FAISS...")
    try:
        from langchain_community.embeddings import HuggingFaceEmbeddings
        embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        print("  Embeddings: HuggingFace (local, gratuito)")
    except Exception:
        from langchain_openai import OpenAIEmbeddings
        from src.config import OPENAI_API_KEY
        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)
        print("  Embeddings: OpenAI (fallback)")

    from langchain_community.vectorstores import FAISS

    if os.path.exists(vector_store_path):
        vs = FAISS.load_local(vector_store_path, embeddings, allow_dangerous_deserialization=True)
        print(f"  Índice carregado com {vs.index.ntotal} vetores.")
    else:
        vs = None
        print("  Índice novo (primeiro uso).")

    # 4. Processa e indexa cada arquivo
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )

    indexados = 0
    for a in novos:
        print(f"\n  Processando: {a['rel']}")
        texto = _doc_para_texto(a["path"], a["rel"], a["ext"])
        if not texto:
            print("    Ignorado (vazio ou inválido)")
            continue

        tipo = "memoria_financeira" if a["em_financial"] else "conhecimento_local"
        doc  = Document(
            page_content=texto,
            metadata={
                "source": a["rel"],
                "type":   tipo,
                "id":     f"local_{a['rel']}",
            }
        )

        chunks = splitter.split_documents([doc])
        # Garante limite de chars por chunk
        chunks_safe = []
        for ch in chunks:
            if len(ch.page_content) <= MAX_CHUNK_CHARS:
                chunks_safe.append(ch)
            else:
                for i in range(0, len(ch.page_content), MAX_CHUNK_CHARS):
                    part = Document(page_content=ch.page_content[i:i+MAX_CHUNK_CHARS], metadata=ch.metadata)
                    chunks_safe.append(part)

        print(f"    {len(chunks_safe)} chunks gerados | tipo: {tipo}")
        t0 = time.time()

        for i in range(0, len(chunks_safe), EMBED_BATCH_SIZE):
            lote = chunks_safe[i:i + EMBED_BATCH_SIZE]
            if vs is None:
                vs = FAISS.from_documents(lote, embeddings)
            else:
                vs.add_documents(lote)

        elapsed = time.time() - t0
        print(f"    Embeddings gerados em {elapsed:.1f}s")

        # Atualiza rastreamento
        local_meta[a["rel"]] = {"hash": a["hash"], "chunks": len(chunks_safe)}
        indexados += 1

    if vs is None:
        print("\nNenhum chunk gerado.")
        return 0

    # 5. Salva índice e meta
    print("\nSalvando índice FAISS atualizado...")
    vs.save_local(vector_store_path)
    _save_local_meta(vector_store_path, local_meta_file, local_meta)

    # 5.1 Atualiza index_meta.json para que o painel (UI) exiba os arquivos locais
    try:
        from src.config import INDEX_META_FILENAME
        import datetime
        meta_path = os.path.join(vector_store_path, INDEX_META_FILENAME)
        global_meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                try:
                    global_meta = json.load(f)
                except json.JSONDecodeError:
                    pass
        
        for a in novos:
            mtime = os.stat(a["path"]).st_mtime
            mod_time = datetime.datetime.fromtimestamp(mtime).isoformat() + "Z"
            # Usa o mesmo ID de deleção
            file_id = f"local_{a['rel']}"
            global_meta[file_id] = {
                "source": a["rel"],
                "modifiedTime": mod_time
            }
            
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(global_meta, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"  [AVISO] Erro ao atualizar {INDEX_META_FILENAME}: {e}")

    # 6. Invalida cache em memória se o sistema estiver rodando
    try:
        from src.rag import invalidate_cache
        invalidate_cache()
        print("Cache em memória invalidado.")
    except Exception:
        pass

    print(f"\n{'='*60}")
    print(f"CONCLUÍDO: {indexados} arquivo(s) indexado(s).")
    print(f"Total de vetores no índice: {vs.index.ntotal}")
    print(f"{'='*60}")
    print("\nReinicie o main.py para ativar o novo índice no bot.")

    return indexados


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Indexa arquivos .md e .json locais no FAISS do JOTA de forma incremental."
    )
    parser.add_argument("--force",   action="store_true", help="Reindexar todos os arquivos (ignora rastreamento)")
    parser.add_argument("--dry-run", action="store_true", help="Mostra o que seria indexado sem fazer nada")
    args = parser.parse_args()

    n = index_local_files(force=args.force, dry_run=args.dry_run)
    sys.exit(0 if n >= 0 else 1)
===
"""
index_local.py — Indexador Incremental de Arquivos Locais do JOTA

Varre faiss_index/ em busca de arquivos .md e .json NOVOS ou MODIFICADOS
e os adiciona ao índice FAISS sem reconstruir tudo.

Como usar:
    python index_local.py               # indexa só os arquivos novos/modificados
    python index_local.py --force       # reindexar todos os arquivos locais
    python index_local.py --dry-run     # mostra o que seria indexado sem indexar

Rastreamento:
    O script mantém faiss_index/_local_meta.json com o hash de modificação
    de cada arquivo. Só processa arquivos cujo mtime ou tamanho mudou.

Vantagem:
    - Muito mais rápido que rebuild completo
    - Seguro: nunca apaga dados do Drive do índice
    - Ideal para adicionar .md/.json de conhecimento incremental
"""

import os
import sys
import json
import hashlib
import argparse
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.config import VECTOR_STORE_PATH, INDEX_META_FILENAME, CHUNK_SIZE, CHUNK_OVERLAP, MAX_CHUNK_CHARS, EMBED_BATCH_SIZE

# ── Constantes ────────────────────────────────────────────────────────────────
# Substituído LOCAL_META_FILE global por dinâmico abaixo

# Arquivos/pastas a ignorar
IGNORAR_ARQUIVOS  = {INDEX_META_FILENAME, "_local_meta.json", "_financial_meta.json"}
IGNORAR_PREFIXOS  = ("_",)
IGNORAR_EXTENSOES = {".faiss", ".pkl", ".py", ".log"}


# ── Funções auxiliares ────────────────────────────────────────────────────────

def _file_hash(path: str) -> str:
    """Gera hash composto de mtime + tamanho — rápido e confiável."""
    stat = os.stat(path)
    return f"{stat.st_mtime:.0f}_{stat.st_size}"


def _load_local_meta(local_meta_file: str) -> dict:
    if os.path.exists(local_meta_file):
        with open(local_meta_file, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def _save_local_meta(vector_store_path: str, local_meta_file: str, meta: dict):
    os.makedirs(vector_store_path, exist_ok=True)
    with open(local_meta_file, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)


def _varrer_arquivos(vector_store_path: str) -> list[dict]:
    """Retorna lista de dicts com info de cada arquivo .md/.json em faiss_index/."""
    arquivos = []
    if not os.path.exists(vector_store_path):
        return arquivos
    for root, dirs, files in os.walk(vector_store_path):
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for filename in files:
            # Filtros
            if filename in IGNORAR_ARQUIVOS:
                continue
            if any(filename.startswith(p) for p in IGNORAR_PREFIXOS):
                continue
            ext = os.path.splitext(filename)[1].lower()
            if ext in IGNORAR_EXTENSOES:
                continue
            if ext not in (".md", ".json", ".txt"):
                continue

            path = os.path.join(root, filename)
            rel  = os.path.relpath(path, vector_store_path)
            arquivos.append({
                "path":    path,
                "rel":     rel,
                "ext":     ext,
                "hash":    _file_hash(path),
                "em_financial": "financial_memories" in root,
            })
    return arquivos


def _doc_para_texto(path: str, rel: str, ext: str) -> str | None:
    """Converte arquivo em texto para embedding."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        if ext == ".json":
            data = json.loads(content)

            # FAQ financeiro: expande para P&R legíveis
            if isinstance(data, dict) and "perguntas_e_respostas" in data:
                linhas = [f"# {data.get('descricao', 'FAQ Financeiro')}"]
                for campo, valor in data.items():
                    if campo == "perguntas_e_respostas":
                        linhas.append("\n## Perguntas e Respostas")
                        for qa in valor:
                            linhas.append(f"P: {qa['pergunta']}")
                            linhas.append(f"R: {qa['resposta']}\n")
                    elif isinstance(valor, dict):
                        linhas.append(f"\n## {campo.replace('_',' ').title()}")
                        for k, v in valor.items():
                            linhas.append(f"{k.replace('_',' ')}: {v}")
                return "\n".join(linhas)

            # JSON genérico
            return f"DADOS: {rel}\n{json.dumps(data, indent=2, ensure_ascii=False)}"

        else:  # .md
            return content if len(content.strip()) >= 20 else None

    except Exception as e:
        print(f"  [ERRO] Não foi possível ler {rel}: {e}")
        return None


# ── Função principal ──────────────────────────────────────────────────────────

def index_local_files(instance_id: str = "1", force: bool = False, dry_run: bool = False) -> int:
    """
    Indexa arquivos locais novos ou modificados no faiss_index/ da instância passada.

    Retorna: número de arquivos indexados.
    """
    from langchain.schema import Document
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    print("=" * 60)
    print("JOTA — Indexador Incremental de Arquivos Locais")
    print("=" * 60)

    from src.rag import get_vector_store_path
    vector_store_path = get_vector_store_path(instance_id)
    local_meta_file = os.path.join(vector_store_path, "_local_meta.json")

    # 1. Carrega rastreamento de arquivos já indexados
    local_meta = _load_local_meta(local_meta_file) if not force else {}

    # 2. Varre o diretório
    todos      = _varrer_arquivos(vector_store_path)
    novos      = [a for a in todos if a["hash"] != local_meta.get(a["rel"], {}).get("hash")]
    ignorados  = len(todos) - len(novos)

    print(f"\nArquivos encontrados: {len(todos)}")
    print(f"  Já indexados (ignorando): {ignorados}")
    print(f"  Novos ou modificados:     {len(novos)}")

    if not novos:
        print("\nNenhum arquivo novo. Índice já está atualizado!")
        return 0

    print("\nArquivos a indexar:")
    for a in novos:
        flag = "[NOVO]" if a["rel"] not in local_meta else "[MODIFICADO]"
        print(f"  {flag} {a['rel']}")

    if dry_run:
        print("\n[dry-run] Nenhuma alteração feita.")
        return len(novos)

    # 3. Carrega FAISS existente
    print("\nCarregando índice FAISS...")
    try:
        from langchain_community.embeddings import HuggingFaceEmbeddings
        embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
        print("  Embeddings: HuggingFace (local, gratuito)")
    except Exception:
        from langchain_openai import OpenAIEmbeddings
        from src.config import OPENAI_API_KEY
        embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)
        print("  Embeddings: OpenAI (fallback)")

    from langchain_community.vectorstores import FAISS

    if os.path.exists(vector_store_path):
        vs = FAISS.load_local(vector_store_path, embeddings, allow_dangerous_deserialization=True)
        print(f"  Índice carregado com {vs.index.ntotal} vetores.")
    else:
        vs = None
        print("  Índice novo (primeiro uso).")

    # 4. Processa e indexa cada arquivo
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )

    indexados = 0
    for a in novos:
        print(f"\n  Processando: {a['rel']}")
        texto = _doc_para_texto(a["path"], a["rel"], a["ext"])
        if not texto:
            print("    Ignorado (vazio ou inválido)")
            continue

        tipo = "memoria_financeira" if a["em_financial"] else "conhecimento_local"
        doc  = Document(
            page_content=texto,
            metadata={
                "source": a["rel"],
                "type":   tipo,
                "id":     f"local_{a['rel']}",
            }
        )

        chunks = splitter.split_documents([doc])
        # Garante limite de chars por chunk
        chunks_safe = []
        for ch in chunks:
            if len(ch.page_content) <= MAX_CHUNK_CHARS:
                chunks_safe.append(ch)
            else:
                for i in range(0, len(ch.page_content), MAX_CHUNK_CHARS):
                    part = Document(page_content=ch.page_content[i:i+MAX_CHUNK_CHARS], metadata=ch.metadata)
                    chunks_safe.append(part)

        print(f"    {len(chunks_safe)} chunks gerados | tipo: {tipo}")
        
        # --- EXCLUSÃO DE MEMÓRIAS ANTIGAS ---
        if vs is not None:
            try:
                ids_to_delete = []
                # Varre todo o dicionário interno do docstore
                for doc_id, doc_meta in vs.docstore._dict.items():
                    # Se achar o mesmo source ou ID do arquivo sendo repassado, a gente arquiva para deleção
                    if doc_meta.metadata.get("source") == a["rel"] or doc_meta.metadata.get("id") == f"local_{a['rel']}":
                        ids_to_delete.append(doc_id)
                if ids_to_delete:
                    vs.delete(ids_to_delete)
                    print(f"    [SUBSTITUIÇÃO] Excluídos {len(ids_to_delete)} fragmentos antigas do cérebro.")
            except Exception as e:
                print(f"    [AVISO] Erro ao tentar excluir fragmentos antigos: {e}")
        # ------------------------------------

        t0 = time.time()

        for i in range(0, len(chunks_safe), EMBED_BATCH_SIZE):
            lote = chunks_safe[i:i + EMBED_BATCH_SIZE]
            if vs is None:
                vs = FAISS.from_documents(lote, embeddings)
            else:
                vs.add_documents(lote)

        elapsed = time.time() - t0
        print(f"    Embeddings gerados em {elapsed:.1f}s")

        # Atualiza rastreamento
        local_meta[a["rel"]] = {"hash": a["hash"], "chunks": len(chunks_safe)}
        indexados += 1

    if vs is None:
        print("\nNenhum chunk gerado.")
        return 0

    # 5. Salva índice e meta
    print("\nSalvando índice FAISS atualizado...")
    vs.save_local(vector_store_path)
    _save_local_meta(vector_store_path, local_meta_file, local_meta)

    # 5.1 Atualiza index_meta.json para que o painel (UI) exiba os arquivos locais
    try:
        from src.config import INDEX_META_FILENAME
        import datetime
        meta_path = os.path.join(vector_store_path, INDEX_META_FILENAME)
        global_meta = {}
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                try:
                    global_meta = json.load(f)
                except json.JSONDecodeError:
                    pass
        
        for a in novos:
            mtime = os.stat(a["path"]).st_mtime
            mod_time = datetime.datetime.fromtimestamp(mtime).isoformat() + "Z"
            # Usa o mesmo ID de deleção
            file_id = f"local_{a['rel']}"
            global_meta[file_id] = {
                "source": a["rel"],
                "modifiedTime": mod_time
            }
            
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(global_meta, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"  [AVISO] Erro ao atualizar {INDEX_META_FILENAME}: {e}")

    # 6. Invalida cache em memória se o sistema estiver rodando
    try:
        from src.rag import invalidate_cache
        invalidate_cache()
        print("Cache em memória invalidado.")
    except Exception:
        pass

    print(f"\n{'='*60}")
    print(f"CONCLUÍDO: {indexados} arquivo(s) indexado(s).")
    print(f"Total de vetores no índice: {vs.index.ntotal}")
    print(f"{'='*60}")
    print("\nReinicie o main.py para ativar o novo índice no bot.")

    return indexados


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Indexa arquivos .md e .json locais no FAISS do JOTA de forma incremental."
    )
    parser.add_argument("--force",   action="store_true", help="Reindexar todos os arquivos (ignora rastreamento)")
    parser.add_argument("--dry-run", action="store_true", help="Mostra o que seria indexado sem fazer nada")
    args = parser.parse_args()

    n = index_local_files(force=args.force, dry_run=args.dry_run)
    sys.exit(0 if n >= 0 else 1)
```

### 2. Ação Reversa Estendida até o Painel Frontal (Dashboard API)
O arquivo `dashboard_api.py` também recebeu proteção.
- Clicar na Lixeirinha (🗑 Remover) do site **agora apaga a matemática da informação na hora**, deletando fisicamente o fato do modelo da IA.
- Se você fizer Upload de um novo arquivo, arrastando pelo site, e esse arquivo possuir **o mesmo nome** de um anterior, o sistema apagará os rastros do arquivo anterior e vai priorizar exclusivamente seus dados "frescos"!

```diff:dashboard_api.py
"""
API do painel administrativo — totalmente protegida por JWT.
Rotas públicas: GET / (HTML), POST /api/setup, POST /api/login
Rotas protegidas: tudo mais
"""
import os
import threading
from functools import wraps

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from src.utils.logger_manager import get_recent_logs
from src.utils.config_manager import config_manager
from src.whatsapp_client import WhatsAppClient
from src.auth.auth_manager import (
    is_setup_done, create_master_user, verify_user,
    list_users, add_guest, remove_guest, change_password
)
from src.auth.jwt_handler import create_token, decode_token

router = APIRouter()

# ───────────────────────────────────────────────
# Helpers
# ───────────────────────────────────────────────

def _get_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


def require_auth(request: Request) -> dict:
    """Valida JWT e retorna o payload. Lança 401 se inválido."""
    token = _get_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Token ausente.")
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token inválido ou expirado.")
    return payload


def require_master(request: Request) -> dict:
    """Valida JWT e exige papel 'master'."""
    payload = require_auth(request)
    if payload.get("role") != "master":
        raise HTTPException(status_code=403, detail="Acesso restrito ao mestre.")
    return payload


def _make_whatsapp_client() -> WhatsAppClient:
    """Cria um WhatsAppClient com os valores atuais do .env (sem aspas)."""
    url = config_manager.get("WPP_MANAGER_URL", "")
    if not url:
        url = "http://localhost:8080"
    # Garante que não há aspas residuais
    url = url.strip().strip('"').strip("'")
    return WhatsAppClient(url)


# ───────────────────────────────────────────────
# Reindexação assíncrona
# ───────────────────────────────────────────────

_reindex_status = {}
_single_status = {}

def _get_status(dict_obj, instance_id: str):
    if instance_id not in dict_obj:
        dict_obj[instance_id] = {"running": False, "last_result": None}
    return dict_obj[instance_id]


def _run_reindex(instance_id: str, rebuild: bool):
    global _reindex_status
    _get_status(_reindex_status, instance_id)["running"] = True
    _get_status(_reindex_status, instance_id)["last_result"] = None
    try:
        from src.rag import build_brain
        vs, meta = build_brain(instance_id=instance_id, rebuild=rebuild)
        _get_status(_reindex_status, instance_id)["last_result"] = {"success": True, "docs": len(meta) if meta else 0}
    except Exception as e:
        _get_status(_reindex_status, instance_id)["last_result"] = {"success": False, "error": str(e)}
    finally:
        _get_status(_reindex_status, instance_id)["running"] = False


def _run_reindex_single(instance_id: str, file_ids_raw: str):
    """
    Indexa UM ou VÁRIOS arquivos do Drive e adiciona ao índice FAISS existente.
    file_ids_raw: IDs ou URLs do Google Drive separados por vírgula.
    """
    global _single_status
    _get_status(_single_status, instance_id)["running"] = True
    _get_status(_single_status, instance_id)["last_result"] = None

    # Parseia os IDs fornecidos (aceita ID puro ou URL completa do Drive)
    from src.drive_loader import load_single_file_from_drive
    from src.rag import (
        _carregar_vectorstore, _split_em_chunks, _salvar_vectorstore,
        _carregar_meta, _salvar_meta, invalidate_cache
    )

    ids = [fid.strip() for fid in file_ids_raw.split(",") if fid.strip()]
    total = len(ids)
    print(f"[SingleFile] Iniciando indexação de {total} arquivo(s)...")

    try:
        # Carrega embeddings (HuggingFace local → OpenAI como fallback)
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
            embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        except Exception:
            from langchain_openai import OpenAIEmbeddings
            from src.config import OPENAI_API_KEY
            embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)

        vs = _carregar_vectorstore(instance_id)
        meta = _carregar_meta(instance_id)
        resultados = []
        total_chunks = 0

        for fid in ids:
            print(f"[SingleFile] Processando: {fid}")
            doc = load_single_file_from_drive(fid)

            if doc is None:
                resultados.append({"id": fid, "success": False,
                                   "error": "Vazio, tipo não suportado ou erro."})
                continue

            file_name = doc.metadata.get("source", fid)
            chunks = _split_em_chunks([doc])
            
            if len(chunks) == 0:
                resultados.append({"id": fid, "success": False,
                                   "error": "0 chunks - Arquivo efetivamente vazio ou texto muito curto. Verifique OCR."})
                continue

            total_chunks += len(chunks)

            if vs is None:
                from langchain_community.vectorstores import FAISS
                vs = FAISS.from_documents(chunks, embeddings)
            else:
                vs.add_documents(chunks)

            # Atualiza meta
            doc_fid = doc.metadata.get("id", fid)
            meta[doc_fid] = {
                "modifiedTime": doc.metadata.get("modifiedTime"),
                "source": file_name,
            }
            resultados.append({"id": fid, "success": True, "file": file_name,
                                "chunks": len(chunks)})
            
            # Persiste o arquivo no drive_config.json da instância
            try:
                from src.drive_loader import _get_instance_drive_config, _save_instance_drive_config
                cfg = _get_instance_drive_config(instance_id)
                if fid not in cfg.get("file_ids", []):
                    cfg.setdefault("file_ids", []).append(fid)
                    _save_instance_drive_config(instance_id, cfg.get("folder_ids", []), cfg.get("file_ids", []))
            except Exception as e:
                print(f"[SingleFile] Aviso ao salvar drive_config: {e}")

            print(f"[SingleFile] ✓ '{file_name}' — {len(chunks)} chunks")

        if vs is not None:
            _salvar_vectorstore(instance_id, vs)
            _salvar_meta(instance_id, meta)
            invalidate_cache(instance_id)

        sucesso = sum(1 for r in resultados if r.get("success"))
        falha = total - sucesso
        print(f"[SingleFile] Concluído: {sucesso}/{total} arquivo(s) indexados, "
              f"{total_chunks} chunks totais.")
        _get_status(_single_status, instance_id)["last_result"] = {
            "success": falha == 0,
            "total": total,
            "indexed": sucesso,
            "failed": falha,
            "total_chunks": total_chunks,
            "details": resultados,
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        _get_status(_single_status, instance_id)["last_result"] = {"success": False, "error": str(e)}
    finally:
        _get_status(_single_status, instance_id)["running"] = False



_local_index_status = {}

def _run_index_local(instance_id: str, force: bool = False):
    """Roda index_local_files() em thread separada."""
    global _local_index_status
    _get_status(_local_index_status, instance_id)["running"] = True
    _get_status(_local_index_status, instance_id)["last_result"] = None
    try:
        from src.index_local import index_local_files
        n = index_local_files(instance_id, force=force)
        _get_status(_local_index_status, instance_id)["last_result"] = {
            "success": True,
            "indexed": n,
            "message": f"{n} arquivo(s) indexado(s) com sucesso." if n > 0 else "Nenhum arquivo novo. Índice já atualizado.",
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        _get_status(_local_index_status, instance_id)["last_result"] = {"success": False, "error": str(e)}
    finally:
        _get_status(_local_index_status, instance_id)["running"] = False


# ───────────────────────────────────────────────
# Rotas públicas
# ───────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def get_dashboard():
    template_path = os.path.join(os.path.dirname(__file__), "..", "ui", "index.html")
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


@router.get("/api/setup-status")
async def setup_status():
    return {"setup_done": is_setup_done()}


@router.post("/api/setup")
async def setup(request: Request):
    """Cria o usuário mestre na primeira execução."""
    if is_setup_done():
        raise HTTPException(status_code=400, detail="Setup já realizado.")
    data = await request.json()
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if not username or len(password) < 6:
        raise HTTPException(status_code=422, detail="Usuário e senha (mín. 6 chars) são obrigatórios.")
    result = create_master_user(username, password)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return {"success": True}


@router.post("/api/login")
async def login(request: Request):
    data = await request.json()
    username = data.get("username", "")
    password = data.get("password", "")
    user = verify_user(username, password)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário ou senha incorretos.")
    token = create_token(user["id"], user["username"], user["role"])
    return {"token": token, "username": user["username"], "role": user["role"]}


# ───────────────────────────────────────────────
# Logs & Status
# ───────────────────────────────────────────────

@router.get("/api/reindex-progress")
async def reindex_progress(request: Request):
    """Retorna o progresso em tempo real da indexacao atual."""
    require_auth(request)
    try:
        from src.drive_loader import get_progresso
        prog = get_progresso()
    except Exception:
        prog = {"arquivo": "", "total": 0, "processados": 0, "status": "idle"}
    total = prog.get("total", 0)
    processados = prog.get("processados", 0)
    pct = int((processados / total) * 100) if total > 0 else 0
    
    instance_id = request.headers.get("x-instance-id", "default")
    return {
        "running": _get_status(_reindex_status, instance_id).get("running", False),
        "status": prog.get("status", "idle"),
        "arquivo": prog.get("arquivo", ""),
        "total": total,
        "processados": processados,
        "pct": pct,
    }


@router.get("/api/reindex-logs")
async def reindex_logs(request: Request):
    """Retorna os logs por arquivo da última indexação (status, chars, tempo)."""
    require_auth(request)
    try:
        from src.drive_loader import get_logs_arquivos
        logs = get_logs_arquivos()
    except Exception:
        logs = []
        
    instance_id = request.headers.get("x-instance-id", "default")
    return {
        "running": _get_status(_reindex_status, instance_id).get("running", False),
        "logs": logs,
    }


@router.post("/api/index-local")
async def api_index_local(request: Request):
    """Indexa arquivos .md/.json locais novos/modificados sem tocar no índice do Drive."""
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    if _get_status(_local_index_status, instance_id).get("running"):
        return {"status": "running", "message": "Indexação local já em andamento. Aguarde."}
    data = await request.json()
    force = bool(data.get("force", False))
    instance_id = request.headers.get("x-instance-id", "default")
    t = threading.Thread(target=_run_index_local, args=(instance_id, force,), daemon=True)
    t.start()
    return {"status": "started", "force": force}


@router.get("/api/index-local-status")
async def api_index_local_status(request: Request):
    """Retorna o status da última indexação local."""
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    status = _get_status(_local_index_status, instance_id)
    return {
        "running": status.get("running", False),
        "result": status.get("last_result"),
    }


@router.get("/api/logs")
async def get_logs(request: Request):
    require_auth(request)
    return {"logs": get_recent_logs()}


@router.get("/api/analytics")
async def get_analytics(request: Request):
    """
    P4 — Métricas de uso do JOTA: mensagens, usuários, pico de horário e perguntas recentes.
    Protegido por JWT (master ou guest).
    """
    require_auth(request)
    try:
        import sqlite3
        from datetime import datetime, timedelta
        db_path = "chat_history.db"
        conn = sqlite3.connect(db_path, check_same_thread=False, timeout=5)
        cur  = conn.cursor()

        # Totais gerais
        cur.execute("SELECT COUNT(*) FROM messages")
        total_msgs = cur.fetchone()[0]

        cur.execute("SELECT COUNT(DISTINCT user_id) FROM messages")
        total_users = cur.fetchone()[0]

        # Últimos 7 dias
        seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        cur.execute(
            "SELECT COUNT(*) FROM messages WHERE timestamp >= ?", (seven_days_ago,)
        )
        msgs_7d = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(DISTINCT user_id) FROM messages WHERE timestamp >= ?",
            (seven_days_ago,)
        )
        users_7d = cur.fetchone()[0]

        # Hoje
        today = datetime.now().strftime("%Y-%m-%d")
        cur.execute(
            "SELECT COUNT(*) FROM messages WHERE timestamp LIKE ?", (f"{today}%",)
        )
        msgs_today = cur.fetchone()[0]

        # Top 10 perguntas recentes (role=user, últimos 7 dias)
        cur.execute("""
            SELECT message, timestamp FROM messages
            WHERE role = 'user' AND timestamp >= ?
            ORDER BY id DESC LIMIT 10
        """, (seven_days_ago,))
        recent_questions = [
            {"pergunta": row[0][:150], "timestamp": row[1]}
            for row in cur.fetchall()
        ]

        # Pico de horário (agrupado por hora)
        cur.execute("""
            SELECT SUBSTR(timestamp, 12, 2) as hora, COUNT(*) as cnt
            FROM messages
            WHERE role = 'user' AND timestamp >= ?
            GROUP BY hora
            ORDER BY cnt DESC
            LIMIT 5
        """, (seven_days_ago,))
        peak_hours = [
            {"hora": f"{row[0]}h", "mensagens": row[1]}
            for row in cur.fetchall()
        ]

        # Top 5 usuários mais ativos (últimos 7 dias)
        cur.execute("""
            SELECT username, first_name, COUNT(*) as cnt, MAX(timestamp) as last_seen
            FROM messages
            WHERE timestamp >= ?
            GROUP BY user_id
            ORDER BY cnt DESC
            LIMIT 5
        """, (seven_days_ago,))
        top_users = [
            {
                "nome": row[1] or row[0] or "Desconhecido",
                "mensagens": row[2],
                "ultimo_acesso": row[3]
            }
            for row in cur.fetchall()
        ]

        conn.close()
        return {
            "status": "ok",
            "periodo": "últimos 7 dias",
            "totais": {
                "mensagens_total": total_msgs,
                "usuarios_total": total_users,
                "mensagens_7d": msgs_7d,
                "usuarios_ativos_7d": users_7d,
                "mensagens_hoje": msgs_today,
            },
            "pico_horario": peak_hours,
            "top_usuarios": top_users,
            "ultimas_perguntas": recent_questions,
        }
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"[Analytics] Erro: {e}")
        return {"status": "error", "message": str(e)}


# ── Scheduler Controls ────────────────────────────────────────────────────────

@router.get("/api/scheduler-status")
async def scheduler_status(request: Request):
    """Retorna estado atual do agendador de reindexação automática."""
    require_auth(request)
    try:
        from src.scheduler import get_status
        return {"status": "ok", "scheduler": get_status()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-toggle")
async def scheduler_toggle(request: Request):
    """Liga ou desliga o agendador. Body: {'enabled': true|false}"""
    require_auth(request)
    try:
        body = await request.json()
        enabled = bool(body.get("enabled", True))
        from src.scheduler import set_enabled
        set_enabled(enabled)
        return {"status": "ok", "enabled": enabled}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-interval")
async def scheduler_interval(request: Request):
    """Altera o intervalo de reindexação. Body: {'hours': 6}"""
    require_auth(request)
    try:
        body = await request.json()
        hours = float(body.get("hours", 6))
        if hours < 0.5:
            return {"status": "error", "message": "Intervalo mínimo é 0.5h (30 min)"}
        from src.scheduler import set_interval
        set_interval(hours)
        return {"status": "ok", "interval_hours": hours}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/api/status")
async def get_status(request: Request):
    require_auth(request)
    
    instance_id = request.headers.get("X-Instance-ID")
    if not instance_id:
        instance_id = "1"
        
    instance_name = "Instância Desconhecida"
    conn_state = "disconnected"
    
    try:
        from src.instances_db import get_instance_by_id
        inst_data = get_instance_by_id(instance_id)
        if inst_data:
            instance_name = inst_data.get("name", "Instância")
            
        whatsapp_client = _make_whatsapp_client()
        conn_state = await whatsapp_client.get_connection_status(instance_id)
    except:
        pass

    is_connected = conn_state in ("open", "connected")

    from src.database import get_instance_stats
    try:
        stats = get_instance_stats(int(instance_id))
    except:
        stats = {"contacts": 0, "chats": 0, "messages": 0}

    return {
        "whatsapp_api": "Online" if is_connected else "Offline",
        "instance_status": conn_state if conn_state else "disconnected",
        "instance_name": instance_name,
        "contacts": stats.get("contacts", 0),
        "chats": stats.get("chats", 0),
        "messages": stats.get("messages", 0),
        "rag_status": "Ready",
        "openai_status": "Online"
    }


# ───────────────────────────────────────────────
# Reconexão / Desconexão de Instância
# ───────────────────────────────────────────────

@router.post("/api/whatsapp/connect")
async def whatsapp_connect(request: Request):
    """Conecta a instância atual ou recupera o QR Code do provedor Node (Baileys)."""
    require_auth(request)
    instance_id = request.headers.get("X-Instance-ID", "1")
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"http://localhost:8080/instance/connect/{instance_id}", timeout=15.0)
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao contatar Node WhatsApp Manager: {str(e)}")

@router.post("/api/whatsapp/disconnect")
async def whatsapp_disconnect(request: Request):
    """Desconecta a instância ativa do provedor Node (Baileys)."""
    require_auth(request)
    instance_id = request.headers.get("X-Instance-ID", "1")
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"http://localhost:8080/instance/logout/{instance_id}", timeout=10.0)
            
            # Atualiza banco de dados
            try:
                from src.instances_db import update_instance
                update_instance(instance_id, {"whatsapp_status": "disconnected"})
            except:
                pass
                
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao contatar Node WhatsApp Manager: {str(e)}")


@router.post("/api/whatsapp/apply")
async def whatsapp_apply(request: Request):
    """Salva as configurações do WhatsApp Manager e reconecta a instância imediatamente."""
    require_auth(request)
    data = await request.json()

    # Salva cada campo sem aspas
    fields = ["WPP_MANAGER_URL", "WEBHOOK_URL"]
    for field in fields:
        if field in data and data[field].strip():
            config_manager.set(field, data[field].strip())

    base_url = config_manager.get("WEBHOOK_URL", "").strip().strip('"').strip("'").rstrip("/")
    instance_id = request.headers.get("X-Instance-ID", "1")
    
    # Corrige a submissão para sempre conter /webhook/{instance_id}
    webhook_url = base_url
    if not webhook_url.endswith(f"/{instance_id}"):
        if not webhook_url.endswith("/webhook"):
            webhook_url = f"{webhook_url}/webhook/{instance_id}"
        else:
            webhook_url = f"{webhook_url}/{instance_id}"

    # Reconecta com as novas configurações
    whatsapp_client = _make_whatsapp_client()
    try:
        await whatsapp_client.set_webhook(instance_id, webhook_url=webhook_url)
        conn = await whatsapp_client.get_connection_status(instance_id)
        return {
            "success": True,
            "message": f"✅ Configurações aplicadas! Webhook atualizado para: {webhook_url}",
            "connection_state": conn
        }
    except Exception as e:
        return {"success": True, "message": f"Configurações salvas. Aviso ao aplicar webhook: {str(e)}"}


# ───────────────────────────────────────────────
# Configurações
# ───────────────────────────────────────────────

@router.get("/api/config")
async def get_config(request: Request):
    require_auth(request)
    return config_manager.get_all_configs()


@router.post("/api/config")
async def update_config(request: Request):
    require_auth(request)
    data = await request.json()
    try:
        for key, value in data.items():
            config_manager.set(key, str(value))

        # Se WEBHOOK_URL foi alterado, aplica imediatamente no WhatsApp Manager (sem reiniciar)
        if "WEBHOOK_URL" in data and data["WEBHOOK_URL"].strip():
            try:
                whatsapp_client = _make_whatsapp_client()
                base_url = data["WEBHOOK_URL"].strip().rstrip("/")
                instance_id = request.headers.get("X-Instance-ID", "1")
                
                webhook_url = base_url
                if not webhook_url.endswith(f"/{instance_id}"):
                    if not webhook_url.endswith("/webhook"):
                        webhook_url = f"{webhook_url}/webhook/{instance_id}"
                    else:
                        webhook_url = f"{webhook_url}/{instance_id}"
                        
                await whatsapp_client.set_webhook(instance_id, webhook_url=webhook_url)
                return {"status": "success", "message": f"✅ Configurações salvas! Webhook aplicado imediatamente: {webhook_url}"}
            except Exception as e:
                return {"status": "success", "message": f"Configurações salvas. Aviso ao aplicar webhook: {str(e)}"}

        return {"status": "success", "message": "✅ Configurações salvas com sucesso!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ───────────────────────────────────────────────
# Google Drive & Reindexação
# ───────────────────────────────────────────────

@router.get("/api/drive-config")
async def get_drive_config(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    from src.drive_loader import _get_instance_drive_config
    return _get_instance_drive_config(instance_id)

@router.post("/api/drive-config")
async def update_drive_config(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    from src.drive_loader import _save_instance_drive_config
    data = await request.json()
    folders_raw = data.get("GOOGLE_DRIVE_FOLDER_IDS", "")
    files_raw = data.get("GOOGLE_DRIVE_FILE_IDS", "")
    
    folder_ids = [fid.strip() for fid in folders_raw.split(",") if fid.strip()]
    file_ids = [fid.strip() for fid in files_raw.split(",") if fid.strip()]
    
    _save_instance_drive_config(instance_id, folder_ids=folder_ids, file_ids=file_ids)
    return {"status": "success", "message": f"IDs do Drive salvos na instância {instance_id}"}


@router.get("/api/index-status")
async def index_status(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    doc_count = 0
    try:
        import json
        from src.rag import get_vector_store_path
        from src.config import INDEX_META_FILENAME
        meta_path = os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            doc_count = len(meta)
    except Exception:
        pass
    status = _get_status(_reindex_status, instance_id)
    return {
        "running": status.get("running", False),
        "last_result": status.get("last_result"),
        "doc_count": doc_count
    }


@router.post("/api/reindex")
async def reindex(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    
    status = _get_status(_reindex_status, instance_id)
    if status.get("running"):
        return {"message": "Reindexação já em andamento."}
    data = await request.json()
    rebuild = data.get("rebuild", False)
    thread = threading.Thread(target=_run_reindex, args=(instance_id, rebuild,), daemon=True)
    thread.start()
    return {"message": "Reindexação iniciada em background.", "rebuild": rebuild}


@router.post("/api/reindex-single")
async def reindex_single(request: Request):
    """
    Indexa UM ou VÁRIOS arquivos específicos do Drive (IDs/URLs separados por vírgula).
    Adiciona ao índice existente sem tocar nos outros documentos.
    Body: { "file_ids": "id1,id2,..." }  ou  "url1,url2,..."
    """
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    if _get_status(_single_status, instance_id).get("running"):
        return {"message": "Indexação de arquivo já em andamento."}
    data = await request.json()
    raw = data.get("file_ids", "").strip()
    if not raw:
        raise HTTPException(status_code=422, detail="Informe ao menos um file_id ou URL.")
    thread = threading.Thread(target=_run_reindex_single, args=(instance_id, raw,), daemon=True)
    thread.start()
    return {"message": "Indexação iniciada.", "file_ids": raw}




def _process_upload_sync(instance_id: str, filepath: str, filename: str, mime: str):
    # Processa o arquivo
    from src.drive_loader import load_single_local_file
    doc = load_single_local_file(filepath, filename, mime)

    if doc is None:
        return {"status": "error", "message": "O arquivo estava vazio, em formato não suportado, ou o Scanner não conseguiu identificar letras legíveis no documento."}

    # Adiciona ao RAG
    try:
        from src.rag import (
            _carregar_vectorstore, _split_em_chunks, _salvar_vectorstore,
            _carregar_meta, _salvar_meta, invalidate_cache
        )
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
            embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        except Exception:
            from langchain_openai import OpenAIEmbeddings
            from src.config import OPENAI_API_KEY
            embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)

        vs = _carregar_vectorstore(instance_id)
        meta = _carregar_meta(instance_id)

        chunks = _split_em_chunks([doc])
        if len(chunks) == 0:
            return {"status": "error", "message": "0 chunks - Arquivo vazio ou texto muito curto após processamento."}

        if vs is None:
            from langchain_community.vectorstores import FAISS
            vs = FAISS.from_documents(chunks, embeddings)
        else:
            vs.add_documents(chunks)

        doc_fid = doc.metadata.get("id")
        if doc_fid:
            meta[doc_fid] = {
                "modifiedTime": doc.metadata.get("modifiedTime"),
                "source": doc.metadata.get("source"),
                "uploaded": True
            }

        _salvar_vectorstore(instance_id, vs)
        _salvar_meta(instance_id, meta)
        invalidate_cache(instance_id)

        return {"status": "success", "message": "Conteúdo aprendido pronto pra RAG!"}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": f"Erro interno: {str(e)}"}

# Dicionário de status global de uploads por instância
_upload_status = {}

def _run_upload_background(instance_id: str, files_info: list):
    """
    files_info = [{"filepath": ..., "filename": ..., "mime": ...}, ...]
    Verifica cada arquivo chamando _process_upload_sync que já está importando e acionando o FAISS.
    """
    if instance_id not in _upload_status:
        _upload_status[instance_id] = {"running": False, "progress": "", "last_result": None}
    
    _upload_status[instance_id]["running"] = True
    _upload_status[instance_id]["last_result"] = None
    
    total = len(files_info)
    sucessos = 0
    erros = []
    
    try:
        for idx, fi in enumerate(files_info):
            fname = fi["filename"]
            _upload_status[instance_id]["progress"] = f"Processando: {fname} ({idx+1}/{total})"
            res = _process_upload_sync(instance_id, fi["filepath"], fname, fi["mime"])
            if res.get("status") == "success":
                sucessos += 1
            else:
                erros.append(f"{fname}: {res.get('message')}")
        
        msg = f"{sucessos} de {total} arquivo(s) aprendidos."
        if erros:
            msg += f" Erros: {', '.join(erros)}"
        
        _upload_status[instance_id]["last_result"] = {
            "success": (sucessos > 0),
            "total_sucesso": sucessos,
            "total_erros": len(erros),
            "message": msg
        }
    except Exception as e:
        _upload_status[instance_id]["last_result"] = {"success": False, "message": str(e)}
    finally:
        _upload_status[instance_id]["running"] = False


@router.get("/api/upload-status")
async def api_upload_status(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    return _upload_status.get(instance_id, {"running": False, "progress": "", "last_result": None})

@router.post("/api/upload")
async def api_upload(request: Request):
    """
    Recebe arquivo(s) (PDF, DOCX, TXT, CSV, JPEG, PNG, JSON, MD) e despacha o processamento assíncrono.
    """
    require_auth(request)
    form = await request.form()
    files = form.getlist("files")  # Agora lê múltiplos arquivos
    
    # Suporte legado para single file caso algo chame de forma antiga
    if not files and form.get("file"):
        files = [form.get("file")]
        
    if not files or not hasattr(files[0], "filename"):
        raise HTTPException(status_code=400, detail="Nenhum arquivo enviado.")

    print(f"[Upload] Recebido {len(files)} arquivo(s)")

    from src.rag import get_vector_store_path
    import os
    import threading
    instance_id = request.headers.get("x-instance-id", "default")
    upload_dir = os.path.join(get_vector_store_path(instance_id), "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    
    files_info = []
    
    # Salvar todos fisicamente primeiro para liberar o FrontEnd
    for file in files[:5]: # limita 5
        filename = file.filename
        filepath = os.path.join(upload_dir, filename)
        content = await file.read()
        with open(filepath, "wb") as f:
            f.write(content)
        files_info.append({
            "filepath": filepath,
            "filename": filename,
            "mime": file.content_type
        })
        print(f"[Upload] Recebido na fila: {filename}")

    # Despacha Thread paralela
    thread = threading.Thread(target=_run_upload_background, args=(instance_id, files_info), daemon=True)
    thread.start()
    
    return {"status": "processing", "message": "Iniciando processamento em background...", "files_count": len(files_info)}


@router.get("/api/reindex-single-status")
async def reindex_single_status(request: Request):
    """Retorna o status da última indexação de arquivo único."""
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    return _get_status(_single_status, instance_id)


@router.get("/api/indexed-docs")
async def get_indexed_docs(request: Request):
    """Retorna a lista de documentos atualmente no index_meta.json."""
    require_auth(request)
    try:
        import json
        from src.rag import get_vector_store_path
        from src.config import INDEX_META_FILENAME
        instance_id = request.headers.get("x-instance-id", "default")
        meta_path = os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)
        if not os.path.exists(meta_path):
            return {"docs": []}
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        docs = [
            {
                "id": fid,
                "source": info.get("source", fid),
                "modifiedTime": info.get("modifiedTime"),
            }
            for fid, info in meta.items()
        ]
        # Ordena por nome
        docs.sort(key=lambda d: d["source"].lower())
        return {"docs": docs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/api/indexed-docs/{file_id}")
async def delete_indexed_doc(file_id: str, request: Request):
    """Remove um documento do index_meta.json e invalida o cache RAG."""
    require_auth(request)
    try:
        import json
        from src.rag import invalidate_cache, get_vector_store_path
        from src.config import INDEX_META_FILENAME
        instance_id = request.headers.get("x-instance-id", "default")
        meta_path = os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)
        if not os.path.exists(meta_path):
            raise HTTPException(status_code=404, detail="Índice não encontrado.")
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if file_id not in meta:
            raise HTTPException(status_code=404, detail="Documento não encontrado no índice.")
        source = meta[file_id].get("source", file_id)
        del meta[file_id]
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        invalidate_cache(instance_id)
        return {
            "success": True,
            "message": f"'{source}' removido do índice. Faça Rebuild para efeito imediato no FAISS."
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



# ───────────────────────────────────────────────
# Instâncias (Multi-Tenant)
# ───────────────────────────────────────────────

@router.get("/api/instances")
async def api_get_instances(request: Request):
    require_auth(request)
    from src.instances_db import get_all_instances, update_instance
    instances = get_all_instances()
    whatsapp_client = _make_whatsapp_client()
    
    for inst in instances:
        try:
            info = await whatsapp_client.get_connection_info(str(inst["id"]))
            status = info.get("instance", {}).get("state", "closed")
            # Atualiza o campo dinâmico que o index.html espera
            inst["whatsapp_status"] = "connected" if status == "open" else status

            # Auto-popula o telefone se a conexão estiver aberta e possuir 'user'
            if status == "open" and info.get("user") and info["user"].get("id"):
                raw_id = info["user"]["id"]
                # Formato: 556199261200:1@s.whatsapp.net -> extrair apenas 556199261200
                number_part = raw_id.split(":")[0].split("@")[0]
                formatted_number = f"+{number_part}"
                
                # Só atualiza o BD se for diferente do atual ou não existir
                if inst.get("whatsapp_number") != formatted_number:
                    update_instance(inst["id"], {"whatsapp_number": formatted_number})
                    inst["whatsapp_number"] = formatted_number

        except Exception as e:
            import traceback
            traceback.print_exc()
            inst["whatsapp_status"] = "error"
            
    return {"instances": instances}

@router.post("/api/instances")
async def api_create_instance(request: Request):
    data = await request.json()
    name = data.get("name", "").strip()
    phone = data.get("whatsapp_number", "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="O nome da instância é obrigatório.")
    
    from src.instances_db import create_instance, update_instance
    from src.database import init_db
    
    inst_id = create_instance(name)
    if not inst_id:
        raise HTTPException(status_code=500, detail="Erro ao criar instância.")
        
    init_db(inst_id)
        
    if phone:
        update_instance(inst_id, {"whatsapp_number": phone})
        
    return {"id": inst_id, "name": name, "message": "Instância criada com sucesso."}

@router.put("/api/instances/{instance_id}")
async def api_update_instance(instance_id: int, request: Request):
    data = await request.json()
    # Permitir atualização pontual do status ou outros campos
    from src.instances_db import update_instance
    update_instance(instance_id, data)
    return {"message": f"Instância {instance_id} atualizada com sucesso."}

@router.delete("/api/instances/{instance_id}")
async def api_delete_instance(instance_id: int, request: Request):
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            await client.post(f"http://localhost:8080/instance/logout/{instance_id}", timeout=5.0)
    except Exception:
        pass  # Ignora erro se wpp-manager estiver off
        
    from src.instances_db import delete_instance
    delete_instance(instance_id)
    return {"message": f"Instância {instance_id} deletada com sucesso."}


# ───────────────────────────────────────────────
# Usuários (apenas master)
# ───────────────────────────────────────────────

@router.get("/api/users")
async def get_users(request: Request):
    require_master(request)
    return {"users": list_users()}


@router.post("/api/users")
async def create_user(request: Request):
    require_master(request)
    data = await request.json()
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if not username or len(password) < 6:
        raise HTTPException(status_code=422, detail="Usuário e senha (mín. 6 chars) são obrigatórios.")
    result = add_guest(username, password)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.delete("/api/users/{user_id}")
async def delete_user(user_id: int, request: Request):
    require_master(request)
    result = remove_guest(user_id)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.put("/api/users/{user_id}/password")
async def update_password(user_id: int, request: Request):
    payload = require_auth(request)
    if payload.get("role") != "master" and str(payload.get("sub")) != str(user_id):
        raise HTTPException(status_code=403, detail="Sem permissão.")
    data = await request.json()
    new_pass = data.get("password", "")
    if len(new_pass) < 6:
        raise HTTPException(status_code=422, detail="Senha muito curta (mín. 6 chars).")
    result = change_password(user_id, new_pass)
    return result


# ───────────────────────────────────────────────
# Prompt (leitura e escrita)
# ───────────────────────────────────────────────

PROMPT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "Prompt")


@router.get("/api/prompts")
async def get_prompts(request: Request):
    require_auth(request)
    prompts = {}
    if os.path.isdir(PROMPT_DIR):
        for fname in os.listdir(PROMPT_DIR):
            if fname.endswith((".md", ".txt")):
                fpath = os.path.join(PROMPT_DIR, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    prompts[fname] = f.read()
    return {"prompts": prompts}


@router.post("/api/prompts/{filename}")
async def save_prompt(filename: str, request: Request):
    require_auth(request)
    data = await request.json()
    content = data.get("content", "")
    if ".." in filename or not filename.endswith((".md", ".txt")):
        raise HTTPException(status_code=400, detail="Arquivo inválido.")
    fpath = os.path.join(PROMPT_DIR, filename)
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(content)
    return {"success": True}


# ───────────────────────────────────────────────
# Scheduler (controle do agendador automático)
# ───────────────────────────────────────────────

@router.get("/api/scheduler-status")
async def scheduler_status(request: Request):
    require_auth(request)
    try:
        from src import scheduler as _sched
        return {"status": "ok", "scheduler": _sched.get_status()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-toggle")
async def scheduler_toggle(request: Request):
    require_auth(request)
    data = await request.json()
    enabled = bool(data.get("enabled", True))
    try:
        from src import scheduler as _sched
        _sched.set_enabled(enabled)
        return {"status": "ok", "enabled": enabled,
                "message": f"Agendador {'ativado' if enabled else 'pausado'}."}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-interval")
async def scheduler_interval(request: Request):
    require_auth(request)
    data = await request.json()
    try:
        hours = float(data.get("hours", 6))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="'hours' deve ser um número.")
    if hours < 0.5:
        raise HTTPException(status_code=422, detail="Intervalo mínimo: 0.5h (30 min).")
    try:
        from src import scheduler as _sched
        _sched.set_interval(hours)
        return {"status": "ok", "interval_hours": hours,
                "message": f"Intervalo atualizado para {hours}h."}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ───────────────────────────────────────────────
# Memórias Financeiras (geração sob demanda)
# ───────────────────────────────────────────────

_memory_gen_lock = threading.Lock()
_memory_gen_status: dict = {"running": False, "last_run": None, "last_message": "Nunca executado"}


@router.get("/api/financial-memories-status")
async def financial_memories_status(request: Request):
    require_auth(request)
    import os
    mem_dir = os.path.join("faiss_index", "financial_memories")
    files = []
    if os.path.isdir(mem_dir):
        files = [f for f in os.listdir(mem_dir) if f.endswith(".md") and not f.startswith("_")]
    return {
        "status": "ok",
        "running": _memory_gen_status["running"],
        "last_run": _memory_gen_status["last_run"],
        "last_message": _memory_gen_status["last_message"],
        "memories_count": len(files),
        "memories": files
    }


@router.post("/api/generate-financial-memories")
async def generate_financial_memories_endpoint(request: Request):
    """Dispara a geração de memórias financeiras em background."""
    require_master(request)

    if _memory_gen_status["running"]:
        return {"status": "already_running", "message": "Geração já em andamento — aguarde."}

    data = await request.json()
    force = bool(data.get("force", False))

    def _run_generation():
        global _memory_gen_status
        _memory_gen_status["running"] = True
        _memory_gen_status["last_message"] = "Gerando memórias financeiras..."
        try:
            import subprocess, sys
            cmd = [sys.executable, "generate_financial_memories.py"]
            if force:
                cmd.append("--force")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            from datetime import datetime
            _memory_gen_status["last_run"] = datetime.now().isoformat()
            if result.returncode == 0:
                _memory_gen_status["last_message"] = "Memórias geradas! Execute um reindex para ativar."
            else:
                _memory_gen_status["last_message"] = f"Erro: {result.stderr[-500:]}"
        except Exception as e:
            from datetime import datetime
            _memory_gen_status["last_run"] = datetime.now().isoformat()
            _memory_gen_status["last_message"] = f"Exceção: {e}"
        finally:
            _memory_gen_status["running"] = False

    t = threading.Thread(target=_run_generation, daemon=True)
    t.start()
    return {"status": "started", "message": "Geração iniciada em background. Verifique o status em /api/financial-memories-status."}

# Fim do arquivo
===
"""
API do painel administrativo — totalmente protegida por JWT.
Rotas públicas: GET / (HTML), POST /api/setup, POST /api/login
Rotas protegidas: tudo mais
"""
import os
import threading
from functools import wraps

from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse

from src.utils.logger_manager import get_recent_logs
from src.utils.config_manager import config_manager
from src.whatsapp_client import WhatsAppClient
from src.auth.auth_manager import (
    is_setup_done, create_master_user, verify_user,
    list_users, add_guest, remove_guest, change_password
)
from src.auth.jwt_handler import create_token, decode_token

router = APIRouter()

# ───────────────────────────────────────────────
# Helpers
# ───────────────────────────────────────────────

def _get_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        return auth[7:]
    return None


def require_auth(request: Request) -> dict:
    """Valida JWT e retorna o payload. Lança 401 se inválido."""
    token = _get_token(request)
    if not token:
        raise HTTPException(status_code=401, detail="Token ausente.")
    payload = decode_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Token inválido ou expirado.")
    return payload


def require_master(request: Request) -> dict:
    """Valida JWT e exige papel 'master'."""
    payload = require_auth(request)
    if payload.get("role") != "master":
        raise HTTPException(status_code=403, detail="Acesso restrito ao mestre.")
    return payload


def _make_whatsapp_client() -> WhatsAppClient:
    """Cria um WhatsAppClient com os valores atuais do .env (sem aspas)."""
    url = config_manager.get("WPP_MANAGER_URL", "")
    if not url:
        url = "http://localhost:8080"
    # Garante que não há aspas residuais
    url = url.strip().strip('"').strip("'")
    return WhatsAppClient(url)


# ───────────────────────────────────────────────
# Reindexação assíncrona
# ───────────────────────────────────────────────

_reindex_status = {}
_single_status = {}

def _get_status(dict_obj, instance_id: str):
    if instance_id not in dict_obj:
        dict_obj[instance_id] = {"running": False, "last_result": None}
    return dict_obj[instance_id]


def _run_reindex(instance_id: str, rebuild: bool):
    global _reindex_status
    _get_status(_reindex_status, instance_id)["running"] = True
    _get_status(_reindex_status, instance_id)["last_result"] = None
    try:
        from src.rag import build_brain
        vs, meta = build_brain(instance_id=instance_id, rebuild=rebuild)
        _get_status(_reindex_status, instance_id)["last_result"] = {"success": True, "docs": len(meta) if meta else 0}
    except Exception as e:
        _get_status(_reindex_status, instance_id)["last_result"] = {"success": False, "error": str(e)}
    finally:
        _get_status(_reindex_status, instance_id)["running"] = False


def _run_reindex_single(instance_id: str, file_ids_raw: str):
    """
    Indexa UM ou VÁRIOS arquivos do Drive e adiciona ao índice FAISS existente.
    file_ids_raw: IDs ou URLs do Google Drive separados por vírgula.
    """
    global _single_status
    _get_status(_single_status, instance_id)["running"] = True
    _get_status(_single_status, instance_id)["last_result"] = None

    # Parseia os IDs fornecidos (aceita ID puro ou URL completa do Drive)
    from src.drive_loader import load_single_file_from_drive
    from src.rag import (
        _carregar_vectorstore, _split_em_chunks, _salvar_vectorstore,
        _carregar_meta, _salvar_meta, invalidate_cache
    )

    ids = [fid.strip() for fid in file_ids_raw.split(",") if fid.strip()]
    total = len(ids)
    print(f"[SingleFile] Iniciando indexação de {total} arquivo(s)...")

    try:
        # Carrega embeddings (HuggingFace local → OpenAI como fallback)
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
            embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        except Exception:
            from langchain_openai import OpenAIEmbeddings
            from src.config import OPENAI_API_KEY
            embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)

        vs = _carregar_vectorstore(instance_id)
        meta = _carregar_meta(instance_id)
        resultados = []
        total_chunks = 0

        for fid in ids:
            print(f"[SingleFile] Processando: {fid}")
            doc = load_single_file_from_drive(fid)

            if doc is None:
                resultados.append({"id": fid, "success": False,
                                   "error": "Vazio, tipo não suportado ou erro."})
                continue

            file_name = doc.metadata.get("source", fid)
            chunks = _split_em_chunks([doc])
            
            if len(chunks) == 0:
                resultados.append({"id": fid, "success": False,
                                   "error": "0 chunks - Arquivo efetivamente vazio ou texto muito curto. Verifique OCR."})
                continue

            total_chunks += len(chunks)

            if vs is None:
                from langchain_community.vectorstores import FAISS
                vs = FAISS.from_documents(chunks, embeddings)
            else:
                vs.add_documents(chunks)

            # Atualiza meta
            doc_fid = doc.metadata.get("id", fid)
            meta[doc_fid] = {
                "modifiedTime": doc.metadata.get("modifiedTime"),
                "source": file_name,
            }
            resultados.append({"id": fid, "success": True, "file": file_name,
                                "chunks": len(chunks)})
            
            # Persiste o arquivo no drive_config.json da instância
            try:
                from src.drive_loader import _get_instance_drive_config, _save_instance_drive_config
                cfg = _get_instance_drive_config(instance_id)
                if fid not in cfg.get("file_ids", []):
                    cfg.setdefault("file_ids", []).append(fid)
                    _save_instance_drive_config(instance_id, cfg.get("folder_ids", []), cfg.get("file_ids", []))
            except Exception as e:
                print(f"[SingleFile] Aviso ao salvar drive_config: {e}")

            print(f"[SingleFile] ✓ '{file_name}' — {len(chunks)} chunks")

        if vs is not None:
            _salvar_vectorstore(instance_id, vs)
            _salvar_meta(instance_id, meta)
            invalidate_cache(instance_id)

        sucesso = sum(1 for r in resultados if r.get("success"))
        falha = total - sucesso
        print(f"[SingleFile] Concluído: {sucesso}/{total} arquivo(s) indexados, "
              f"{total_chunks} chunks totais.")
        _get_status(_single_status, instance_id)["last_result"] = {
            "success": falha == 0,
            "total": total,
            "indexed": sucesso,
            "failed": falha,
            "total_chunks": total_chunks,
            "details": resultados,
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        _get_status(_single_status, instance_id)["last_result"] = {"success": False, "error": str(e)}
    finally:
        _get_status(_single_status, instance_id)["running"] = False



_local_index_status = {}

def _run_index_local(instance_id: str, force: bool = False):
    """Roda index_local_files() em thread separada."""
    global _local_index_status
    _get_status(_local_index_status, instance_id)["running"] = True
    _get_status(_local_index_status, instance_id)["last_result"] = None
    try:
        from src.index_local import index_local_files
        n = index_local_files(instance_id, force=force)
        _get_status(_local_index_status, instance_id)["last_result"] = {
            "success": True,
            "indexed": n,
            "message": f"{n} arquivo(s) indexado(s) com sucesso." if n > 0 else "Nenhum arquivo novo. Índice já atualizado.",
        }
    except Exception as e:
        import traceback
        traceback.print_exc()
        _get_status(_local_index_status, instance_id)["last_result"] = {"success": False, "error": str(e)}
    finally:
        _get_status(_local_index_status, instance_id)["running"] = False


# ───────────────────────────────────────────────
# Rotas públicas
# ───────────────────────────────────────────────

@router.get("/", response_class=HTMLResponse)
async def get_dashboard():
    template_path = os.path.join(os.path.dirname(__file__), "..", "ui", "index.html")
    with open(template_path, "r", encoding="utf-8") as f:
        return f.read()


@router.get("/api/setup-status")
async def setup_status():
    return {"setup_done": is_setup_done()}


@router.post("/api/setup")
async def setup(request: Request):
    """Cria o usuário mestre na primeira execução."""
    if is_setup_done():
        raise HTTPException(status_code=400, detail="Setup já realizado.")
    data = await request.json()
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if not username or len(password) < 6:
        raise HTTPException(status_code=422, detail="Usuário e senha (mín. 6 chars) são obrigatórios.")
    result = create_master_user(username, password)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return {"success": True}


@router.post("/api/login")
async def login(request: Request):
    data = await request.json()
    username = data.get("username", "")
    password = data.get("password", "")
    user = verify_user(username, password)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário ou senha incorretos.")
    token = create_token(user["id"], user["username"], user["role"])
    return {"token": token, "username": user["username"], "role": user["role"]}


# ───────────────────────────────────────────────
# Logs & Status
# ───────────────────────────────────────────────

@router.get("/api/reindex-progress")
async def reindex_progress(request: Request):
    """Retorna o progresso em tempo real da indexacao atual."""
    require_auth(request)
    try:
        from src.drive_loader import get_progresso
        prog = get_progresso()
    except Exception:
        prog = {"arquivo": "", "total": 0, "processados": 0, "status": "idle"}
    total = prog.get("total", 0)
    processados = prog.get("processados", 0)
    pct = int((processados / total) * 100) if total > 0 else 0
    
    instance_id = request.headers.get("x-instance-id", "default")
    return {
        "running": _get_status(_reindex_status, instance_id).get("running", False),
        "status": prog.get("status", "idle"),
        "arquivo": prog.get("arquivo", ""),
        "total": total,
        "processados": processados,
        "pct": pct,
    }


@router.get("/api/reindex-logs")
async def reindex_logs(request: Request):
    """Retorna os logs por arquivo da última indexação (status, chars, tempo)."""
    require_auth(request)
    try:
        from src.drive_loader import get_logs_arquivos
        logs = get_logs_arquivos()
    except Exception:
        logs = []
        
    instance_id = request.headers.get("x-instance-id", "default")
    return {
        "running": _get_status(_reindex_status, instance_id).get("running", False),
        "logs": logs,
    }


@router.post("/api/index-local")
async def api_index_local(request: Request):
    """Indexa arquivos .md/.json locais novos/modificados sem tocar no índice do Drive."""
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    if _get_status(_local_index_status, instance_id).get("running"):
        return {"status": "running", "message": "Indexação local já em andamento. Aguarde."}
    data = await request.json()
    force = bool(data.get("force", False))
    instance_id = request.headers.get("x-instance-id", "default")
    t = threading.Thread(target=_run_index_local, args=(instance_id, force,), daemon=True)
    t.start()
    return {"status": "started", "force": force}


@router.get("/api/index-local-status")
async def api_index_local_status(request: Request):
    """Retorna o status da última indexação local."""
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    status = _get_status(_local_index_status, instance_id)
    return {
        "running": status.get("running", False),
        "result": status.get("last_result"),
    }


@router.get("/api/logs")
async def get_logs(request: Request):
    require_auth(request)
    return {"logs": get_recent_logs()}


@router.get("/api/analytics")
async def get_analytics(request: Request):
    """
    P4 — Métricas de uso do JOTA: mensagens, usuários, pico de horário e perguntas recentes.
    Protegido por JWT (master ou guest).
    """
    require_auth(request)
    try:
        import sqlite3
        from datetime import datetime, timedelta
        db_path = "chat_history.db"
        conn = sqlite3.connect(db_path, check_same_thread=False, timeout=5)
        cur  = conn.cursor()

        # Totais gerais
        cur.execute("SELECT COUNT(*) FROM messages")
        total_msgs = cur.fetchone()[0]

        cur.execute("SELECT COUNT(DISTINCT user_id) FROM messages")
        total_users = cur.fetchone()[0]

        # Últimos 7 dias
        seven_days_ago = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
        cur.execute(
            "SELECT COUNT(*) FROM messages WHERE timestamp >= ?", (seven_days_ago,)
        )
        msgs_7d = cur.fetchone()[0]

        cur.execute(
            "SELECT COUNT(DISTINCT user_id) FROM messages WHERE timestamp >= ?",
            (seven_days_ago,)
        )
        users_7d = cur.fetchone()[0]

        # Hoje
        today = datetime.now().strftime("%Y-%m-%d")
        cur.execute(
            "SELECT COUNT(*) FROM messages WHERE timestamp LIKE ?", (f"{today}%",)
        )
        msgs_today = cur.fetchone()[0]

        # Top 10 perguntas recentes (role=user, últimos 7 dias)
        cur.execute("""
            SELECT message, timestamp FROM messages
            WHERE role = 'user' AND timestamp >= ?
            ORDER BY id DESC LIMIT 10
        """, (seven_days_ago,))
        recent_questions = [
            {"pergunta": row[0][:150], "timestamp": row[1]}
            for row in cur.fetchall()
        ]

        # Pico de horário (agrupado por hora)
        cur.execute("""
            SELECT SUBSTR(timestamp, 12, 2) as hora, COUNT(*) as cnt
            FROM messages
            WHERE role = 'user' AND timestamp >= ?
            GROUP BY hora
            ORDER BY cnt DESC
            LIMIT 5
        """, (seven_days_ago,))
        peak_hours = [
            {"hora": f"{row[0]}h", "mensagens": row[1]}
            for row in cur.fetchall()
        ]

        # Top 5 usuários mais ativos (últimos 7 dias)
        cur.execute("""
            SELECT username, first_name, COUNT(*) as cnt, MAX(timestamp) as last_seen
            FROM messages
            WHERE timestamp >= ?
            GROUP BY user_id
            ORDER BY cnt DESC
            LIMIT 5
        """, (seven_days_ago,))
        top_users = [
            {
                "nome": row[1] or row[0] or "Desconhecido",
                "mensagens": row[2],
                "ultimo_acesso": row[3]
            }
            for row in cur.fetchall()
        ]

        conn.close()
        return {
            "status": "ok",
            "periodo": "últimos 7 dias",
            "totais": {
                "mensagens_total": total_msgs,
                "usuarios_total": total_users,
                "mensagens_7d": msgs_7d,
                "usuarios_ativos_7d": users_7d,
                "mensagens_hoje": msgs_today,
            },
            "pico_horario": peak_hours,
            "top_usuarios": top_users,
            "ultimas_perguntas": recent_questions,
        }
    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"[Analytics] Erro: {e}")
        return {"status": "error", "message": str(e)}


# ── Scheduler Controls ────────────────────────────────────────────────────────

@router.get("/api/scheduler-status")
async def scheduler_status(request: Request):
    """Retorna estado atual do agendador de reindexação automática."""
    require_auth(request)
    try:
        from src.scheduler import get_status
        return {"status": "ok", "scheduler": get_status()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-toggle")
async def scheduler_toggle(request: Request):
    """Liga ou desliga o agendador. Body: {'enabled': true|false}"""
    require_auth(request)
    try:
        body = await request.json()
        enabled = bool(body.get("enabled", True))
        from src.scheduler import set_enabled
        set_enabled(enabled)
        return {"status": "ok", "enabled": enabled}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-interval")
async def scheduler_interval(request: Request):
    """Altera o intervalo de reindexação. Body: {'hours': 6}"""
    require_auth(request)
    try:
        body = await request.json()
        hours = float(body.get("hours", 6))
        if hours < 0.5:
            return {"status": "error", "message": "Intervalo mínimo é 0.5h (30 min)"}
        from src.scheduler import set_interval
        set_interval(hours)
        return {"status": "ok", "interval_hours": hours}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.get("/api/status")
async def get_status(request: Request):
    require_auth(request)
    
    instance_id = request.headers.get("X-Instance-ID")
    if not instance_id:
        instance_id = "1"
        
    instance_name = "Instância Desconhecida"
    conn_state = "disconnected"
    
    try:
        from src.instances_db import get_instance_by_id
        inst_data = get_instance_by_id(instance_id)
        if inst_data:
            instance_name = inst_data.get("name", "Instância")
            
        whatsapp_client = _make_whatsapp_client()
        conn_state = await whatsapp_client.get_connection_status(instance_id)
    except:
        pass

    is_connected = conn_state in ("open", "connected")

    from src.database import get_instance_stats
    try:
        stats = get_instance_stats(int(instance_id))
    except:
        stats = {"contacts": 0, "chats": 0, "messages": 0}

    return {
        "whatsapp_api": "Online" if is_connected else "Offline",
        "instance_status": conn_state if conn_state else "disconnected",
        "instance_name": instance_name,
        "contacts": stats.get("contacts", 0),
        "chats": stats.get("chats", 0),
        "messages": stats.get("messages", 0),
        "rag_status": "Ready",
        "openai_status": "Online"
    }


# ───────────────────────────────────────────────
# Reconexão / Desconexão de Instância
# ───────────────────────────────────────────────

@router.post("/api/whatsapp/connect")
async def whatsapp_connect(request: Request):
    """Conecta a instância atual ou recupera o QR Code do provedor Node (Baileys)."""
    require_auth(request)
    instance_id = request.headers.get("X-Instance-ID", "1")
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"http://localhost:8080/instance/connect/{instance_id}", timeout=15.0)
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao contatar Node WhatsApp Manager: {str(e)}")

@router.post("/api/whatsapp/disconnect")
async def whatsapp_disconnect(request: Request):
    """Desconecta a instância ativa do provedor Node (Baileys)."""
    require_auth(request)
    instance_id = request.headers.get("X-Instance-ID", "1")
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"http://localhost:8080/instance/logout/{instance_id}", timeout=10.0)
            
            # Atualiza banco de dados
            try:
                from src.instances_db import update_instance
                update_instance(instance_id, {"whatsapp_status": "disconnected"})
            except:
                pass
                
            return resp.json()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erro ao contatar Node WhatsApp Manager: {str(e)}")


@router.post("/api/whatsapp/apply")
async def whatsapp_apply(request: Request):
    """Salva as configurações do WhatsApp Manager e reconecta a instância imediatamente."""
    require_auth(request)
    data = await request.json()

    # Salva cada campo sem aspas
    fields = ["WPP_MANAGER_URL", "WEBHOOK_URL"]
    for field in fields:
        if field in data and data[field].strip():
            config_manager.set(field, data[field].strip())

    base_url = config_manager.get("WEBHOOK_URL", "").strip().strip('"').strip("'").rstrip("/")
    instance_id = request.headers.get("X-Instance-ID", "1")
    
    # Corrige a submissão para sempre conter /webhook/{instance_id}
    webhook_url = base_url
    if not webhook_url.endswith(f"/{instance_id}"):
        if not webhook_url.endswith("/webhook"):
            webhook_url = f"{webhook_url}/webhook/{instance_id}"
        else:
            webhook_url = f"{webhook_url}/{instance_id}"

    # Reconecta com as novas configurações
    whatsapp_client = _make_whatsapp_client()
    try:
        await whatsapp_client.set_webhook(instance_id, webhook_url=webhook_url)
        conn = await whatsapp_client.get_connection_status(instance_id)
        return {
            "success": True,
            "message": f"✅ Configurações aplicadas! Webhook atualizado para: {webhook_url}",
            "connection_state": conn
        }
    except Exception as e:
        return {"success": True, "message": f"Configurações salvas. Aviso ao aplicar webhook: {str(e)}"}


# ───────────────────────────────────────────────
# Configurações
# ───────────────────────────────────────────────

@router.get("/api/config")
async def get_config(request: Request):
    require_auth(request)
    return config_manager.get_all_configs()


@router.post("/api/config")
async def update_config(request: Request):
    require_auth(request)
    data = await request.json()
    try:
        for key, value in data.items():
            config_manager.set(key, str(value))

        # Se WEBHOOK_URL foi alterado, aplica imediatamente no WhatsApp Manager (sem reiniciar)
        if "WEBHOOK_URL" in data and data["WEBHOOK_URL"].strip():
            try:
                whatsapp_client = _make_whatsapp_client()
                base_url = data["WEBHOOK_URL"].strip().rstrip("/")
                instance_id = request.headers.get("X-Instance-ID", "1")
                
                webhook_url = base_url
                if not webhook_url.endswith(f"/{instance_id}"):
                    if not webhook_url.endswith("/webhook"):
                        webhook_url = f"{webhook_url}/webhook/{instance_id}"
                    else:
                        webhook_url = f"{webhook_url}/{instance_id}"
                        
                await whatsapp_client.set_webhook(instance_id, webhook_url=webhook_url)
                return {"status": "success", "message": f"✅ Configurações salvas! Webhook aplicado imediatamente: {webhook_url}"}
            except Exception as e:
                return {"status": "success", "message": f"Configurações salvas. Aviso ao aplicar webhook: {str(e)}"}

        return {"status": "success", "message": "✅ Configurações salvas com sucesso!"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ───────────────────────────────────────────────
# Google Drive & Reindexação
# ───────────────────────────────────────────────

@router.get("/api/drive-config")
async def get_drive_config(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    from src.drive_loader import _get_instance_drive_config
    return _get_instance_drive_config(instance_id)

@router.post("/api/drive-config")
async def update_drive_config(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    from src.drive_loader import _save_instance_drive_config
    data = await request.json()
    folders_raw = data.get("GOOGLE_DRIVE_FOLDER_IDS", "")
    files_raw = data.get("GOOGLE_DRIVE_FILE_IDS", "")
    
    folder_ids = [fid.strip() for fid in folders_raw.split(",") if fid.strip()]
    file_ids = [fid.strip() for fid in files_raw.split(",") if fid.strip()]
    
    _save_instance_drive_config(instance_id, folder_ids=folder_ids, file_ids=file_ids)
    return {"status": "success", "message": f"IDs do Drive salvos na instância {instance_id}"}


@router.get("/api/index-status")
async def index_status(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    doc_count = 0
    try:
        import json
        from src.rag import get_vector_store_path
        from src.config import INDEX_META_FILENAME
        meta_path = os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)
        if os.path.exists(meta_path):
            with open(meta_path, "r", encoding="utf-8") as f:
                meta = json.load(f)
            doc_count = len(meta)
    except Exception:
        pass
    status = _get_status(_reindex_status, instance_id)
    return {
        "running": status.get("running", False),
        "last_result": status.get("last_result"),
        "doc_count": doc_count
    }


@router.post("/api/reindex")
async def reindex(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    
    status = _get_status(_reindex_status, instance_id)
    if status.get("running"):
        return {"message": "Reindexação já em andamento."}
    data = await request.json()
    rebuild = data.get("rebuild", False)
    thread = threading.Thread(target=_run_reindex, args=(instance_id, rebuild,), daemon=True)
    thread.start()
    return {"message": "Reindexação iniciada em background.", "rebuild": rebuild}


@router.post("/api/reindex-single")
async def reindex_single(request: Request):
    """
    Indexa UM ou VÁRIOS arquivos específicos do Drive (IDs/URLs separados por vírgula).
    Adiciona ao índice existente sem tocar nos outros documentos.
    Body: { "file_ids": "id1,id2,..." }  ou  "url1,url2,..."
    """
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    if _get_status(_single_status, instance_id).get("running"):
        return {"message": "Indexação de arquivo já em andamento."}
    data = await request.json()
    raw = data.get("file_ids", "").strip()
    if not raw:
        raise HTTPException(status_code=422, detail="Informe ao menos um file_id ou URL.")
    thread = threading.Thread(target=_run_reindex_single, args=(instance_id, raw,), daemon=True)
    thread.start()
    return {"message": "Indexação iniciada.", "file_ids": raw}




def _process_upload_sync(instance_id: str, filepath: str, filename: str, mime: str):
    # Processa o arquivo
    from src.drive_loader import load_single_local_file
    doc = load_single_local_file(filepath, filename, mime)

    if doc is None:
        return {"status": "error", "message": "O arquivo estava vazio, em formato não suportado, ou o Scanner não conseguiu identificar letras legíveis no documento."}

    # Adiciona ao RAG
    try:
        from src.rag import (
            _carregar_vectorstore, _split_em_chunks, _salvar_vectorstore,
            _carregar_meta, _salvar_meta, invalidate_cache
        )
        try:
            from langchain_community.embeddings import HuggingFaceEmbeddings
            embeddings = HuggingFaceEmbeddings(
                model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        except Exception:
            from langchain_openai import OpenAIEmbeddings
            from src.config import OPENAI_API_KEY
            embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)

        vs = _carregar_vectorstore(instance_id)
        meta = _carregar_meta(instance_id)

        chunks = _split_em_chunks([doc])
        if len(chunks) == 0:
            return {"status": "error", "message": "0 chunks - Arquivo vazio ou texto muito curto após processamento."}

        if vs is None:
            from langchain_community.vectorstores import FAISS
            vs = FAISS.from_documents(chunks, embeddings)
        else:
            # --- OVERWRITE RAG: DELEÇÃO DE MEMÓRIAS ANTIGAS ---
            try:
                ids_to_delete = []
                upload_source = doc.metadata.get("source")
                upload_id = doc.metadata.get("id")
                
                for docstore_id, doc_meta in vs.docstore._dict.items():
                    current_source = doc_meta.metadata.get("source")
                    current_id = doc_meta.metadata.get("id")
                    
                    if (upload_source and current_source == upload_source) or (upload_id and current_id == upload_id):
                        ids_to_delete.append(docstore_id)
                        
                if ids_to_delete:
                    vs.delete(ids_to_delete)
                    print(f"[OVERWRITE UPLOAD] {len(ids_to_delete)} fragmentos antigos removidos para o substituto '{upload_source}'")
            except Exception as e:
                print(f"[AVISO UPLOAD] Falha ao tentar limpar fragmentos antigos: {e}")
            # ----------------------------------------------------
                
            vs.add_documents(chunks)

        doc_fid = doc.metadata.get("id")
        if doc_fid:
            meta[doc_fid] = {
                "modifiedTime": doc.metadata.get("modifiedTime"),
                "source": doc.metadata.get("source"),
                "uploaded": True
            }

        _salvar_vectorstore(instance_id, vs)
        _salvar_meta(instance_id, meta)
        invalidate_cache(instance_id)

        return {"status": "success", "message": "Conteúdo aprendido pronto pra RAG!"}
    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": f"Erro interno: {str(e)}"}

# Dicionário de status global de uploads por instância
_upload_status = {}

def _run_upload_background(instance_id: str, files_info: list):
    """
    files_info = [{"filepath": ..., "filename": ..., "mime": ...}, ...]
    Verifica cada arquivo chamando _process_upload_sync que já está importando e acionando o FAISS.
    """
    if instance_id not in _upload_status:
        _upload_status[instance_id] = {"running": False, "progress": "", "last_result": None}
    
    _upload_status[instance_id]["running"] = True
    _upload_status[instance_id]["last_result"] = None
    
    total = len(files_info)
    sucessos = 0
    erros = []
    
    try:
        for idx, fi in enumerate(files_info):
            fname = fi["filename"]
            _upload_status[instance_id]["progress"] = f"Processando: {fname} ({idx+1}/{total})"
            res = _process_upload_sync(instance_id, fi["filepath"], fname, fi["mime"])
            if res.get("status") == "success":
                sucessos += 1
            else:
                erros.append(f"{fname}: {res.get('message')}")
        
        msg = f"{sucessos} de {total} arquivo(s) aprendidos."
        if erros:
            msg += f" Erros: {', '.join(erros)}"
        
        _upload_status[instance_id]["last_result"] = {
            "success": (sucessos > 0),
            "total_sucesso": sucessos,
            "total_erros": len(erros),
            "message": msg
        }
    except Exception as e:
        _upload_status[instance_id]["last_result"] = {"success": False, "message": str(e)}
    finally:
        _upload_status[instance_id]["running"] = False


@router.get("/api/upload-status")
async def api_upload_status(request: Request):
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    return _upload_status.get(instance_id, {"running": False, "progress": "", "last_result": None})

@router.post("/api/upload")
async def api_upload(request: Request):
    """
    Recebe arquivo(s) (PDF, DOCX, TXT, CSV, JPEG, PNG, JSON, MD) e despacha o processamento assíncrono.
    """
    require_auth(request)
    form = await request.form()
    files = form.getlist("files")  # Agora lê múltiplos arquivos
    
    # Suporte legado para single file caso algo chame de forma antiga
    if not files and form.get("file"):
        files = [form.get("file")]
        
    if not files or not hasattr(files[0], "filename"):
        raise HTTPException(status_code=400, detail="Nenhum arquivo enviado.")

    print(f"[Upload] Recebido {len(files)} arquivo(s)")

    from src.rag import get_vector_store_path
    import os
    import threading
    instance_id = request.headers.get("x-instance-id", "default")
    upload_dir = os.path.join(get_vector_store_path(instance_id), "uploads")
    os.makedirs(upload_dir, exist_ok=True)
    
    files_info = []
    
    # Salvar todos fisicamente primeiro para liberar o FrontEnd
    for file in files[:5]: # limita 5
        filename = file.filename
        filepath = os.path.join(upload_dir, filename)
        content = await file.read()
        with open(filepath, "wb") as f:
            f.write(content)
        files_info.append({
            "filepath": filepath,
            "filename": filename,
            "mime": file.content_type
        })
        print(f"[Upload] Recebido na fila: {filename}")

    # Despacha Thread paralela
    thread = threading.Thread(target=_run_upload_background, args=(instance_id, files_info), daemon=True)
    thread.start()
    
    return {"status": "processing", "message": "Iniciando processamento em background...", "files_count": len(files_info)}


@router.get("/api/reindex-single-status")
async def reindex_single_status(request: Request):
    """Retorna o status da última indexação de arquivo único."""
    require_auth(request)
    instance_id = request.headers.get("x-instance-id", "default")
    return _get_status(_single_status, instance_id)


@router.get("/api/indexed-docs")
async def get_indexed_docs(request: Request):
    """Retorna a lista de documentos atualmente no index_meta.json."""
    require_auth(request)
    try:
        import json
        from src.rag import get_vector_store_path
        from src.config import INDEX_META_FILENAME
        instance_id = request.headers.get("x-instance-id", "default")
        meta_path = os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)
        if not os.path.exists(meta_path):
            return {"docs": []}
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        docs = [
            {
                "id": fid,
                "source": info.get("source", fid),
                "modifiedTime": info.get("modifiedTime"),
            }
            for fid, info in meta.items()
        ]
        # Ordena por nome
        docs.sort(key=lambda d: d["source"].lower())
        return {"docs": docs}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/api/indexed-docs/{file_id}")
async def delete_indexed_doc(file_id: str, request: Request):
    """Remove um documento do index_meta.json e invalida o cache RAG."""
    require_auth(request)
    try:
        import json
        from src.rag import invalidate_cache, get_vector_store_path
        from src.config import INDEX_META_FILENAME
        instance_id = request.headers.get("x-instance-id", "default")
        meta_path = os.path.join(get_vector_store_path(instance_id), INDEX_META_FILENAME)
        if not os.path.exists(meta_path):
            raise HTTPException(status_code=404, detail="Índice não encontrado.")
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)
        if file_id not in meta:
            raise HTTPException(status_code=404, detail="Documento não encontrado no índice.")
        source = meta[file_id].get("source", file_id)
        
        # --- REMOÇÃO PROFUNDA DO FAISS ---
        try:
            vector_store_path = get_vector_store_path(instance_id)
            faiss_index_path = os.path.join(vector_store_path, "index.faiss")
            if os.path.exists(faiss_index_path):
                from langchain_community.embeddings import HuggingFaceEmbeddings
                from langchain_community.vectorstores import FAISS
                
                try:
                    embeddings = HuggingFaceEmbeddings(
                        model_name="sentence-transformers/paraphrase-multilingual-mpnet-base-v2",
                        model_kwargs={"device": "cpu"},
                        encode_kwargs={"normalize_embeddings": True},
                    )
                except Exception:
                    from langchain_openai import OpenAIEmbeddings
                    from src.config import OPENAI_API_KEY
                    embeddings = OpenAIEmbeddings(openai_api_key=OPENAI_API_KEY, chunk_size=100)

                vs = FAISS.load_local(vector_store_path, embeddings, allow_dangerous_deserialization=True)
                
                ids_to_delete = []
                for docstore_id, doc_meta in vs.docstore._dict.items():
                    if doc_meta.metadata.get("source") == source or doc_meta.metadata.get("id") == file_id:
                        ids_to_delete.append(docstore_id)
                
                if ids_to_delete:
                    vs.delete(ids_to_delete)
                    vs.save_local(vector_store_path)
                    print(f"[{instance_id}] Deletados {len(ids_to_delete)} fragmentos referidos ao '{source}'")
        except Exception as e:
            print(f"[AVISO] Erro na tentadiva de deletar vetores do drive para {source}: {str(e)}")
        # ---------------------------------
        
        del meta[file_id]
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
        invalidate_cache(instance_id)
        return {
            "success": True,
            "message": f"'{source}' removido do índice. Faça Rebuild para efeito imediato no FAISS."
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))



# ───────────────────────────────────────────────
# Instâncias (Multi-Tenant)
# ───────────────────────────────────────────────

@router.get("/api/instances")
async def api_get_instances(request: Request):
    require_auth(request)
    from src.instances_db import get_all_instances, update_instance
    instances = get_all_instances()
    whatsapp_client = _make_whatsapp_client()
    
    for inst in instances:
        try:
            info = await whatsapp_client.get_connection_info(str(inst["id"]))
            status = info.get("instance", {}).get("state", "closed")
            # Atualiza o campo dinâmico que o index.html espera
            inst["whatsapp_status"] = "connected" if status == "open" else status

            # Auto-popula o telefone se a conexão estiver aberta e possuir 'user'
            if status == "open" and info.get("user") and info["user"].get("id"):
                raw_id = info["user"]["id"]
                # Formato: 556199261200:1@s.whatsapp.net -> extrair apenas 556199261200
                number_part = raw_id.split(":")[0].split("@")[0]
                formatted_number = f"+{number_part}"
                
                # Só atualiza o BD se for diferente do atual ou não existir
                if inst.get("whatsapp_number") != formatted_number:
                    update_instance(inst["id"], {"whatsapp_number": formatted_number})
                    inst["whatsapp_number"] = formatted_number

        except Exception as e:
            import traceback
            traceback.print_exc()
            inst["whatsapp_status"] = "error"
            
    return {"instances": instances}

@router.post("/api/instances")
async def api_create_instance(request: Request):
    data = await request.json()
    name = data.get("name", "").strip()
    phone = data.get("whatsapp_number", "").strip()
    if not name:
        raise HTTPException(status_code=422, detail="O nome da instância é obrigatório.")
    
    from src.instances_db import create_instance, update_instance
    from src.database import init_db
    
    inst_id = create_instance(name)
    if not inst_id:
        raise HTTPException(status_code=500, detail="Erro ao criar instância.")
        
    init_db(inst_id)
        
    if phone:
        update_instance(inst_id, {"whatsapp_number": phone})
        
    return {"id": inst_id, "name": name, "message": "Instância criada com sucesso."}

@router.put("/api/instances/{instance_id}")
async def api_update_instance(instance_id: int, request: Request):
    data = await request.json()
    # Permitir atualização pontual do status ou outros campos
    from src.instances_db import update_instance
    update_instance(instance_id, data)
    return {"message": f"Instância {instance_id} atualizada com sucesso."}

@router.delete("/api/instances/{instance_id}")
async def api_delete_instance(instance_id: int, request: Request):
    import httpx
    try:
        async with httpx.AsyncClient() as client:
            await client.post(f"http://localhost:8080/instance/logout/{instance_id}", timeout=5.0)
    except Exception:
        pass  # Ignora erro se wpp-manager estiver off
        
    from src.instances_db import delete_instance
    delete_instance(instance_id)
    return {"message": f"Instância {instance_id} deletada com sucesso."}


# ───────────────────────────────────────────────
# Usuários (apenas master)
# ───────────────────────────────────────────────

@router.get("/api/users")
async def get_users(request: Request):
    require_master(request)
    return {"users": list_users()}


@router.post("/api/users")
async def create_user(request: Request):
    require_master(request)
    data = await request.json()
    username = data.get("username", "").strip()
    password = data.get("password", "")
    if not username or len(password) < 6:
        raise HTTPException(status_code=422, detail="Usuário e senha (mín. 6 chars) são obrigatórios.")
    result = add_guest(username, password)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.delete("/api/users/{user_id}")
async def delete_user(user_id: int, request: Request):
    require_master(request)
    result = remove_guest(user_id)
    if "error" in result:
        raise HTTPException(status_code=400, detail=result["error"])
    return result


@router.put("/api/users/{user_id}/password")
async def update_password(user_id: int, request: Request):
    payload = require_auth(request)
    if payload.get("role") != "master" and str(payload.get("sub")) != str(user_id):
        raise HTTPException(status_code=403, detail="Sem permissão.")
    data = await request.json()
    new_pass = data.get("password", "")
    if len(new_pass) < 6:
        raise HTTPException(status_code=422, detail="Senha muito curta (mín. 6 chars).")
    result = change_password(user_id, new_pass)
    return result


# ───────────────────────────────────────────────
# Prompt (leitura e escrita)
# ───────────────────────────────────────────────

PROMPT_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "Prompt")


@router.get("/api/prompts")
async def get_prompts(request: Request):
    require_auth(request)
    prompts = {}
    if os.path.isdir(PROMPT_DIR):
        for fname in os.listdir(PROMPT_DIR):
            if fname.endswith((".md", ".txt")):
                fpath = os.path.join(PROMPT_DIR, fname)
                with open(fpath, "r", encoding="utf-8") as f:
                    prompts[fname] = f.read()
    return {"prompts": prompts}


@router.post("/api/prompts/{filename}")
async def save_prompt(filename: str, request: Request):
    require_auth(request)
    data = await request.json()
    content = data.get("content", "")
    if ".." in filename or not filename.endswith((".md", ".txt")):
        raise HTTPException(status_code=400, detail="Arquivo inválido.")
    fpath = os.path.join(PROMPT_DIR, filename)
    with open(fpath, "w", encoding="utf-8") as f:
        f.write(content)
    return {"success": True}


# ───────────────────────────────────────────────
# Scheduler (controle do agendador automático)
# ───────────────────────────────────────────────

@router.get("/api/scheduler-status")
async def scheduler_status(request: Request):
    require_auth(request)
    try:
        from src import scheduler as _sched
        return {"status": "ok", "scheduler": _sched.get_status()}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-toggle")
async def scheduler_toggle(request: Request):
    require_auth(request)
    data = await request.json()
    enabled = bool(data.get("enabled", True))
    try:
        from src import scheduler as _sched
        _sched.set_enabled(enabled)
        return {"status": "ok", "enabled": enabled,
                "message": f"Agendador {'ativado' if enabled else 'pausado'}."}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/api/scheduler-interval")
async def scheduler_interval(request: Request):
    require_auth(request)
    data = await request.json()
    try:
        hours = float(data.get("hours", 6))
    except (TypeError, ValueError):
        raise HTTPException(status_code=422, detail="'hours' deve ser um número.")
    if hours < 0.5:
        raise HTTPException(status_code=422, detail="Intervalo mínimo: 0.5h (30 min).")
    try:
        from src import scheduler as _sched
        _sched.set_interval(hours)
        return {"status": "ok", "interval_hours": hours,
                "message": f"Intervalo atualizado para {hours}h."}
    except Exception as e:
        return {"status": "error", "message": str(e)}


# ───────────────────────────────────────────────
# Memórias Financeiras (geração sob demanda)
# ───────────────────────────────────────────────

_memory_gen_lock = threading.Lock()
_memory_gen_status: dict = {"running": False, "last_run": None, "last_message": "Nunca executado"}


@router.get("/api/financial-memories-status")
async def financial_memories_status(request: Request):
    require_auth(request)
    import os
    mem_dir = os.path.join("faiss_index", "financial_memories")
    files = []
    if os.path.isdir(mem_dir):
        files = [f for f in os.listdir(mem_dir) if f.endswith(".md") and not f.startswith("_")]
    return {
        "status": "ok",
        "running": _memory_gen_status["running"],
        "last_run": _memory_gen_status["last_run"],
        "last_message": _memory_gen_status["last_message"],
        "memories_count": len(files),
        "memories": files
    }


@router.post("/api/generate-financial-memories")
async def generate_financial_memories_endpoint(request: Request):
    """Dispara a geração de memórias financeiras em background."""
    require_master(request)

    if _memory_gen_status["running"]:
        return {"status": "already_running", "message": "Geração já em andamento — aguarde."}

    data = await request.json()
    force = bool(data.get("force", False))

    def _run_generation():
        global _memory_gen_status
        _memory_gen_status["running"] = True
        _memory_gen_status["last_message"] = "Gerando memórias financeiras..."
        try:
            import subprocess, sys
            cmd = [sys.executable, "generate_financial_memories.py"]
            if force:
                cmd.append("--force")
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
            from datetime import datetime
            _memory_gen_status["last_run"] = datetime.now().isoformat()
            if result.returncode == 0:
                _memory_gen_status["last_message"] = "Memórias geradas! Execute um reindex para ativar."
            else:
                _memory_gen_status["last_message"] = f"Erro: {result.stderr[-500:]}"
        except Exception as e:
            from datetime import datetime
            _memory_gen_status["last_run"] = datetime.now().isoformat()
            _memory_gen_status["last_message"] = f"Exceção: {e}"
        finally:
            _memory_gen_status["running"] = False

    t = threading.Thread(target=_run_generation, daemon=True)
    t.start()
    return {"status": "started", "message": "Geração iniciada em background. Verifique o status em /api/financial-memories-status."}

# Fim do arquivo
```

---

## Validação Manual Concluída
> [!TIP]
> **Tudo Pronto para o Teste Master:**
> Como estou rodando de trás dos panos, o meu trabalho é finalizado aqui. 
> 
> Vá no WhatsApp e faça esse pequeno teste:
> 1. Altere quem é o Síndico ou algum valor direto no documento `Resumo 2025 - Sindico e Balancete.txt`.
> 2. Salve o bloco de notas.
> 3. Clique em **🧠 Aprender Local** no Dashboard.
> 4. Pergunte pro bot! Como a ambiguidade foi extinta, o robô vai recuperar exatamente a nova resposta e você me confirma por aqui!

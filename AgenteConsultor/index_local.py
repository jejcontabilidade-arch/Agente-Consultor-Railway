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

            # Buscar contexto de data/periodo
            periodo = ""
            if isinstance(data, dict):
                if "metadata" in data and "period" in data["metadata"]:
                    periodo = data["metadata"]["period"]
                elif "contexto" in data and "periodo_referencia" in data["contexto"]:
                    periodo = data["contexto"]["periodo_referencia"]

            prefix = f"({periodo}) " if periodo else ""
            linhas = [f"DADOS LOCAIS DO ARQUIVO: {rel}"]
            
            if isinstance(data, dict):
                has_qa = False
                for qa_key in ["rag_questions", "perguntas_e_respostas", "perguntas_e_respostas_financeiras"]:
                    if qa_key in data and isinstance(data[qa_key], list):
                        has_qa = True
                        linhas.append(f"\n## PERGUNTAS E RESPOSTAS {prefix}\n")
                        for qa in data[qa_key]:
                            q = qa.get("q", qa.get("pergunta", ""))
                            a = qa.get("a", qa.get("resposta", ""))
                            linhas.append(f"P: {prefix}{q}\nR: {a}\n")

                if has_qa:
                    # Inclui resumos se existirem para reforçar buscas que não estão no QA
                    if "summary" in data:
                        linhas.append(f"\n## RESUMO ({periodo})\n{json.dumps(data['summary'], indent=2, ensure_ascii=False)}")
                    if "revenues" in data:
                        linhas.append(f"\n## RECEITAS ({periodo})\n{json.dumps(data['revenues'], indent=2, ensure_ascii=False)}")
                    if "expenses" in data:
                        linhas.append(f"\n## DESPESAS ({periodo})\n{json.dumps(data['expenses'], indent=2, ensure_ascii=False)}")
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

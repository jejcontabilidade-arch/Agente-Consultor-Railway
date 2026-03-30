"""
rebuild_index_meta.py — BUG 1 fix

Reconstrói o index_meta.json a partir dos metadados dos documentos
já gravados no índice FAISS. Executar UMA VEZ após a correção do BUG 2.

Uso:
    python scripts/rebuild_index_meta.py
"""
import os
import sys
import json
import pickle
from pathlib import Path

# Adiciona o diretório raiz no sys.path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

FAISS_DIR = ROOT / "faiss_index"
PKL_PATH  = FAISS_DIR / "index.pkl"
META_PATH = FAISS_DIR / "index_meta.json"

def main():
    if not PKL_PATH.exists():
        print(f"[ERRO] {PKL_PATH} não encontrado.")
        sys.exit(1)

    print(f"[BUG 1] Lendo {PKL_PATH} ...")
    with open(PKL_PATH, "rb") as f:
        data = pickle.load(f)

    # O pickle do FAISS salva uma tupla (InMemoryDocstore, {uuid: doc})
    # data pode ser um InMemoryDocstore ou a tupla (loja, map)
    if isinstance(data, tuple):
        docstore = data[0]
        docs_dict = docstore._dict if hasattr(docstore, "_dict") else {}
    else:
        docs_dict = data._dict if hasattr(data, "_dict") else {}

    print(f"[BUG 1] {len(docs_dict)} chunks encontrados no FAISS.")

    meta = {}
    skipped = 0
    for doc_id, doc in docs_dict.items():
        m = doc.metadata if hasattr(doc, "metadata") else {}
        # Chaves reais: 'id' (Google Drive file ID), 'source' (nome do arquivo), 'modifiedTime'
        file_id   = m.get("id") or m.get("file_id") or ""
        source    = m.get("source") or m.get("title") or m.get("file_name") or ""
        mod_time  = m.get("modifiedTime") or m.get("modified_time") or ""

        if not file_id and not source:
            skipped += 1
            continue

        key = file_id if file_id else source
        if key not in meta:
            meta[key] = {
                "file_id": file_id,
                "source": source,
                "modifiedTime": mod_time,
            }

    with open(META_PATH, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    print(f"[BUG 1] index_meta.json reconstruído: {len(meta)} arquivos únicos indexados.")
    if skipped:
        print(f"[BUG 1] {skipped} chunks sem file_id/source foram ignorados (dados antigos sem metadados).")
    print(f"[BUG 1] A indexação incremental ('apenas novos') agora funcionará corretamente.")

if __name__ == "__main__":
    main()

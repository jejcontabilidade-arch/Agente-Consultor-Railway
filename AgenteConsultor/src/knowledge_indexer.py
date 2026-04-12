"""
knowledge_indexer.py — Indexa os arquivos de comportamento (exemplos e refinamento)
como documentos FAISS com metadados especiais.

Esses arquivos eram antes injetados inteiros no prompt (~57K tokens desperdiçados).
Agora são indexados como chunks buscáveis e só aparecem quando relevantes.
"""
import os
from typing import List

from langchain.schema import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

_BASE_PROMPT_DIR = os.path.join(os.path.dirname(__file__), "..", "Prompt")

# Arquivos de comportamento que serão indexados no FAISS (não mais no prompt fixo)
_BEHAVIOR_FILES = {
    "04_refinamento": "regra_refinamento",
    "05_exemplos": "exemplo_comportamento",
}


def load_behavior_documents(instance_id: str) -> List[Document]:
    """
    Carrega os arquivos de comportamento como documentos LangChain.

    Retorna chunks com metadata: type=comportamento_interno
    para distingui-los de documentos do condomínio durante a busca.

    Os separadores são ordenados por prioridade (nível de seção → parágrafo → palavra)
    para que cada chunk corresponda a um exemplo ou regra completa sempre que possível.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,
        chunk_overlap=80,
        separators=[
            # Corta primeiro nos limites naturais dos exemplos/regras (prioridade maior → menor)
            "\n## Exemplo",
            "\n## Regra",
            "\n## ",
            "\n### ",
            "\n---\n",
            "\n\n",
            "\n",
            " ",
        ],
    )

    from src.prompt_builder import _get_prompt_dir
    prompt_dir = _get_prompt_dir(instance_id)

    docs: List[Document] = []
    for filename, doc_type in _BEHAVIOR_FILES.items():
        path = os.path.join(prompt_dir, f"{filename}.md")
        if not os.path.exists(path):
            path = os.path.join(_BASE_PROMPT_DIR, f"{filename}.md")
            if not os.path.exists(path):
                print(f"[knowledge_indexer] Arquivo não encontrado: {path}")
                continue

        with open(path, "r", encoding="utf-8") as f:
            content = f.read()

        file_size_kb = os.path.getsize(path) / 1024
        print(
            f"[knowledge_indexer] Processando {filename}.md "
            f"({file_size_kb:.1f} KB) como tipo '{doc_type}'"
        )

        raw_doc = Document(
            page_content=content,
            metadata={
                "source": f"{filename}.md",
                "type": "comportamento_interno",
                "subtype": doc_type,
                "id": f"behavior_{filename}",
                "modifiedTime": None,  # arquivos locais não têm modifiedTime do Drive
            },
        )

        chunks = splitter.split_documents([raw_doc])
        # Propaga os metadados para todos os chunks
        for chunk in chunks:
            chunk.metadata.update(raw_doc.metadata)

        docs.extend(chunks)
        print(f"[knowledge_indexer] {filename}.md -> {len(chunks)} chunks gerados")

    return docs

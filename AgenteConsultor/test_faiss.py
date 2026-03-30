import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.rag import _get_embeddings
from langchain_community.vectorstores import FAISS
from src.config import VECTOR_STORE_PATH

try:
    embeddings = _get_embeddings()
    vs = FAISS.load_local(
        VECTOR_STORE_PATH,
        embeddings,
        allow_dangerous_deserialization=True
    )
    print("Success")
except Exception as e:
    import traceback
    with open("faiss_err.txt", "w", encoding="utf-8") as f:
        f.write(traceback.format_exc())

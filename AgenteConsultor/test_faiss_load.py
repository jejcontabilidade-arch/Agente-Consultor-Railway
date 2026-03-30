import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.rag import _carregar_vectorstore

vs = _carregar_vectorstore()
print(f"Loaded VS: {vs}")

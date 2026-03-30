import os
import sys

sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from src.rag import get_qa_chain
from src.database import init_db

init_db()
qa = get_qa_chain()
if qa:
    print("SUCCESS: qa chain loaded. Local FAISS is working!")
else:
    print("FAIL: qa chain is None.")

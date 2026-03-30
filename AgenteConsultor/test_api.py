import sys
import os
import requests

sys.path.append(r"c:\Users\jejco\Desktop\Agente JOTA\AgenteConsultor")
from src.auth.jwt_handler import create_token
token = create_token(1, "jejcontabilidade@gmail.com", "admin")
url = "http://localhost:5007/api/upload"

file_path = r"c:\Users\jejco\Desktop\Agente JOTA\AgenteConsultor\faiss_index\uploads\Documento de Referência para Sistema RAG_ Ata da Assembleia Geral Ordinária do Edifício Real Paris.md"

headers = {"Authorization": f"Bearer {token}"}
with open(file_path, "rb") as f:
    r = requests.post(url, headers=headers, files={"file": f})
    
print("HTTP Status Code:", r.status_code)
print("Response JSON/Text:", r.text)

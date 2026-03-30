import requests

login_url = "http://localhost:5000/api/login"
upload_url = "http://localhost:5000/api/upload"

login_data = {"username": "jejcontabilidade@gmail.com", "password": "@2024@j&j@"}
r_login = requests.post(login_url, json=login_data)
token = r_login.json().get("token")

if not token:
    print("Falha no login!")
    print(r_login.text)
    exit(1)

file_path = r"c:\Users\jejco\Desktop\Agente JOTA\AgenteConsultor\faiss_index\uploads\Documento de Referência para Sistema RAG_ Ata da Assembleia Geral Ordinária do Edifício Real Paris.md"

headers = {"Authorization": f"Bearer {token}"}
with open(file_path, "rb") as f:
    print("[SCRIPT] Enviando POST multipart/form-data")
    r = requests.post(upload_url, headers=headers, files={"file": f})
    
print("HTTP Status Code:", r.status_code)
print("Response JSON/Text:", r.text)

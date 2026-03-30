import requests
import time
import os
import sys

BASE_URL = "http://localhost:5000"

print("==================================================")
print("--- TESTE 1: UPLOAD DE ARQUIVO LOCAL (.md) ---")
print("==================================================")
file_path = r"C:\Users\jejco\Downloads\Documento de Referência para Sistema RAG_ Ata da Assembleia Geral Ordinária do Edifício Real Paris.md"

if not os.path.exists(file_path):
    print(f"Arquivo não encontrado: {file_path}")
else:
    print(f"Enviando arquivo: {os.path.basename(file_path)}")
    print(f"Tamanho original do arquivo: {os.path.getsize(file_path)} bytes")
    
    with open(file_path, "rb") as f:
        # Envia como multipart/form-data assim como o painel faz
        files = {"file": (os.path.basename(file_path), f, "text/markdown")}
        resp = requests.post(f"{BASE_URL}/api/upload", files=files)
        print("HTTP Status Code (Local):", resp.status_code)
        try:
            print("Resposta JSON (Local):", resp.json())
        except:
            print("Resposta Raw (Local):", resp.text)

print("\n==================================================")
print("--- TESTE 2: IMPORTAÇÃO DO GOOGLE DRIVE (.md) ---")
print("==================================================")
# Link_id extraído do link fornecido pelo usuário: 1TC1QTqVGO5FXzVCIWFsnmKp2ctdZ1Txx
drive_id = "1TC1QTqVGO5FXzVCIWFsnmKp2ctdZ1Txx"
print(f"Solicitando indexação do ID: {drive_id}")

resp2 = requests.post(f"{BASE_URL}/api/settings/reindex_single?ids={drive_id}")
print("HTTP Status Code (Drive):", resp2.status_code)
try:
    print("Resposta JSON (Drive):", resp2.json())
except:
    print("Resposta Raw (Drive):", resp2.text)

print("==================================================")
print("TESTES CONCLUÍDOS")
print("==================================================")

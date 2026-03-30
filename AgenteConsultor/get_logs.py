import urllib.request
import json
import sys

try:
    from src.auth.jwt_handler import create_token
except ImportError as e:
    print(f"Erro importando create_token: {e}")
    sys.exit(1)

token = create_token(1, "admin", "master")
url = "http://localhost:5000/api/index-status"

req = urllib.request.Request(url, headers={"Authorization": f"Bearer {token}"})

try:
    with urllib.request.urlopen(req) as response:
        data = response.read().decode('utf-8')
        with open("logs.txt", "w", encoding="utf-8") as f:
            f.write(data)
        print("Logs de indexação salvos em logs.txt")
except Exception as e:
    print(f"Erro ao buscar logs: {e}")

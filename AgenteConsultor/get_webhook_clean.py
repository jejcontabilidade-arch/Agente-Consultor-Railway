import requests
import os
import urllib.parse
import json
from dotenv import load_dotenv

load_dotenv()

def get_webhook():
    base_url = os.getenv("EVOLUTION_API_URL").rstrip("/")
    api_key = os.getenv("EVOLUTION_API_KEY")
    instance = os.getenv("EVOLUTION_INSTANCE_NAME")
    encoded_instance = urllib.parse.quote(instance)
    
    url = f"{base_url}/webhook/find/{encoded_instance}"
    headers = {"apikey": api_key}
    
    print(f"Buscando config em {url}...")
    try:
        resp = requests.get(url, headers=headers, timeout=10)
        print(f"Status: {resp.status_code}")
        data = resp.json()
        with open("webhook_current.json", "w") as f:
            json.dump(data, f, indent=2)
        print("Arquivo webhook_current.json salvo.")
    except Exception as e:
        print(f"Erro: {e}")

if __name__ == "__main__":
    get_webhook()

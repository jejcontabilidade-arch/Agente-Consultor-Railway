import asyncio
import httpx
import sys
import os
import json

# Add src to path
sys.path.append(os.path.abspath(os.curdir))

from src.config import EVOLUTION_API_URL, EVOLUTION_API_KEY, EVOLUTION_INSTANCE_NAME

async def get_webhook():
    url = f"{EVOLUTION_API_URL.rstrip('/')}/webhook/find/{EVOLUTION_INSTANCE_NAME}"
    headers = {"apikey": EVOLUTION_API_KEY}
    
    async with httpx.AsyncClient(timeout=10.0) as client:
        try:
            response = await client.get(url, headers=headers)
            if response.status_code == 200:
                print(json.dumps(response.json(), indent=2))
            else:
                print(f"Erro {response.status_code}: {response.text}")
        except Exception as e:
            print(f"Erro: {e}")

if __name__ == "__main__":
    asyncio.run(get_webhook())

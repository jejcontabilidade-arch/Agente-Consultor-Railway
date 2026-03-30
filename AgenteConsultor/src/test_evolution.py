import asyncio
import logging
import sys
import os

# Add src to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.evolution import EvolutionClient

logging.basicConfig(level=logging.INFO)

async def test_connection():
    import httpx
    client = EvolutionClient()
    print(f"Verificando instância: {client.instance}")
    
    # Debug: List all instances
    url_all = f"{client.base_url}/instance/fetchInstances"
    async with httpx.AsyncClient(timeout=client.timeout) as http_client:
        resp = await http_client.get(url_all, headers=client.headers)
        print(f"Todas as Instâncias: {resp.json()}")
    
    status = await client.get_connection_status()
    print(f"Status retornado para '{client.instance}': '{status}'")
    
    if status != "open":
        print("Buscando dados de conexão...")
        data = await client.get_connect_data()
        if data and "base64" in data:
            print("QR Code (base64) recebido com sucesso!")
            # print(data["base64"][:50] + "...")
        else:
            print("Falha ao receber QR Code.")
    else:
        print("Instância já está aberta.")

if __name__ == "__main__":
    asyncio.run(test_connection())

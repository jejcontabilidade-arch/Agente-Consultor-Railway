import os
import httpx
import logging
import urllib.parse
from src.config import EVOLUTION_API_URL, EVOLUTION_API_KEY, EVOLUTION_INSTANCE_NAME

logger = logging.getLogger(__name__)

class EvolutionClient:
    def __init__(self, base_url=None, api_key=None, instance_name=None):
        self.base_url = (base_url or EVOLUTION_API_URL).rstrip("/")
        self.api_key = api_key or EVOLUTION_API_KEY
        self.instance = instance_name or EVOLUTION_INSTANCE_NAME
        self.headers = {
            "apikey": self.api_key,
            "Content-Type": "application/json"
        }
        self.timeout = httpx.Timeout(90.0, connect=20.0, read=90.0)
        self.instance_encoded = urllib.parse.quote(self.instance)

    async def set_webhook(self, webhook_url: str = None):
        # Lê WEBHOOK_URL dinamicamente: prioriza parâmetro > os.environ > vazio
        url_to_use = webhook_url or os.environ.get("WEBHOOK_URL", "").strip().strip('"').strip("'")
        if not url_to_use:
            logger.warning("WEBHOOK_URL não configurado no .env")
            return
        
        url = f"{self.base_url}/webhook/set/{self.instance_encoded}"
        payload = {
            "webhook": {
                "url": url_to_use,
                "enabled": True,
                "webhookBase64": False,
                "events": [
                    "MESSAGES_UPSERT",
                    "CONNECTION_UPDATE"
                ]
            }
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                logger.info(f"Enviando config webhook para {url} | URL destino: {url_to_use}")
                response = await client.post(url, json=payload, headers=self.headers)
                data = response.json()
                if response.status_code in (200, 201):
                    logger.info(f"Webhook configurado com sucesso: {url_to_use}")
                else:
                    logger.error(f"Erro ao configurar webhook: {data}")
                return data
            except Exception as e:
                logger.error(f"Erro na requisição de webhook: {e}")
                return None

    async def get_webhook(self):
        url = f"{self.base_url}/webhook/find/{self.instance_encoded}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url, headers=self.headers)
                return response.json()
            except Exception as e:
                logger.error(f"Erro ao buscar webhook: {e}")
                return None

    async def send_text(self, number: str, text: str):
        url = f"{self.base_url}/message/sendText/{self.instance_encoded}"
        
        # Ensure number is a JID
        if "@" not in number:
            # Clean non-digits
            clean_number = "".join(filter(str.isdigit, number))
            number = f"{clean_number}@s.whatsapp.net"
            
        payload = {
            "number": number,
            "text": text
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, json=payload, headers=self.headers)
                if response.status_code not in [200, 201]:
                    logger.error(f"Erro da API Evolution ({response.status_code}): {response.text}")
                return response.json()
            except Exception as e:
                logger.error(f"Erro ao enviar texto para {number}: {e}")
                import traceback
                logger.error(traceback.format_exc())
                return {"status": "error", "message": str(e)}

    async def send_media(self, number: str, media_path: str, media_type: str, caption: str = ""):
        """
        media_type should be 'image', 'audio', etc.
        """
        import base64
        import os
        import mimetypes

        url = f"{self.base_url}/message/sendMedia/{self.instance_encoded}"
        
        with open(media_path, "rb") as f:
            data = f.read()
            base64_data = base64.b64encode(data).decode("utf-8")

        mime_type = mimetypes.guess_type(media_path)[0] or "application/octet-stream"
        file_name = os.path.basename(media_path)

        payload = {
            "number": number,
            "media": base64_data,
            "mediatype": media_type,
            "mimetype": mime_type,
            "caption": caption,
            "fileName": file_name
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, json=payload, headers=self.headers)
                return response.json()
            except Exception as e:
                logger.error(f"Erro ao enviar mídia ({media_type}) para {number}: {e}")
                return {"status": "error", "message": str(e)}

    async def send_audio(self, number: str, audio_path: str):
        # Evolution API has a specific endpoint or can use sendMedia
        # Using sendMedia with 'audio' type and PTT true if possible
        import base64
        import os
        
        url = f"{self.base_url}/message/sendWhatsAppAudio/{self.instance_encoded}"
        
        # Ensure number is a JID
        if "@" not in number:
            clean_number = "".join(filter(str.isdigit, number))
            number = f"{clean_number}@s.whatsapp.net"
            
        with open(audio_path, "rb") as f:
            data = f.read()
            base64_data = base64.b64encode(data).decode("utf-8")

        payload = {
            "number": number,
            "audio": base64_data,
            "delay": 1200
        }

        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, json=payload, headers=self.headers)
                if response.status_code not in [200, 201]:
                    logger.error(f"Erro da API Evolution no Áudio ({response.status_code}): {response.text}")
                return response.json()
            except Exception as e:
                logger.error(f"Erro ao enviar áudio (PTT) para {number}: {e}")
                return {"status": "error", "message": str(e)}

    async def download_media(self, message_key: dict, message_data: dict = None):
        """
        Downloads media from a message using the Evolution API.
        message_key should contain remoteJid, fromMe, and id.
        message_data is the full message object from the webhook.
        """
        # Try the v2 endpoint first
        url = f"{self.base_url}/chat/getBase64FromMediaMessage/{self.instance_encoded}"
        
        # Evolution API often expects the full message object, not just the key
        payload = {
            "message": message_data if message_data else {},
            "convertToMp4": False  # For audio/video
        }
        
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                print(f"DEBUG: Tentando baixar mídia em {url}")
                print(f"DEBUG: Payload keys: {payload.keys()}")
                response = await client.post(url, json=payload, headers=self.headers)
                
                if response.status_code == 200 or response.status_code == 201:
                    logger.info("Mídia baixada com sucesso (base64)")
                    return response.json()
                else:
                    logger.error(f"Erro ao baixar mídia ({response.status_code}): {response.text}")
                    return None
            except Exception as e:
                logger.error(f"Exceção ao baixar mídia: {e}")
                return None

    async def get_connection_status(self):
        """
        Checks if the instance is connected.
        """
        url = f"{self.base_url}/instance/connectionState/{self.instance_encoded}"
        status_timeout = httpx.Timeout(5.0, connect=3.0, read=5.0)
        async with httpx.AsyncClient(timeout=status_timeout) as client:
            try:
                response = await client.get(url, headers=self.headers)
                if response.status_code == 200:
                    data = response.json()
                    # data: {"instance": {"instanceName": "...", "state": "open"}}
                    return data.get("instance", {}).get("state")
                return None
            except Exception as e:
                logger.error(f"Erro ao verificar status de conexão: {e}")
                return None

    async def get_connect_data(self):
        """
        Retrieves QR code or connection data.
        """
        url = f"{self.base_url}/instance/connect/{self.instance_encoded}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.get(url, headers=self.headers)
                if response.status_code == 200:
                    return response.json()
                return None
            except Exception as e:
                logger.error(f"Erro ao buscar dados de conexão (QR): {e}")
                return None

    async def logout(self):
        """
        Logs out of the current instance.
        """
        url = f"{self.base_url}/instance/logout/{self.instance_encoded}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, headers=self.headers)
                return response.json()
            except Exception as e:
                logger.error(f"Erro ao fazer logout: {e}")
                return None

    async def get_instance(self):
        """
        Gets details about the current instance.
        """
        url = f"{self.base_url}/instance/fetchInstances?instanceName={self.instance}"
        status_timeout = httpx.Timeout(5.0, connect=3.0, read=5.0)
        async with httpx.AsyncClient(timeout=status_timeout) as client:
            try:
                response = await client.get(url, headers=self.headers)
                if response.status_code == 200:
                    data = response.json()
                    # Evolution v2 returns a list or direct object depending on endpoint
                    return data
                return None
            except Exception as e:
                logger.error(f"Erro ao buscar detalhes da instância: {e}")
                return None

import httpx
import logging

logger = logging.getLogger(__name__)

class WhatsAppClient:
    def __init__(self, manager_url: str):
        self.base_url = manager_url.rstrip("/")

    async def set_webhook(self, instance_id: str, webhook_url: str):
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/webhook/set/{instance_id}",
                json={"webhook": {"url": webhook_url}}
            )
            return resp.json()

    async def get_webhook(self, instance_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/webhook/find/{instance_id}")
            return resp.json()

    async def get_connection_status(self, instance_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/instance/connectionState/{instance_id}")
            data = resp.json()
            return data.get("instance", {}).get("state", "closed")

    async def get_connection_info(self, instance_id: str):
        """Retorna { status: 'open', user: { id: '...', name: '...' } }"""
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/instance/connectionState/{instance_id}")
            return resp.json()

    async def get_connect_data(self, instance_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.get(f"{self.base_url}/instance/connect/{instance_id}")
            return resp.json()

    async def logout(self, instance_id: str):
        async with httpx.AsyncClient() as client:
            resp = await client.post(f"{self.base_url}/instance/logout/{instance_id}")
            return resp.json()

    async def send_text(self, instance_id: str, number: str, text: str):
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base_url}/message/sendText/{instance_id}",
                json={"number": number, "text": text}
            )
            return resp.json()

    async def send_audio(self, instance_id: str, number: str, audio_path: str):
        # NOTE: wpp-manager /server.js does not currently implement sendAudio
        logger.warning(f"send_audio not fully implemented in wpp-manager for instance {instance_id}")
        return {"status": "not_implemented"}

    async def download_media(self, instance_id: str, message_key: dict, data: dict):
        async with httpx.AsyncClient() as client:
            # The data passed should be the webhook payload. 
            # We need to extract the raw message
            message_payload = data.get("message", data) if isinstance(data, dict) else data
            resp = await client.post(
                f"{self.base_url}/chat/getBase64FromMediaMessage/{instance_id}",
                json={"message": message_payload}
            )
            return resp.json()

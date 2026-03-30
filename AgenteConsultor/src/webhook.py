from fastapi import FastAPI, Request, BackgroundTasks
from fastapi.responses import JSONResponse, RedirectResponse
import json
import os
import logging
from src.api.dashboard_api import router as dashboard_router
from src.utils.logger_manager import logger

app = FastAPI(title="JOTA Bot Professional")

# Inclui as rotas do dashboard (HTML, Logs, Config)
app.include_router(dashboard_router)

@app.get("/logout")
async def logout_route():
    from src.bot import whatsapp_client
    logger.info("Efetuando logout da instância...")
    # NOTE: /logout needs to specify instance_id, assuming default "1" for top-level logout
    await whatsapp_client.logout("1")
    import asyncio
    await asyncio.sleep(2)
    return RedirectResponse(url="/")

@app.post("/webhook/{instance_id}")
async def whatsapp_webhook(instance_id: str, request: Request, background_tasks: BackgroundTasks):
    try:
        data = await request.json()
        # BUG 7 fix: dump apenas em modo debug (não expor dados de usuários em produção)
        if os.environ.get("DEBUG_WEBHOOK", "0") == "1":
            with open("last_webhook.json", "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            print(f"--- WEBHOOK SALVO EM last_webhook.json ---")
            
        event = data.get("event")
        payload_data = data.get("data")
        
        if not event:
            logger.warning("Webhook recebido sem campo 'event'")
            return {"status": "error", "message": "No event field"}

        event_clean = event.lower().replace("_", ".")
        
        if event_clean != "connection.update":
            logger.info(f"Webhook {event} recebido")
        
        # Decode Base64 if necessary
        if isinstance(payload_data, str):
            import base64
            try:
                decoded_data = base64.b64decode(payload_data).decode('utf-8')
                payload_data = json.loads(decoded_data)
            except Exception as e:
                logger.error(f"Erro ao decodificar Base64: {e}")
        
        if event_clean == "messages.upsert":
            if isinstance(payload_data, dict):
                from src.bot import process_incoming_message
                # Baileys / WPP-Manager handling
                if "message" in payload_data and isinstance(payload_data["message"], dict) and "key" in payload_data["message"]:
                    msg_to_process = payload_data["message"]
                    msg_to_process["pushName"] = payload_data.get("pushName", "Usuário")
                else:
                    msg_to_process = payload_data

                # ── Diagnóstico detalhado (P2 fix) ──────────────────────
                key        = msg_to_process.get("key", {})
                from_me    = key.get("fromMe", False)
                remote_jid = key.get("remoteJid", "")
                msg_content = msg_to_process.get("message", {})
                msg_types  = list(msg_content.keys()) if isinstance(msg_content, dict) else []
                push_name  = msg_to_process.get("pushName", "Desconhecido")

                logger.info(
                    f"[Webhook] from={push_name} | jid={remote_jid} | "
                    f"fromMe={from_me} | tipos={msg_types}"
                )

                if from_me:
                    logger.info(f"[Webhook] Mensagem propria ignorada (fromMe=True) | jid={remote_jid}")
                elif not remote_jid:
                    logger.warning("[Webhook] remoteJid vazio — mensagem descartada")
                elif not msg_content:
                    logger.warning(f"[Webhook] Conteudo vazio de {push_name} — descartada")
                else:
                    logger.info(f"[Webhook] Despachando para bot da intancia {instance_id}: {push_name} | tipos={msg_types}")
                    background_tasks.add_task(process_incoming_message, instance_id, msg_to_process)
            else:
                logger.warning(f"[Webhook] payload_data nao e dict: {type(payload_data)} — ignorado")
        
        return {"status": "success"}
    except Exception as e:
        logger.error(f"Erro no processamento do webhook: {e}")
        return {"status": "error", "message": str(e)}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000)

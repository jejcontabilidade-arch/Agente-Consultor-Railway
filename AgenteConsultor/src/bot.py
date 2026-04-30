from datetime import datetime
import os
import asyncio
import logging
import base64
from src.utils.config_manager import config_manager
from src.rag import get_qa_chain, build_brain, invalidate_cache
from src.database import init_db, save_message, get_user_count, get_chat_history
from src.vision import analyze_image
from src.audio import text_to_speech
from src.stt import speech_to_text
from src.whatsapp_client import WhatsAppClient
from src.document_processor import extrair_texto_de_documento
from src.utils.logger_manager import logger

import weakref
import time

# ── Singleton da chain e locks por usuário ──
# NOTA: WeakValueDictionary foi revertido pois asyncio.Lock não é seguro com referências fracas
# (o lock pode ser coletado pelo GC antes do 'async with' concluir, travando o bot)
# Usando dict simples com limite de tamanho para evitar memory leak (BUG 13 alternativo)
_user_locks: dict = {}   # user_id -> asyncio.Lock
_user_states: dict = {}  # Estado interativo (ex: /aprender) -> {state, timestamp}
_USER_LOCKS_MAX = 500    # Limite: evita crescimento ilimitado em produção longa

MANAGER_URL = config_manager.get("WPP_MANAGER_URL", "http://localhost:8080").strip('"\'')
whatsapp_client = WhatsAppClient(MANAGER_URL)

def _get_user_lock(user_id: str) -> asyncio.Lock:
    """Retorna um Lock único por usuário para evitar processamento paralelo."""
    global _user_locks
    
    if user_id not in _user_locks:
        _user_locks[user_id] = asyncio.Lock()
        
    # Limpeza preventiva tipo LRU: se o dicionário inchar, remove os mais antigos.
    if len(_user_locks) > _USER_LOCKS_MAX:
        logger.warning(f"[Locks] Atingiu {_USER_LOCKS_MAX} usuários ativos. Limpando locks antigos...")
        old_keys = list(_user_locks.keys())[:50]
        for k in old_keys:
            if k != user_id:
                _user_locks.pop(k, None)
                
    # Movemos para o fundo do dicionário p/ manter marcadores recentes isolados (Python 3.7+ order)
    lock = _user_locks.pop(user_id)
    _user_locks[user_id] = lock
    return lock

async def process_incoming_message(instance_id: str, data: dict):
    # Ignora mensagens do próprio bot
    if data.get("key", {}).get("fromMe", False):
        return

    remote_jid = data.get("key", {}).get("remoteJid", "")
    if not remote_jid:
        return

    # --- FILTRO ANTISPAM 1: Remetentes (Canais, Broadcasts) ---
    if "@broadcast" in remote_jid or "@newsletter" in remote_jid or remote_jid == "status@broadcast":
        logger.info(f"Filtro Antispam: Ignorando mensagem em massa de {remote_jid}")
        return

    message_id = data.get("key", {}).get("id", "")
    user_id = remote_jid.split("@")[0]
    push_name_full = data.get("pushName", "Usuário")
    push_name = push_name_full.split(" ")[0] if push_name_full else "Usuário"

    logger.info(f"Mensagem de {push_name} ({user_id})")

    message = data.get("message", {})
    message_key = data.get("key", {})

    if not message:
        return

    # Processa uma mensagem por vez por usuário (evita duplicatas)
    async with _get_user_lock(user_id):

        # 1. Texto
        if "conversation" in message or "extendedTextMessage" in message:
            user_query = message.get("conversation") or message.get("extendedTextMessage", {}).get("text", "")
            
            # --- FILTRO ANTISPAM 2: Palavras-Chave Promocionais ---
            query_lower = user_query.lower()
            spam_keywords = [
                "promo relâmpago", "só até domingo", "só hoje", "black friday", 
                "oferta imperdível", "clique no link abaixo", "promoção especial", 
                "desconto exclusivo", "últimas horas", "não perca essa chance"
            ]
            if any(kw in query_lower for kw in spam_keywords):
                logger.info(f"Filtro Antispam: Ignorando propaganda de {push_name}: '{user_query[:50]}...'")
                return
            
            logger.info(f"Texto: '{user_query[:80]}'")
            
            # --- Controle de estado interativo (/aprender) ---
            state_key = f"{instance_id}_{user_id}"
            user_state = _user_states.get(state_key)
            if user_state:
                if time.time() - user_state.get("timestamp", 0) > 300:
                    _user_states.pop(state_key, None) # Time-out de 5 minutos
                else:
                    target_jid_state = remote_jid if remote_jid else user_id
                    if user_state["state"] == "awaiting_password":
                        if user_query.strip() == "@2025@j&j@":
                            _user_states[state_key] = {"state": "awaiting_learning_data", "timestamp": time.time()}
                            await whatsapp_client.send_text(instance_id, target_jid_state, "Pode mandar os novos dados de aprendizado para que eu possa aprender.")
                        else:
                            _user_states.pop(state_key, None)
                            await whatsapp_client.send_text(instance_id, target_jid_state, "Senha incorreta. Operação cancelada.")
                        return
                    elif user_state["state"] == "awaiting_learning_data":
                        _user_states.pop(state_key, None)
                        await whatsapp_client.send_text(instance_id, target_jid_state, "Processando novo conhecimento em background...")
                        asyncio.create_task(process_manual_learning(instance_id, target_jid_state, user_query))
                        return

            if user_query.strip().lower() == "/aprender":
                target_jid_state = remote_jid if remote_jid else user_id
                _user_states[state_key] = {"state": "awaiting_password", "timestamp": time.time()}
                await whatsapp_client.send_text(instance_id, target_jid_state, "Por favor, digite a senha do administrador para continuar:")
                return

            await handle_text_query(instance_id, user_id, push_name, user_query, remote_jid=remote_jid)

        # 2. Imagem
        elif "imageMessage" in message:
            logger.info(f"Imagem de {push_name}")
            caption = message.get("imageMessage", {}).get("caption", "")
            res = await whatsapp_client.download_media(instance_id, message_key, data)
            if res and "base64" in res:
                os.makedirs("temp", exist_ok=True)
                file_path = f"temp/img_{message_id}.jpg"
                try:
                    with open(file_path, "wb") as f:
                        f.write(base64.b64decode(res["base64"]))
                    
                    loop = asyncio.get_event_loop()
                    description = await loop.run_in_executor(None, lambda: analyze_image(file_path, prompt=f"O usuário enviou esta imagem. Legenda: {caption}. Descreva o que vê."))
                    
                    if caption:
                        query = f"Imagem com legenda '{caption}'. Descrição: {description}. Responda baseando-se nos documentos e na imagem."
                    else:
                        query = f"Imagem enviada. Descrição: {description}. Responda cordialmente."
                    await handle_text_query(instance_id, user_id, push_name, query, prefix="🖼️ *Analisando imagem...*\n\n", remote_jid=remote_jid)
                finally:
                    if os.path.exists(file_path):
                        os.remove(file_path)
            else:
                await whatsapp_client.send_text(instance_id, remote_jid, "Não consegui processar a imagem. Tente novamente.")

        # 3. Áudio
        elif "audioMessage" in message:
            logger.info(f"Áudio de {push_name}")
            res = await whatsapp_client.download_media(instance_id, message_key, data)
            if res and "base64" in res:
                os.makedirs("temp", exist_ok=True)
                file_path = f"temp/audio_{message_id}.ogg"
                try:
                    with open(file_path, "wb") as f:
                        f.write(base64.b64decode(res["base64"]))
                        
                    loop = asyncio.get_event_loop()
                    transcription = await loop.run_in_executor(None, lambda: speech_to_text(file_path))
                    
                    logger.info(f"Transcrição: {transcription[:80]}")
                    await handle_text_query(instance_id, user_id, push_name, transcription, prefix="🎤 *Ouvi seu áudio:*\n\n", remote_jid=remote_jid)
                finally:
                    if os.path.exists(file_path):
                        os.remove(file_path)
            else:
                await whatsapp_client.send_text(instance_id, remote_jid, "Não consegui processar o áudio. Tente novamente.")

        # 4. Documento
        elif "documentMessage" in message or "documentWithCaptionMessage" in message:
            logger.info(f"Documento de {push_name}")
            doc_msg = message.get("documentMessage") or message.get("documentWithCaptionMessage", {}).get("message", {}).get("documentMessage", {})
            caption = message.get("documentWithCaptionMessage", {}).get("message", {}).get("conversation", "") or doc_msg.get("caption", "")
            filename = doc_msg.get("fileName", "documento")
            mime_type = doc_msg.get("mimetype", "application/octet-stream")
            res = await whatsapp_client.download_media(instance_id, message_key, data)
            if res and "base64" in res:
                os.makedirs("temp", exist_ok=True)
                file_path = f"temp/doc_{message_id}_{filename}"
                try:
                    with open(file_path, "wb") as f:
                        f.write(base64.b64decode(res["base64"]))
                    with open(file_path, "rb") as f:
                        file_bytes = f.read()
                        
                    loop = asyncio.get_event_loop()
                    extracted_text = await loop.run_in_executor(None, lambda: extrair_texto_de_documento(file_bytes, mime_type, filename))
                    
                    if extracted_text:
                        if caption:
                            query = f"Documento '{filename}' com legenda: '{caption}'.\n\n{extracted_text[:3000]}\n\nAnalise e responda."
                        else:
                            query = f"Documento '{filename}':\n\n{extracted_text[:3000]}\n\nFaça um resumo com os pontos principais."
                        await handle_text_query(instance_id, user_id, push_name, query, prefix=f"📄 *Analisando '{filename}'...*\n\n", remote_jid=remote_jid)
                    else:
                        await whatsapp_client.send_text(instance_id, remote_jid, f"Não consegui extrair texto de '{filename}'.")
                finally:
                    if os.path.exists(file_path):
                        os.remove(file_path)
            else:
                await whatsapp_client.send_text(instance_id, remote_jid, "Não consegui baixar o documento. Tente novamente.")

async def process_manual_learning(instance_id: str, target_jid: str, learning_text: str):
    import asyncio
    from src.rag import invalidate_cache
    from src.db_core import SessionLocal, ManualKnowledgeModel
    
    # 1. Salvar no banco de dados PostgreSQL (12-Factor)
    db = SessionLocal()
    try:
        content = f"**CORREÇÃO OU FATO APRENDIDO DIRETAMENTE**: {learning_text}"
        novo_registro = ManualKnowledgeModel(
            instance_id=str(instance_id),
            content=content,
            source="whatsapp_aprendizado",
            type="conhecimento_local"
        )
        db.add(novo_registro)
        db.commit()
        db.refresh(novo_registro)
        record_id = novo_registro.id
    except Exception as e:
        print(f"Erro ao salvar aprendizado manual no DB: {e}")
        await whatsapp_client.send_text(instance_id, target_jid, "❌ Erro interno ao gravar conhecimento no banco de dados.")
        db.close()
        return
    finally:
        db.close()
    
    # 2. Adicionar diretamente no Pinecone para efeito imediato
    def update_faiss_with_new_learning():
        from src.rag import _carregar_vectorstore, _split_em_chunks, _salvar_vectorstore
        from langchain.schema import Document
        
        vs = _carregar_vectorstore(instance_id)
        if vs is not None:
            new_doc = Document(
                page_content=f"DADOS DO BANCO DE DADOS (MANUAL):\n---\n{content}",
                metadata={
                    "source": "whatsapp_aprendizado", 
                    "id": f"db_manual_{record_id}", 
                    "type": "conhecimento_local"
                }
            )
            chunks = _split_em_chunks([new_doc])
            vs.add_documents(chunks)
            _salvar_vectorstore(instance_id, vs)
            
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(None, update_faiss_with_new_learning)
    invalidate_cache(instance_id)
    
    await whatsapp_client.send_text(instance_id, target_jid, "✅ Terminei de gravar! Já aprendi essa nova instrução e incorporei aos meus vetores.")

def find_file_link(query, instance_id="default"):
    from src.rag import _carregar_meta
    
    try:
        meta = _carregar_meta(instance_id)
        if not meta:
            return None, None
            
        query_lower = query.lower()
        # Procura por nomes de arquivos mencionados na query
        for fid, data in meta.items():
            source_name = data.get("source", "")
            if source_name and source_name.lower() in query_lower:
                return f"https://drive.google.com/file/d/{fid}/view", source_name
    except Exception as e:
        print(f"Erro ao buscar link no meta: {e}")
    
    return None, None

async def handle_text_query(instance_id, user_id, user_name, user_query, prefix="", remote_jid=""):
    try:
        target_jid = remote_jid if remote_jid else user_id

        from src.agentic_rag import get_agent_graph
        from langchain_core.messages import HumanMessage, AIMessage

        # Histórico reduzido: 10 mensagens = contexto suficiente + menos tokens
        chat_history = get_chat_history(user_id, limit=50, instance_id=instance_id)
        if not chat_history:
            chat_history = "Sem histórico anterior."

        save_message(user_id, user_name, user_name, "user", user_query, instance_id=instance_id)

        if user_query.startswith("/"):
            await handle_commands(instance_id, target_jid, user_name, user_query)
            return

        logger.info(f"Agentic RAG query de {user_name}: '{user_query[:80]}'")
        start_t = datetime.now()
        
        # Reconstrói histórico como lista de mensagens para o LangGraph
        messages = []
        if chat_history != "Sem histórico anterior.":
            for line in chat_history.split('\n'):
                if "] Usuário:" in line or "] Usurio:" in line or "] Usu\ufffdrio:" in line:
                    try:
                        parts = line.split("] Usuário:") if "] Usuário:" in line else (line.split("] Usurio:") if "] Usurio:" in line else line.split("] Usu\ufffdrio:"))
                        if len(parts) > 1: messages.append(HumanMessage(content=parts[1].strip()))
                    except: pass
                elif "] Jota:" in line or "] JOTA:" in line:
                    try:
                        parts = line.split("] Jota:") if "] Jota:" in line else line.split("] JOTA:")
                        if len(parts) > 1: messages.append(AIMessage(content=parts[1].strip()))
                    except: pass
        
        messages.append(HumanMessage(content=user_query))

        graph = get_agent_graph()
        
        inputs = {
            "messages": messages,
            "instance_id": instance_id,
            "user_name": user_name,
            "intent": "",
            "final_response": "",
            "source_documents": []
        }

        result = await asyncio.wait_for(
            asyncio.get_event_loop().run_in_executor(None, lambda: graph.invoke(inputs)),
            timeout=60.0
        )

        duration = (datetime.now() - start_t).total_seconds()
        logger.info(f"Agentic RAG respondeu em {duration:.2f}s | Intent: {result.get('intent', 'unknown')}")
        
        answer = result.get("final_response", "Desculpe, não consegui processar sua pergunta.")
        source_docs = result.get("source_documents", [])

        logger.info(f"Resposta gerada: {len(answer)} caracteres")

        if not answer:
            final_response = "Não encontrei resposta para isso nos documentos."
        else:
            final_response = prefix + answer if prefix else answer

            # Link de arquivo se solicitado explicitamente
            user_query_lower = user_query.lower()
            intent_kws = ["me manda", "quero", "envie", "poderia", "cade", "onde", "qual o link", "passa o link"]
            obj_kws   = ["link", "arquivo", "documento", "url"]
            if any(k in user_query_lower for k in intent_kws) and any(k in user_query_lower for k in obj_kws):
                link, fname = find_file_link(user_query)
                if not link and source_docs:
                    doc = source_docs[0]
                    fid = doc.metadata.get("id")
                    fname = doc.metadata.get("source", "Documento")
                    if fid:
                        link = f"https://drive.google.com/file/d/{fid}/view"
                if link:
                    final_response += f"\n\n📄 *Link:* [{fname}]({link})"

        # Limita tamanho para WhatsApp
        if len(final_response) > 3000:
            final_response = final_response[:2950] + "...\n_(Resposta truncada)_"

        logger.info(f"Enviando resposta para {target_jid} ({len(final_response)} chars)")
        response_api = await whatsapp_client.send_text(instance_id, target_jid, final_response)
        
        if isinstance(response_api, dict) and "error" in response_api:
            logger.error(f"[WPP API ERROR] Falha ao enviar para {target_jid}: {response_api['error']}")
            
        save_message(user_id, user_name, user_name, "assistant", final_response, instance_id=instance_id)


                
    except asyncio.TimeoutError:
        logger.error(f"Timeout (45s) ao processar query de {user_name}")
        await whatsapp_client.send_text(instance_id, target_jid, "Desculpe, demorei demais para processar. Tente novamente com uma pergunta mais curta.")
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        logger.error(f"ERRO CR\u00cdTICO no handle_text_query:\n{error_details}")  # log interno completo
        # BUG 8 fix: n\u00e3o expor detalhes t\u00e9cnicos ao usu\u00e1rio
        await whatsapp_client.send_text(instance_id, target_jid, "Desculpe, ocorreu um erro interno. Por favor, tente novamente em alguns instantes.")

async def handle_commands(instance_id, user_id, user_name, command):
    if command == "/start":
        now = datetime.now()
        saudacao = "Bom dia" if now.hour < 12 else "Boa tarde" if now.hour < 18 else "Boa noite"
        msg = f"{saudacao}, {user_name}! Sou o Jota Agente Consultor. Pergunte algo sobre o condomínio Real Paris."
        await whatsapp_client.send_text(instance_id, user_id, msg)
    elif command == "/refresh":
        await whatsapp_client.send_text(instance_id, user_id, "Atualizando conhecimento... ⏳ Pode demorar alguns minutos.")
        loop = asyncio.get_event_loop()
        # BUG 3 fix: run_in_executor evita bloquear o event loop do FastAPI
        await loop.run_in_executor(None, lambda: build_brain(instance_id=instance_id, rebuild=False))
        invalidate_cache(instance_id)
        await whatsapp_client.send_text(instance_id, user_id, "✅ Atualização concluída!")
    elif command == "/rebuild":
        await whatsapp_client.send_text(instance_id, user_id, "Reindexando tudo... ⏳ Isso pode demorar bastante.")
        loop = asyncio.get_event_loop()
        # BUG 3 fix: run_in_executor evita bloquear o event loop do FastAPI
        await loop.run_in_executor(None, lambda: build_brain(instance_id=instance_id, rebuild=True))
        invalidate_cache(instance_id)
        await whatsapp_client.send_text(instance_id, user_id, "✅ Rebuild concluído!")

async def get_dashboard_html(instance_id: str):
    """
    Generates the HTML for the connection status dashboard.
    """
    from src.config import WPP_MANAGER_URL
    status = await whatsapp_client.get_connection_status(instance_id)
    panel_url = WPP_MANAGER_URL.rstrip("/")
    
    qr_html = ""
    status_text = ""
    status_color = "#667781"
    buttons_html = ""

    if status == "open":
        status_text = "Conectado"
        status_color = "#25D366"
        buttons_html = f"""
            <p>O JOTA Agente Consultor está operando normalmente com o seu número atual.</p>
            <div class="actions">
                <button onclick="window.close()" class="button continue">✅ Continuar Logado</button>
                <button onclick="confirmLogout()" class="button logout">🎥 Desconectar e Usar Novo Número</button>
                <a href="{panel_url}" target="_blank" class="button panel">⚙️ Abrir Painel WhatsApp</a>
            </div>
        """
    else:
        status_text = "Desconectado"
        status_color = "#ff3b30"
        connect_data = await whatsapp_client.get_connect_data(instance_id)
        if connect_data and "base64" in connect_data and connect_data["base64"]:
            qr_html = f'<img src="{connect_data["base64"]}" alt="QR Code" width="280" height="280">'
            buttons_html = f"""
                <p>O seu WhatsApp não está conectado. Escaneie o QR Code acima para vincular o JOTA ao seu número.</p>
                <div class="actions">
                    <a href="/" class="button run">🔄 Atualizar QR Code</a>
                    <a href="{panel_url}" target="_blank" class="button panel">⚙️ Gerenciar Instâncias</a>
                </div>
            """
        else:
            qr_html = f"<p>⏳ Gerando novo QR Code...<br>Se demorar, você pode tentar atualizar a página.</p>"
            buttons_html = f"""
                <div class="actions">
                    <a href="/" class="button run">Tentar Agora</a>
                    <a href="{panel_url}" target="_blank" class="button panel">⚙️ Abrir Painel</a>
                </div>
            """

    return f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Painel Agente Consultor</title>
        <meta charset="UTF-8">
        <style>
            body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 100vh; margin: 0; background-color: #f8f9fa; color: #41525d; }}
            .container {{ background: white; padding: 40px; border-radius: 16px; box-shadow: 0 10px 30px rgba(0,0,0,0.1); text-align: center; max-width: 550px; width: 95%; }}
            .status-badge {{ background: {status_color}; color: white; padding: 8px 20px; border-radius: 30px; font-weight: bold; font-size: 0.9em; margin-bottom: 25px; display: inline-block; transition: all 0.3s; }}
            h1 {{ margin: 0 0 10px 0; color: #1c1e21; font-size: 1.8em; }}
            img {{ margin: 20px 0; border: 12px solid white; box-shadow: 0 5px 15px rgba(0,0,0,0.1); border-radius: 8px; }}
            p {{ line-height: 1.6; color: #667781; font-size: 1.05em; }}
            .button {{ display: inline-block; padding: 12px 20px; border-radius: 10px; text-decoration: none; font-weight: 600; margin: 8px 4px; cursor: pointer; border: none; font-size: 0.95em; transition: all 0.2s; }}
            .button:hover {{ transform: translateY(-2px); box-shadow: 0 4px 12px rgba(0,0,0,0.15); filter: brightness(0.95); }}
            .run {{ background-color: #008069; color: white; }}
            .logout {{ background-color: #ea4335; color: white; }}
            .continue {{ background-color: #25D366; color: white; }}
            .panel {{ background-color: #556270; color: white; }}
            .actions {{ margin-top: 25px; display: flex; flex-wrap: wrap; justify-content: center; gap: 10px; }}
            .loading {{ display: none; margin-top: 20px; font-style: italic; color: #008069; }}
        </style>
        <script>
            function confirmLogout() {{
                if (confirm("Tem certeza que deseja desconectar o número atual? Você poderá vincular um NOVO número em seguida.")) {{
                    document.querySelector('.container').style.opacity = '0.5';
                    document.getElementById('loading-msg').style.display = 'block';
                    window.location.href = "/logout?instance_id={instance_id}";
                }}
            }}
            
            if ("{status}" !== "open") {{
                setTimeout(() => window.location.reload(), 12000);
            }}
        </script>
    </head>
    <body>
        <div class="container">
            <div class="status-badge">{status_text}</div>
            <h1>JOTA Agente Consultor</h1>
            {qr_html}
            {buttons_html}
            <div id="loading-msg" class="loading">Efetuando logout... Redirecionando para novo QR Code.</div>
        </div>
    </body>
    </html>
    """




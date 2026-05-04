const express = require('express');
const cors = require('cors');
const axios = require('axios');
const qrcode = require('qrcode');
const { default: makeWASocket, useMultiFileAuthState, DisconnectReason, downloadMediaMessage, Browsers, fetchLatestBaileysVersion } = require('@whiskeysockets/baileys');
const pino = require('pino');
const fs = require('fs');
const dotenv = require('dotenv');

// Carrega as variáveis de ambiente do projeto principal Python
dotenv.config({ path: '../.env' });
const WEBHOOK_TOKEN = process.env.WEBHOOK_TOKEN || '';

const app = express();
app.use(cors());
app.use(express.json({ limit: '50mb' }));

const sessions = {}; // instance -> { sock, status, qr, webhookUrl }

async function startSession(instance) {
    if (sessions[instance] && (sessions[instance].status === 'open' || sessions[instance].status === 'connecting')) return;

    if (!sessions[instance]) sessions[instance] = { webhookUrl: '' };
    sessions[instance].status = 'connecting'; // Marca como conectando IMEDIATAMENTE antes do await para evitar corrida!

    console.log(`[Baileys] Starting session for ${instance}`);
    // Usar uma pasta local por instância
    const sessionDir = `./sessions/${instance}`;
    if (!fs.existsSync('./sessions')) {
        fs.mkdirSync('./sessions');
    }

    const { state, saveCreds } = await useMultiFileAuthState(sessionDir);

    const { version, isLatest } = await fetchLatestBaileysVersion();
    console.log(`[Baileys] Usando versão do WA: ${version.join('.')}. isLatest: ${isLatest}`);

    const sock = makeWASocket({
        auth: state,
        logger: pino({ level: 'silent' }),
        printQRInTerminal: true,
        browser: Browsers.macOS('Desktop'),
        syncFullHistory: false,
        version: version
    });

    sessions[instance].sock = sock;
    sessions[instance].qr = null;

    sock.ev.on('creds.update', saveCreds);

    sock.ev.on('connection.update', async (update) => {
        const { connection, lastDisconnect, qr } = update;
        
        if (qr) {
            sessions[instance].qr = await qrcode.toDataURL(qr);
            sessions[instance].status = 'qr';
            console.log(`[Baileys] QR code gerado para ${instance}`);
        }

        if (connection === 'close') {
            const statusCode = lastDisconnect?.error?.output?.statusCode;
            const errorMsg = lastDisconnect?.error?.message || String(lastDisconnect?.error);
            const shouldReconnect = statusCode !== DisconnectReason.loggedOut;
            console.log(`[Baileys] Conexão fechada para ${instance}. Code: ${statusCode}, Error: ${errorMsg}. Reconnectar: ${shouldReconnect}`);
            
            if (shouldReconnect) {
                sessions[instance].status = 'reconnecting';
                setTimeout(() => startSession(instance), 3000);
            } else {
                sessions[instance].status = 'closed';
                sessions[instance].qr = null;
                try { fs.rmSync(sessionDir, { recursive: true, force: true }); } catch (e) {}
            }
        } else if (connection === 'open') {
            console.log(`[Baileys] Conexão ESTABELECIDA para ${instance}`);
            sessions[instance].status = 'open';
            sessions[instance].qr = null;
        }

        // Webhook (Evolution-like)
        sendWebhook(instance, { event: "connection.update", data: update });
    });

    sock.ev.on('messages.upsert', async (m) => {
        if (!m.messages || m.messages.length === 0) return;
        const msg = m.messages[0];
        if (msg.key.fromMe) return; // ignora proprias

        console.log(`[Baileys] Mensagem recebida de ${msg.key.remoteJid}: ${instance}`);

        const payload = {
            event: "messages.upsert",
            data: { message: msg, pushName: msg.pushName || "Usuario" }
        };
        sendWebhook(instance, payload);
    });
}

async function sendWebhookWithRetry(instance, url, payload, config, retries = 3) {
    for (let i = 0; i < retries; i++) {
        try {
            await axios.post(url, payload, config);
            return; // Success
        } catch (err) {
            console.error(`[Webhook | ${instance}] Erro ${err.response?.status || err.message} ao enviar para ${url}. Tentativa ${i + 1}/${retries}`);
            if (i < retries - 1) {
                await new Promise(resolve => setTimeout(resolve, 3000 * (i + 1))); // 3s, 6s...
            }
        }
    }
    console.error(`[Webhook | ${instance}] ❌ Falha definitiva no webhook (Perda de evento).`);
}

function sendWebhook(instance, payload) {
    let url = sessions[instance]?.webhookUrl;
    if (!url) {
        url = process.env.WEBHOOK_URL ? `${process.env.WEBHOOK_URL.replace(/\/$/, '')}/webhook/${instance}` : `http://localhost:5001/webhook/${instance}`;
    } else if (url.includes("{instance_id}")) {
        url = url.replace("{instance_id}", instance);
    }

    const config = { timeout: 10000 }; // 10s timeout por tentativa
    if (WEBHOOK_TOKEN) {
        config.headers = { 'X-JOTA-Token': WEBHOOK_TOKEN };
    }

    // Fire and forget, mas internamente tenta até 3 vezes (retry)
    sendWebhookWithRetry(instance, url, payload, config).catch(() => {});
}

// ============================================
// Evolution API Compatibility Routes
// ============================================

app.post('/webhook/set/:instance', (req, res) => {
    const { instance } = req.params;
    const { webhook } = req.body;
    if (!sessions[instance]) {
        sessions[instance] = { status: 'closed' };
    }
    sessions[instance].webhookUrl = webhook?.url || "";
    console.log(`[API] Set Webhook ${instance} -> ${sessions[instance].webhookUrl}`);
    res.json({ status: "success", webhookUrl: sessions[instance].webhookUrl });
});

app.get('/webhook/find/:instance', (req, res) => {
    const { instance } = req.params;
    res.json({ webhook: { url: sessions[instance]?.webhookUrl || "" } });
});

app.post('/message/sendText/:instance', async (req, res) => {
    const { instance } = req.params;
    const { number, text } = req.body;
    
    if (!sessions[instance] || sessions[instance].status !== 'open') {
        return res.status(400).json({ error: "Instancia nao conectada." });
    }
    
    const sock = sessions[instance].sock;
    const jid = number.includes('@') ? number : number + "@s.whatsapp.net";
    
    try {
        console.log(`[API] SendText ${instance} -> ${jid}`);
        const result = await sock.sendMessage(jid, { text });
        res.json(result);
    } catch (e) {
        console.error(`[API] SendText Error: ${e.message}`);
        res.status(500).json({ error: e.message });
    }
});

/* GET CONNECTION STATE */
app.get('/instance/connectionState/:instance', async (req, res) => {
    const { instance } = req.params;
    
    // Inicia a sessão sob demanda se não existir.
    if (!sessions[instance] || sessions[instance].status === 'closed') {
        await startSession(instance);
    }
    
    let user = null;
    if (sessions[instance] && sessions[instance].sock) {
        user = sessions[instance].sock.user || null;
    }

    res.json({ 
        instance: { state: sessions[instance]?.status || 'closed' },
        user: user
    });
});

/* GET QR CODE OR START */
app.get('/instance/connect/:instance', async (req, res) => {
    const { instance } = req.params;
    
    if (!sessions[instance] || sessions[instance].status === 'closed') {
        await startSession(instance);
    }
    
    if (sessions[instance]?.status === 'open') {
        res.json({ base64: null, status: 'open' });
    } else {
        res.json({ base64: sessions[instance]?.qr, status: sessions[instance]?.status });
    }
});

/* LOGOUT */
app.post('/instance/logout/:instance', async (req, res) => {
    const { instance } = req.params;
    if (sessions[instance] && sessions[instance].sock) {
        sessions[instance].sock.logout();
        sessions[instance].status = 'closed';
        sessions[instance].qr = null;
    }
    res.json({ status: "logged_out" });
});

/* DOWNLOAD MEDIA */
app.post('/chat/getBase64FromMediaMessage/:instance', async (req, res) => {
    const { instance } = req.params;
    const { message } = req.body;
    const sock = sessions[instance]?.sock;

    if (!sock) {
        return res.status(400).json({ error: "Instance not open" });
    }

    try {
        const msgObject = message.message || message; // sometimes it is wrapped
        const buffer = await downloadMediaMessage({ key: message.key, message: msgObject }, 'buffer', {}, { 
            logger: pino({ level: 'silent' }),
            reuploadRequest: sock.updateMediaMessage
        });
        const base64 = buffer.toString('base64');
        res.json({ base64 });
    } catch (err) {
        console.error(`[API] MediaDownload Erro: ${err.message}`);
        res.status(500).json({ error: err.message });
    }
});

const PORT = process.env.PORT || 8080;
app.listen(PORT, () => {
    console.log(`🚀 [WPP-Manager] Serviço Node-Baileys rodando na porta ${PORT}`);
    console.log(`Pronto para emular a Evolution API para Python!`);
});

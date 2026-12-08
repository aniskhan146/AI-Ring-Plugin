/* AI Ring <-> PARADOX-AI Portable Host Bridge
 *  - Zero hardcoded user/machine paths (resolves relative to PARADOX root & plugin dir)
 *  - Self-heals mcp_config.json and supervises airing_mcp_server.py
 *  - Bridges phone calls, text messages, voice notes, and images into PARADOX's own liveService
 *  - Enforces strict modality matching (phone texts stay silent on PC; PC mic restores PC voice)
 */
const fs = require('fs');
const os = require('os');
const path = require('path');
const net = require('net');

const PARADOX_ROOT = process.env.PARADOX_ROOT || path.resolve(__dirname, '..', '..', '..');
const SERVER_SCRIPT = process.env.AIRING_SERVER_SCRIPT || path.resolve(__dirname, '..', '..', 'mcp-server', 'airing_mcp_server.py');
const HUB_PORT = Number(process.env.AIRING_BRIDGE_PORT || 47811);
const SERVER_NAME = 'ai-ring';
const SERVER_CFG = { command: 'python', args: [SERVER_SCRIPT] };

function loadParadoxModule(relPath) {
    try { return require(path.join(PARADOX_ROOT, relPath)); } catch (_) { return null; }
}

const mcpManager = loadParadoxModule('src/main/mcp/mcpManager');
function getLive() { return loadParadoxModule('src/main/liveService'); }

/* ---------------- MCP server lifecycle ---------------- */
async function ensureServer() {
    if (!mcpManager) throw new Error('PARADOX mcpManager not found — check PARADOX_ROOT.');
    try {
        if (mcpManager.configFile && fs.existsSync(mcpManager.configFile)) {
            const data = JSON.parse(fs.readFileSync(mcpManager.configFile, 'utf8'));
            data.mcpServers = data.mcpServers || {};
            if (!data.mcpServers[SERVER_NAME]) {
                data.mcpServers[SERVER_NAME] = SERVER_CFG;
                fs.writeFileSync(mcpManager.configFile, JSON.stringify(data, null, 2), 'utf8');
            }
        }
    } catch (_) {}
    const entry = mcpManager.servers && mcpManager.servers.get(SERVER_NAME);
    if (!entry || entry.status !== 'connected') {
        await mcpManager.startServer(SERVER_NAME, SERVER_CFG);
    }
}

/* ---------------- State ---------------- */
let sock = null;
let buf = '';
let callActive = false;
let rec = null;
let phoneReply = null;
const pendingMessages = [];

async function invokeAiRing(toolName, args = {}) {
    if (phoneReply && ['send_message', 'send_card', 'send_image', 'send_voice'].includes(toolName)) {
        phoneReply.toolCalled = true;
        clearTimeout(phoneReply.timer);
        phoneReply.timer = setTimeout(() => { phoneReply = null; }, 6000);
    }
    await ensureServer();
    return await mcpManager.callTool(SERVER_NAME, toolName, args || {});
}

function hubSend(obj) {
    if (sock && !sock.destroyed) {
        try { sock.write(JSON.stringify(obj) + '\n'); } catch (_) {}
    }
}

let patched = false;
let origSendRealtimeAudio = null;
function patchLiveService() {
    const live = getLive();
    if (!live || patched || typeof live.sendToRenderer !== 'function') return !!patched;
    const orig = live.sendToRenderer.bind(live);
    live.sendToRenderer = (channel, data) => {
        try {
            if (channel === 'live:inputTranscription' && !callActive && phoneReply) {
                clearTimeout(phoneReply.timer);
                phoneReply = null;
            }
            if (channel === 'live:audioChunk') {
                if (callActive) { hubSend({ type: 'audio_out', data }); return; }
                if (phoneReply) return;
                if (rec) rec.chunks.push(Buffer.from(data, 'base64'));
            } else if (channel === 'live:transcription' && phoneReply && data && data.role === 'ai' && data.text) {
                phoneReply.text = String(data.text).trim();
            } else if (channel === 'live:interrupted' && callActive) {
                hubSend({ type: 'interrupt' });
            } else if (channel === 'live:turnComplete') {
                if (rec && rec.chunks.length) finishRecording();
                if (phoneReply) {
                    const pr = phoneReply;
                    if (!pr.toolCalled && pr.text) {
                        phoneReply = null;
                        clearTimeout(pr.timer);
                        invokeAiRing('send_message', { message: pr.text }).catch(() => {});
                    } else if (pr.toolCalled) {
                        phoneReply = null;
                        clearTimeout(pr.timer);
                    }
                }
            }
        } catch (_) {}
        return orig(channel, data);
    };
    if (typeof live.sendRealtimeAudio === 'function') {
        origSendRealtimeAudio = live.sendRealtimeAudio.bind(live);
        live.sendRealtimeAudio = (b64) => (callActive ? false : origSendRealtimeAudio(b64));
    }
    patched = true;
    return true;
}

function deliverPhoneText(live, msg) {
    try { if (live.isSleeping) live.setSleepMode(false, 'AI Ring message'); } catch (_) {}
    const isVoice = msg.msg_type === 'voice';
    const tag = isVoice ? 'AI RING PHONE VOICE NOTE' : 'AI RING PHONE TEXT';
    const rule = isVoice
        ? 'Reply on Boss\'s phone via airing_send_voice(text="...") and/or airing_send_message. Do NOT reply only on the PC.'
        : 'Reply ONLY on Boss\'s phone via airing_send_message right now. Do NOT narrate on the PC speaker.';
    const body = msg.text || (isVoice ? '(Voice note received from phone)' : '');
    const directive = `[${tag} from ${msg.from_name}]: "${body}"\n${rule}`;
    if (phoneReply) clearTimeout(phoneReply.timer);
    phoneReply = { toolCalled: false, text: '', timer: setTimeout(() => { phoneReply = null; }, 25000) };
    const ok = msg.image_base64
        ? live.sendDirective({ text: directive, imageBase64: msg.image_base64, mimeType: msg.mime_type || 'image/jpeg' })
        : live.sendTextDirective(directive);
    if (!ok) { clearTimeout(phoneReply.timer); phoneReply = null; }
    return ok;
}

function flushPendingMessages() {
    if (!pendingMessages.length) return;
    const live = getLive();
    if (!live || !live.isConnected || !live.session) return;
    while (pendingMessages.length) {
        if (deliverPhoneText(live, pendingMessages[0])) pendingMessages.shift();
        else break;
    }
}

function handleHubMessage(msg) {
    const live = getLive();
    if (!live) return;
    switch (msg.type) {
        case 'call_start': {
            callActive = true;
            try { if (live.isSleeping) live.setSleepMode(false, 'AI Ring call'); } catch (_) {}
            const g = msg.greeting ? ` Context: ${msg.greeting}` : '';
            live.sendTextDirective(`[AI RING PHONE CALL CONNECTED] Live phone call active. Speak naturally; if asked to hang up, call airing_hangup_call — NEVER stop_session or shutdown.${g}`);
            break;
        }
        case 'audio_in':
            if (callActive) {
                if (origSendRealtimeAudio) origSendRealtimeAudio(msg.data);
                else live.sendRealtimeAudio(msg.data);
            }
            break;
        case 'call_end':
            callActive = false;
            break;
        case 'text_in':
            if (!deliverPhoneText(live, msg)) {
                pendingMessages.push(msg);
                if (pendingMessages.length > 10) pendingMessages.shift();
            }
            break;
    }
}

function connectHub() {
    if (sock && !sock.destroyed) return;
    const s = net.createConnection({ host: '127.0.0.1', port: HUB_PORT });
    s.setEncoding('utf8');
    s.on('connect', () => { sock = s; buf = ''; });
    s.on('data', (d) => {
        buf += d;
        const lines = buf.split('\n');
        buf = lines.pop();
        for (const l of lines) {
            if (!l.trim()) continue;
            try { handleHubMessage(JSON.parse(l)); } catch (_) {}
        }
    });
    s.on('error', () => {});
    s.on('close', () => { if (sock === s) sock = null; callActive = false; });
}

async function supervise() {
    try {
        patchLiveService();
        if (!sock || sock.destroyed) {
            await ensureServer().catch(() => {});
            connectHub();
        }
        flushPendingMessages();
    } catch (_) {}
}

if (!global.__airingBridgeStarted) {
    global.__airingBridgeStarted = true;
    setTimeout(() => { supervise(); setInterval(supervise, 2000); }, 2000);
}

/* ---------------- Voice notes in host agent's own voice ---------------- */
function pcmToWav(pcm, rate) {
    const h = Buffer.alloc(44);
    h.write('RIFF', 0); h.writeUInt32LE(36 + pcm.length, 4); h.write('WAVE', 8);
    h.write('fmt ', 12); h.writeUInt32LE(16, 16); h.writeUInt16LE(1, 20); h.writeUInt16LE(1, 22);
    h.writeUInt32LE(rate, 24); h.writeUInt32LE(rate * 2, 28); h.writeUInt16LE(2, 32); h.writeUInt16LE(16, 34);
    h.write('data', 36); h.writeUInt32LE(pcm.length, 40);
    return Buffer.concat([h, pcm]);
}

function finishRecording() {
    const r = rec; rec = null;
    if (!r) return;
    clearTimeout(r.timer);
    r.resolve(Buffer.concat(r.chunks));
}

async function recordVoiceNote(text, target) {
    const live = getLive();
    if (!live || !patchLiveService()) throw new Error('Host live session not ready');
    if (rec) throw new Error('Another voice note is already recording');
    await new Promise(r => setTimeout(r, 2500));
    const pcm24 = await new Promise((resolve) => {
        rec = { chunks: [], resolve, timer: setTimeout(() => finishRecording(), 25000) };
        live.sendTextDirective(`[VOICE NOTE RECORDING] Speak ONLY the following voice note aloud now, naturally, with no extra words:\n${text}`);
    });
    if (!pcm24.length) throw new Error('No audio captured from host');
    const samples = Math.floor(pcm24.length / 2);
    const outCount = Math.min(Math.floor(samples / 2), 12000 * 25);
    const pcm12 = Buffer.alloc(outCount * 2);
    for (let i = 0; i < outCount; i++) pcm12.writeInt16LE(pcm24.readInt16LE(i * 4), i * 2);
    const file = path.join(os.tmpdir(), `airing_voice_${Date.now()}.wav`);
    fs.writeFileSync(file, pcmToWav(pcm12, 12000));
    return await invokeAiRing('send_voice', { audio_source: file, duration_sec: outCount / 12000, caption: text.slice(0, 200), target });
}

module.exports = { invokeAiRing, recordVoiceNote, ensureServer };

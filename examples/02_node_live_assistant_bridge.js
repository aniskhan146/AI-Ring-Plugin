/**
 * Example 02 — Plug AI Ring into ANY Live Native Voice AI Assistant (Node.js / Electron)
 *
 * This minimal reference shows how ANY live voice AI assistant (Gemini Live, OpenAI Realtime,
 * custom Electron/Node voice assistant, etc.) connects to `airing_mcp_server.py` over the
 * local TCP JSON-Lines bridge (`127.0.0.1:47811`) so the phone shares your assistant's OWN
 * running live session (same memory, same voice, same tools — zero duplicate AI sessions!).
 *
 * Protocol (newline-delimited JSON on 127.0.0.1:47811):
 *   MCP Server -> Your Assistant:
 *     { "type": "call_start", "greeting": "..." }
 *     { "type": "audio_in",   "data": "<base64 16kHz mono int16 PCM from phone mic>" }
 *     { "type": "call_end" }
 *     { "type": "text_in",    "from_name": "Anis", "msg_type": "text|voice|image",
 *                             "text": "...", "image_base64"?: "...", "mime_type"?: "..." }
 *
 *   Your Assistant -> MCP Server:
 *     { "type": "audio_out",  "data": "<base64 24kHz mono int16 PCM to phone speaker>" }
 *     { "type": "interrupt" }  // clears phone playback buffer immediately on barge-in
 */

const net = require('net');

const HUB_HOST = '127.0.0.1';
const HUB_PORT = Number(process.env.AIRING_BRIDGE_PORT || 47811);

/**
 * Connect your live voice assistant to the AI Ring TCP hub.
 * Pass your assistant's hooks in `hooks`.
 */
function connectAiRingBridge(hooks) {
    let socket = null;
    let buffer = '';
    let callActive = false;

    function sendToHub(obj) {
        if (socket && !socket.destroyed) {
            socket.write(JSON.stringify(obj) + '\n');
        }
    }

    function connect() {
        socket = net.createConnection({ host: HUB_HOST, port: HUB_PORT });
        socket.setEncoding('utf8');

        socket.on('connect', () => {
            buffer = '';
            console.log('[AI-Ring] Connected to local bridge hub on', `${HUB_HOST}:${HUB_PORT}`);
        });

        socket.on('data', (chunk) => {
            buffer += chunk;
            const lines = buffer.split('\n');
            buffer = lines.pop();
            for (const line of lines) {
                if (!line.trim()) continue;
                try {
                    const msg = JSON.parse(line);
                    if (msg.type === 'call_start') {
                        callActive = true;
                        hooks.onCallStart?.(msg.greeting || '');
                    } else if (msg.type === 'audio_in' && callActive) {
                        // Base64 16kHz mono int16 PCM -> feed into your live model's audio input
                        hooks.onPhoneMicAudio?.(msg.data);
                    } else if (msg.type === 'call_end') {
                        callActive = false;
                        hooks.onCallEnd?.();
                    } else if (msg.type === 'text_in') {
                        // Real-time text, transcribed voice note, or image from the Android phone
                        hooks.onPhoneMessage?.(msg);
                    }
                } catch (err) {
                    console.warn('[AI-Ring] Parse error:', err.message);
                }
            }
        });

        socket.on('error', () => {});
        socket.on('close', () => {
            callActive = false;
            setTimeout(connect, 2000); // auto-reconnect
        });
    }

    connect();

    return {
        /** Call this whenever your live model emits 24kHz mono int16 PCM audio (base64). */
        sendAssistantAudioToPhone(base64Pcm24k) {
            if (callActive) sendToHub({ type: 'audio_out', data: base64Pcm24k });
        },
        /** Call this when your live model detects user barge-in / interruption. */
        notifyPhoneInterrupt() {
            if (callActive) sendToHub({ type: 'interrupt' });
        },
        isCallActive: () => callActive,
    };
}

// --- Demo Usage (run directly to watch live events) ---
if (require.main === module) {
    const bridge = connectAiRingBridge({
        onCallStart: (greeting) => console.log('CALL STARTED:', greeting),
        onPhoneMicAudio: (b64) => console.log('PHONE MIC FRAME bytes:', Buffer.from(b64, 'base64').length),
        onCallEnd: () => console.log('CALL ENDED'),
        onPhoneMessage: (msg) => console.log('PHONE MESSAGE:', msg.msg_type, msg.from_name, '->', msg.text),
    });
    console.log('Bridge listener running. Call bridge.sendAssistantAudioToPhone(b64) during calls.', Boolean(bridge));
}

module.exports = { connectAiRingBridge };

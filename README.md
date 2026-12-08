# AI Ring Plugin — Universal Calling & Real-Time Messaging Plugin for ANY AI Agent

> **100% Free Forever (Firebase Spark Plan + P2P WebRTC).** Zero Twilio. Zero Cloud Functions. Zero Server Hosting Cost.

Drop **AI Ring Plugin** into **any AI agent** — **PARADOX-AI, custom Electron/Node live voice assistants, Claude Desktop, Antigravity, Cursor, Gemini CLI, OpenClaw, or Python agents** — to give your AI instant **two-way live P2P WebRTC phone calls** and **real-time multimodal messaging** (text, structured AI cards, images, and playable voice notes) with your [AI Ring Android App](https://github.com/aniskhan146/AI-Ring).

---

## Architecture (Dual-Mode Auto-Detect)

```mermaid
flowchart LR
    subgraph Agents["Any AI Agent"]
        V["Live Voice AI Assistant (Host-Bridge Mode)"]
        M["Claude / Cursor / Antigravity (MCP Mode)"]
        P["Custom Python Agent (SDK Mode)"]
    end

    subgraph Plugin["AI Ring Plugin (Local)"]
        MCP["mcp-server/airing_mcp_server.py (6 MCP Tools)"]
        SDK["sdk/aicall_sdk.py (WebRTC + Firestore)"]
        HUB["TCP JSON-Lines Hub (127.0.0.1:47811)"]
    end

    subgraph Cloud["Firebase Spark (100% Free)"]
        FS["Cloud Firestore (Signaling + Real-Time Chat)"]
    end

    subgraph Phone["Android Phone"]
        APP["AI Ring App"]
    end

    V <--> HUB <--> MCP
    M <--> MCP
    P <--> SDK
    MCP <--> SDK
    SDK <--> FS
    FS <--> APP
    SDK <-. "P2P WebRTC Audio (Google STUN)" .-> APP
```

| Mode | Best For | Setup Required |
| :--- | :--- | :--- |
| **Ecosystem Relay Mode (v3.0.0 — Zero Hassle!)** | **Any public end-user** on Antigravity, Claude Code, Codex, Cursor, OpenClaw | **1 Token Only (`AIRING_TOKEN` + `AIRING_GATEWAY_URL`)** — ZERO Firebase setup and ZERO `serviceAccountKey.json` on the user's PC! Connects to your hosted `gateway/relay_server.py`. |
| **Host-Bridge Mode** | Live native voice assistants (PARADOX-AI, Electron/Node realtime voice apps) | Connects to `127.0.0.1:47811` and pipes phone audio, text messages, transcribed voice notes, and images **directly into your assistant's OWN live session** (zero duplicate Gemini session!). |
| **Standalone Direct Firebase Mode** | Self-hosters & power users | Direct Firebase Admin SDK (`serviceAccountKey.json`) + built-in Gemini Live WebRTC voice calls. |
| **Direct Python SDK** | Custom Python bots & scripts | Import `AIRingAgent` directly from `sdk/aicall_sdk.py`. |

### Zero-Config End-User Setup (Ecosystem Relay Mode)
Once you host `gateway/relay_server.py` (see [gateway/README.md](gateway/README.md) — runs on Docker, Render, Railway, Fly.io, or your own server), **any user** only needs to sign in on the AI Ring Android app, copy their personal `airing_...` token, and drop [plugins/universal/configs/zero_config_end_user_mcp.json](plugins/universal/configs/zero_config_end_user_mcp.json) into their AI agent:

```json
{
  "mcpServers": {
    "ai-ring": {
      "command": "python",
      "args": ["/PATH/TO/AI-Ring-Plugin/mcp-server/airing_mcp_server.py"],
      "env": {
        "PYTHONUTF8": "1",
        "AIRING_GATEWAY_URL": "https://your-ai-ring-relay.example.com",
        "AIRING_TOKEN": "airing_your_personal_token_from_app"
      }
    }
  }
}
```
Every request is strictly scoped to that token owner's UID — zero cross-user access and zero backend setup for end-users!

---

## Repository Structure

```text
AI-Ring-Plugin/
├── install.ps1                          # Windows 1-command installer & wizard
├── install.sh                           # macOS / Linux 1-command installer
├── mcp-server/
│   └── airing_mcp_server.py             # Universal stdio MCP server (6 tools + real-time listeners)
├── sdk/
│   ├── aicall_sdk.py                    # Core P2P WebRTC + Firestore messaging SDK
│   ├── requirements.txt                 # Python dependencies
│   └── .env.example                     # Environment template (zero secrets)
├── plugins/
│   ├── universal/                       # Standard SKILL.md + plugin.json + mcp_config.example.json
│   └── paradox-ai/                      # Drop-in PARADOX-AI / Electron bridge + 6 custom tools
├── examples/
│   ├── 01_standalone_python_agent.py    # Runnable Python agent example
│   ├── 02_node_live_assistant_bridge.js # Minimal Node.js/Electron live voice bridge template
│   └── 03_mcp_client_smoke_test.js      # 1-command self-test to verify any installation
├── firebase/
│   ├── firestore.rules                  # Production Spark-plan security rules
│   ├── firestore.indexes.json           # Composite indexes
│   ├── firebase.json
│   └── .firebaserc.example
└── docs/
    ├── FIREBASE_SETUP.md                # 2-minute free Firebase Spark setup
    └── CONNECT_ANY_AGENT.md             # Agent-by-agent integration recipes
```

---

## 3-Step Quickstart (Plug into ANY Project in 2 Minutes)

### Step 1: Clone & Install Dependencies
```powershell
git clone https://github.com/aniskhan146/AI-Ring-Plugin.git
cd AI-Ring-Plugin
.\install.ps1          # Windows
# ./install.sh         # macOS / Linux
```

### Step 2: Add Your Free Firebase Spark Key
1. Follow [docs/FIREBASE_SETUP.md](docs/FIREBASE_SETUP.md) to deploy `firebase/firestore.rules` + `firebase/firestore.indexes.json` on a free Firebase Spark project.
2. Place your downloaded `serviceAccountKey.json` in the `AI-Ring-Plugin/` folder (strictly gitignored — never committed!).
3. Verify `.env` has your `AIRING_TARGET_HANDLE=@your_handle` and `GEMINI_API_KEY`.

### Step 3: Run the 1-Command Self-Test
```bash
node examples/03_mcp_client_smoke_test.js
# Or also deliver a live test message to your phone:
node examples/03_mcp_client_smoke_test.js --send-test-message
```

---

## All 10 Capability-Aware MCP Tools (v2.2.0)

AI Ring automatically adapts to whether your agent is a **live voice assistant** or a **text/coding MCP agent** (**Antigravity, Claude Code, Codex, Cursor, Gemini CLI**):

| Tool Name | Parameters | Description |
| :--- | :--- | :--- |
| `get_capabilities` | *(none)* | Reports active mode (`host_bridge` vs `standalone_mcp`), live-call availability, and unread phone messages. |
| `send_message` | `message`, `target?` | Send a real-time UTF-8 text message (full Bengali/Banglish/Unicode support). |
| `send_card` | `title`, `body`, `target?` | Send a structured AI Output Card for summaries, diffs, code, or reports. |
| `send_image` | `image_source`, `caption?`, `target?` | Send a local image path (auto base64 inline for Spark plan) or `https://` URL. |
| `send_voice` | `audio_source`, `duration_sec?`, `caption?`, `target?` | Send a playable voice note (`.wav`/`.m4a`/`.mp3`/`.ogg` or `https://` URL). |
| `send_file` | `file_path`, `caption?`, `target?` | **Smart File Sharing:** routes images → `send_image`, audio → `send_voice`, code/markdown/JSON/logs → formatted AI Card. |
| `get_messages` | `limit?`, `unread_only?`, `target?` | Read recent/unread phone messages (includes transcribed voice notes + local `saved_path` for received photos!). |
| `wait_for_reply` | `prompt_message?`, `timeout_sec?`, `target?` | **2-Way Phone Chat for Coding Agents:** sends an optional prompt to your phone and waits in real time for your reply (text, voice note, or photo). |
| `call_phone` | `greeting?`, `target?` | Ring the user's phone for a live P2P WebRTC call (gracefully falls back to an urgent AI Card if the agent has no voice engine/key). |
| `hangup_call` | `delay_sec?` | Hang up **only** the active phone call without stopping the host agent session. |

Ready-to-drop configs for **Antigravity, Claude Code, OpenAI Codex (`config.toml`), and Cursor** are included in `plugins/universal/configs/` and [docs/CONNECT_ANY_AGENT.md](docs/CONNECT_ANY_AGENT.md).

---

## Plugging Into Your Own Live Native Voice Assistant

### Option A: Standard MCP Agents (Claude, Cursor, Antigravity, Gemini CLI)
Add to your agent's `mcp_config.json`:
```json
{
  "mcpServers": {
    "ai-ring": {
      "command": "python",
      "args": ["/ABSOLUTE/PATH/TO/AI-Ring-Plugin/mcp-server/airing_mcp_server.py"],
      "env": {
        "PYTHONUTF8": "1",
        "AIRING_ENV_FILE": "/ABSOLUTE/PATH/TO/AI-Ring-Plugin/.env"
      }
    }
  }
}
```
Optionally drop `plugins/universal/SKILL.md` into your agent's skills directory.

### Option B: Live Native Voice Assistant (Electron / Node.js Host-Bridge)
Use [examples/02_node_live_assistant_bridge.js](examples/02_node_live_assistant_bridge.js) (or the full PARADOX-AI adapter in `plugins/paradox-ai/bridge.js`) to connect to `127.0.0.1:47811`:

```js
const { connectAiRingBridge } = require('./examples/02_node_live_assistant_bridge');

const bridge = connectAiRingBridge({
  onCallStart: (greeting) => myLiveSession.sendText(`[PHONE CALL CONNECTED] ${greeting}`),
  onPhoneMicAudio: (pcm16kBase64) => myLiveSession.sendRealtimeAudio(pcm16kBase64),
  onCallEnd: () => console.log('Phone call ended — host session stays alive!'),
  onPhoneMessage: (msg) => {
    // msg = { from_name, msg_type: 'text'|'voice'|'image', text, image_base64? }
    myLiveSession.sendText(`[PHONE ${msg.msg_type.toUpperCase()} from ${msg.from_name}]: ${msg.text}`);
  },
});

// Pipe your assistant's 24kHz PCM audio chunks back to the phone speaker:
myLiveSession.on('audioChunk', (pcm24kBase64) => bridge.sendAssistantAudioToPhone(pcm24kBase64));
myLiveSession.on('interrupted', () => bridge.notifyPhoneInterrupt());
```

### Option C: PARADOX-AI (1-Command Native Install)
```powershell
.\install.ps1 -ParadoxRoot "D:\PARADOX-AI"
```

### Option D: Custom Python Agent
Run or adapt [examples/01_standalone_python_agent.py](examples/01_standalone_python_agent.py).

---

## Strict Modality-Matching Best Practices
When writing your host assistant's system prompt, enforce 4-channel modality matching:
1. **Phone Text Message** → Reply on the phone via `send_message` / `send_card` (mute PC speaker for that turn).
2. **Phone Voice Note** → Incoming voice notes are auto-transcribed via Gemini Flash; reply on the phone via `send_voice` / `send_message`.
3. **Live Phone Call** → Mute PC mic & speaker during the call to eliminate echo; call `hangup_call` to end **only** the phone call (never stop the host session).
4. **PC Microphone** → Immediately restore desktop voice playback when the user speaks on the PC mic.

---

## Security & Privacy
- `.gitignore` strictly blocks `.env`, `serviceAccountKey.json`, `google-services.json`, `.firebaserc`, and `*.key`.
- All WebRTC media flows **peer-to-peer** directly between your machine and your phone using Google STUN.

## License
MIT © 2026 Anis Khan

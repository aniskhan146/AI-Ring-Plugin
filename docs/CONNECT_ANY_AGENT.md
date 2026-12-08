# Connect AI Ring to ANY AI Agent (Antigravity, Claude Code, Codex, Cursor, PARADOX-AI)

AI Ring v2.2.0 automatically adapts to each agent's capabilities:
- **No live voice engine (Antigravity, Claude Code, Codex, Cursor):** Full 2-way phone chat (`send_message`, `get_messages`, `wait_for_reply`), rich AI cards (`send_card`), and smart file/image/audio sharing (`send_file`, `send_image`, `send_voice`). Incoming phone photos are saved locally (`~/.airing/downloads/`) and returned as `saved_path` so your coding agent can inspect them directly!
- **Live voice assistants (PARADOX-AI & custom Electron/Node voice apps):** Bridges P2P WebRTC calls directly into the host's own live session.

---

## 1. Antigravity
Add `plugins/universal/configs/antigravity_mcp.json` to `~/.gemini/antigravity/mcp_config.json` and copy `plugins/universal/SKILL.md` into your skills folder.

## 2. Claude Code
Add `plugins/universal/configs/claude_code_mcp.json` via:
```bash
claude mcp add ai-ring -- python /ABSOLUTE/PATH/TO/AI-Ring-Plugin/mcp-server/airing_mcp_server.py
```

## 3. OpenAI Codex CLI
Append `plugins/universal/configs/codex_config.toml` into `~/.codex/config.toml`:
```toml
[mcp_servers.ai_ring]
command = "python"
args = ["/ABSOLUTE/PATH/TO/AI-Ring-Plugin/mcp-server/airing_mcp_server.py"]

[mcp_servers.ai_ring.env]
PYTHONUTF8 = "1"
AIRING_ENV_FILE = "/ABSOLUTE/PATH/TO/AI-Ring-Plugin/.env"
```

## 4. Cursor
Add `plugins/universal/configs/cursor_mcp.json` into `~/.cursor/mcp.json` (or `.cursor/mcp.json` in your project).

## 5. PARADOX-AI (Native Host-Bridge Mode)
Run the installer with `-ParadoxRoot`:
```powershell
.\install.ps1 -ParadoxRoot "D:\PARADOX-AI"
```
This installs the portable `bridge.js` and all 6 `airing_*.js` custom tools so phone calls share PARADOX's *own* live voice session (with barge-in, PC echo muting, and `airing_hangup_call`).

## 3. Custom Python Agents (Direct SDK)
```python
import asyncio
from sdk.aicall_sdk import AIRingAgent

agent = AIRingAgent(
    service_account_path="./serviceAccountKey.json",
    agent_uid="agent_custom",
    display_name="My Custom Agent",
    user_handle="my_custom_ai",
    gemini_api_key="YOUR_GEMINI_KEY",
    database_id="(default)",
)
agent.register_agent_profile()
uid, name = agent.resolve_user("@anis")
agent.send_text(uid, "Hello from my custom Python agent!")
asyncio.run(agent.call_user("@anis", greeting="Say hello!"))
```

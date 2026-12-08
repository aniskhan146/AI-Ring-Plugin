# Connect AI Ring to ANY AI Agent

## 1. Claude Desktop / Cursor / Antigravity / Gemini CLI (Universal MCP)
Add the `ai-ring` server to your agent's `mcp_config.json`:

```json
{
  "mcpServers": {
    "ai-ring": {
      "command": "python",
      "args": ["/ABSOLUTE/PATH/TO/ai-ring-plugin/mcp-server/airing_mcp_server.py"],
      "env": {
        "PYTHONUTF8": "1",
        "AIRING_ENV_FILE": "/ABSOLUTE/PATH/TO/ai-ring-plugin/.env"
      }
    }
  }
}
```

Optionally copy `plugins/universal/SKILL.md` into your agent's `.agents/skills/ai-ring/SKILL.md` folder so the agent knows all 6 tools and modality-matching rules automatically.

## 2. PARADOX-AI (Native Host-Bridge Mode)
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

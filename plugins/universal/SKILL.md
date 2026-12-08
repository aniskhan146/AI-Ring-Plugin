---
name: ai-ring
description: Capability-aware MCP bridge for Antigravity, Claude Code, Codex, Cursor, PARADOX-AI, and custom agents to chat two-way, share files/images/voice notes/cards, and place live WebRTC calls with the user's AI Ring Android app.
---

# AI Ring — Universal Capability-Aware MCP Skill (v2.2.0)

AI Ring adapts automatically to your agent's capabilities:
- **Coding / Text MCP Agents (Antigravity, Claude Code, Codex, Cursor):** Use real-time 2-way messaging (`send_message`, `send_card`, `get_messages`, `wait_for_reply`) and smart file/media sharing (`send_file`, `send_image`, `send_voice`). Incoming phone images are saved locally (`saved_path`) so you can inspect them directly!
- **Live Voice Agents (PARADOX-AI, custom voice assistants):** Bridge P2P WebRTC calls directly into your own live session (`call_phone`, `hangup_call`).

## All 10 MCP Tools
1. **`get_capabilities()`** — Check active mode (`host_bridge` vs `standalone_mcp`), live-call support, and unread phone messages.
2. **`send_message(message, target?)`** — Send a real-time UTF-8 text message.
3. **`send_card(title, body, target?)`** — Send a structured AI Output Card (summaries, diffs, reports).
4. **`send_image(image_source, caption?, target?)`** — Send a local image or `https://` URL with preview.
5. **`send_voice(audio_source, duration_sec?, caption?, target?)`** — Send a playable voice note.
6. **`send_file(file_path, caption?, target?)`** — Smart file router: images → `send_image`, audio → `send_voice`, code/markdown/JSON/text/logs → formatted `send_card`.
7. **`get_messages(limit?, unread_only?, target?)`** — Read recent or unread messages from the user's phone (including auto-transcribed voice notes and local `saved_path` for images).
8. **`wait_for_reply(prompt_message?, timeout_sec?, target?)`** — Send an optional prompt to the user's phone and wait in real time until they reply (text, voice note, or photo). Ideal for human-in-the-loop approvals!
9. **`call_phone(greeting?, target?)`** — Ring the user's phone for a live WebRTC call (gracefully falls back to an urgent AI Card on text-only setups).
10. **`hangup_call(delay_sec?)`** — Hang up ONLY the active phone call without stopping the host agent.

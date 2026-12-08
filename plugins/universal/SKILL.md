---
name: ai-ring
description: Send real-time text messages, structured AI output cards, image previews, playable voice notes, and place or hang up 100% free P2P WebRTC live voice calls on the user's AI Ring Android app.
---

# AI Ring — Universal Calling & Rich Messaging Skill

Use the `ai-ring` MCP server tools to communicate directly with the user's Android phone via the **AI Ring** app (100% free Firebase Spark + P2P WebRTC).

## Available MCP Tools
- **`send_message(message, target?)`**: Send a real-time text message.
- **`send_card(title, body, target?)`**: Send a structured AI output card for summaries, reports, or task results.
- **`send_image(image_source, caption?, target?)`**: Send a local image path or `https://` image URL with preview.
- **`send_voice(audio_source, duration_sec?, caption?, target?)`**: Send a playable voice note (`.wav`/`.m4a`/`.mp3`/`.ogg` or `https://` URL).
- **`call_phone(greeting?, target?)`**: Ring the user's Android phone and start a live two-way P2P WebRTC voice call.
- **`hangup_call(delay_sec?)`**: Hang up ONLY the active AI Ring phone call without stopping the host agent.

## Strict Modality-Matching Rules
1. **Phone Text Message**: Reply back on the phone using `send_message` (or `send_card`).
2. **Phone Voice Note**: Reply back on the phone using `send_voice` and/or `send_message`.
3. **Live Phone Call**: Talk directly over the call; call `hangup_call` when the user says to hang up.
4. **Desktop Mic / Chat**: Reply normally on the desktop interface.

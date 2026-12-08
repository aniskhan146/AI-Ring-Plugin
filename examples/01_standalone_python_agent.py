"""
Example 01 — Standalone Python AI Agent using AI Ring SDK

Run this script directly after configuring `.env` and `serviceAccountKey.json`
to send text, cards, images, voice notes, or place a live WebRTC voice call!

Usage:
    python examples/01_standalone_python_agent.py
"""

import asyncio
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "sdk"))

from dotenv import load_dotenv  # noqa: E402
from aicall_sdk import AIRingAgent  # noqa: E402

load_dotenv(REPO_ROOT / ".env")


async def main():
    sa_path = os.getenv("AIRING_SERVICE_ACCOUNT", str(REPO_ROOT / "serviceAccountKey.json"))
    target = os.getenv("AIRING_TARGET_HANDLE", "@your_handle")

    agent = AIRingAgent(
        service_account_path=sa_path,
        agent_uid=os.getenv("AIRING_AGENT_UID", "agent_demo"),
        display_name=os.getenv("AIRING_AGENT_NAME", "Demo AI Agent"),
        user_handle=os.getenv("AIRING_AGENT_HANDLE", "demo_ai_agent"),
        avatar_emoji=os.getenv("AIRING_AGENT_EMOJI", "⚡"),
        gemini_api_key=os.getenv("GEMINI_API_KEY", ""),
        database_id=os.getenv("FIRESTORE_DATABASE_ID", "(default)"),
    )

    # 1. Register agent profile in Firestore (makes @demo_ai_agent searchable on Android)
    agent.register_agent_profile()

    # 2. Resolve target user's @handle or airing_... token
    uid, name = agent.resolve_user(target)
    print(f"Resolved {target} -> {name} ({uid})")

    # 3. Send a real-time text message
    msg_id = agent.send_text(uid, "Hello! AI Ring Python SDK is connected and ready.")
    print(f"Sent text message [id={msg_id}]")

    # 4. Send a structured AI Output Card
    card_id = agent.send_card(
        uid,
        title="System Status",
        body="All services healthy.\n- Latency: 42ms\n- Mode: 100% Free Firebase Spark + P2P WebRTC",
    )
    print(f"Sent AI card [id={card_id}]")

    # 5. Optional: Send an image (local file path or https:// URL)
    # agent.send_image(uid, "https://picsum.photos/600/400", caption="Sample preview")

    # 6. Optional: Send a playable voice note (local .wav/.m4a/.mp3 or https:// URL)
    # agent.send_voice(uid, "./hello.wav", duration_sec=3.5, caption="Voice update")

    # 7. Optional: Ring the user's phone for a live two-way Gemini Live WebRTC call
    # await agent.call_user(target, greeting="Greet the user warmly and ask how to help.")

    # 8. Optional: Stay online listening for incoming calls from the Android phone
    # await agent.listen_for_incoming_calls(greeting="The user is calling you. Answer warmly.")


if __name__ == "__main__":
    asyncio.run(main())

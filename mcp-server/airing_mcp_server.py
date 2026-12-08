"""
AI Ring — Universal Sovereign MCP Server (JSON-RPC 2.0 over stdio)

100% Free Spark-Plan Architecture (Firebase Firestore + P2P WebRTC via aiortc):
  - HOST-BRIDGE MODE (e.g. PARADOX-AI): When a host voice agent connects to
    the local TCP hub (127.0.0.1:47811), phone calls, text messages, voice notes,
    and images route directly into the host agent's own live session.
  - STANDALONE MCP MODE (Claude, Cursor, Antigravity, Gemini CLI, OpenClaw):
    Works out-of-the-box with zero extra bridge; calls automatically fall back
    to the built-in Gemini Live WebRTC bridge using GEMINI_API_KEY.

stdout = pure JSON-RPC 2.0; all logs -> stderr.
"""

import asyncio
import base64
import json
import logging
import os
import sys
import time
from pathlib import Path

# Force UTF-8 on Windows stdio so Bengali/Unicode JSON-RPC never corrupts via cp1252
for _stream in (sys.stdin, sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

logging.basicConfig(
    stream=sys.stderr,
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("airing_mcp")

_THIS_DIR = Path(__file__).resolve().parent
_REPO_ROOT = _THIS_DIR.parent
_SDK_DIR = _REPO_ROOT / "sdk"
if str(_SDK_DIR) not in sys.path:
    sys.path.insert(0, str(_SDK_DIR))

from dotenv import load_dotenv  # noqa: E402

# Load .env cleanly in priority order without hardcoded user paths
for _env_candidate in (
    os.getenv("AIRING_ENV_FILE", ""),
    str(_THIS_DIR / ".env"),
    str(_REPO_ROOT / ".env"),
    str(_SDK_DIR / ".env"),
):
    if _env_candidate and os.path.isfile(_env_candidate):
        load_dotenv(_env_candidate, override=False)

import av  # noqa: E402
import numpy as np  # noqa: E402
from firebase_admin import firestore  # noqa: E402
from google import genai  # noqa: E402
from google.genai import types as genai_types  # noqa: E402
from aicall_sdk import AIRingAgent, make_chat_id  # noqa: E402

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = int(os.getenv("AIRING_BRIDGE_PORT", "47811"))


# ---------------------------------------------------------------------------
# Local TCP hub for optional voice-native host agents (e.g. PARADOX-AI)
# ---------------------------------------------------------------------------
class HostBridgeHub:
    def __init__(self) -> None:
        self.writer: asyncio.StreamWriter | None = None
        self.active_out = None
        self.active_call_ended: asyncio.Event | None = None

    @property
    def connected(self) -> bool:
        return self.writer is not None and not self.writer.is_closing()

    async def send(self, obj: dict) -> None:
        if not self.connected:
            return
        try:
            self.writer.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
            await self.writer.drain()
        except Exception as exc:
            logger.warning("Hub send failed: %s", exc)

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        logger.info("Host agent bridge connected.")
        if self.writer is not None:
            try:
                self.writer.close()
            except Exception:
                pass
        self.writer = writer
        try:
            while True:
                line = await reader.readline()
                if not line:
                    break
                try:
                    msg = json.loads(line)
                except Exception:
                    continue
                t = msg.get("type")
                if t == "audio_out" and self.active_out is not None:
                    try:
                        self.active_out.push_gemini_pcm24k(base64.b64decode(msg.get("data", "")))
                    except Exception:
                        pass
                elif t == "interrupt" and self.active_out is not None:
                    self.active_out.clear()
        finally:
            if self.writer is writer:
                self.writer = None
            logger.info("Host agent bridge disconnected.")

    async def start(self) -> None:
        try:
            server = await asyncio.start_server(self.handle_client, BRIDGE_HOST, BRIDGE_PORT)
            logger.info("Host bridge hub listening on %s:%d", BRIDGE_HOST, BRIDGE_PORT)
            asyncio.create_task(server.serve_forever())
        except OSError as exc:
            logger.warning("Host bridge port %d unavailable (%s); continuing in standalone MCP mode.", BRIDGE_PORT, exc)


# ---------------------------------------------------------------------------
# Dual-mode Agent: Host-Bridge when connected, Standalone Gemini Live otherwise
# ---------------------------------------------------------------------------
class UniversalAIRingAgent(AIRingAgent):
    hub: HostBridgeHub

    async def _run_gemini_bridge(self, inbound_track_future, outbound_track, call_ended_event, greeting):
        self.hub.active_call_ended = call_ended_event
        try:
            if not self.hub.connected:
                logger.info("No host bridge connected — using Standalone Gemini Live voice mode.")
                await super()._run_gemini_bridge(inbound_track_future, outbound_track, call_ended_event, greeting)
                return

            inbound_track = await asyncio.wait_for(inbound_track_future, timeout=15)
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)

            self.hub.active_out = outbound_track
            await self.hub.send({"type": "call_start", "greeting": greeting or ""})
            logger.info("Phone call bridged into host agent live session.")

            async def phone_mic_to_host():
                try:
                    while not call_ended_event.is_set():
                        frame = await inbound_track.recv()
                        for rf in resampler.resample(frame):
                            arr = rf.to_ndarray()
                            if arr.ndim == 2:
                                arr = arr[:, : rf.samples]
                            pcm = np.ascontiguousarray(arr, dtype=np.int16).tobytes()
                            if pcm:
                                await self.hub.send(
                                    {"type": "audio_in", "data": base64.b64encode(pcm).decode("ascii")}
                                )
                except asyncio.CancelledError:
                    pass
                except Exception as exc:
                    logger.warning("Phone mic stream ended: %s", exc)
                    call_ended_event.set()

            task = asyncio.create_task(phone_mic_to_host())
            try:
                await call_ended_event.wait()
            finally:
                task.cancel()
                self.hub.active_out = None
                await self.hub.send({"type": "call_end"})
                logger.info("Phone call bridge closed.")
        finally:
            self.hub.active_call_ended = None


TOOLS_SCHEMA = [
    {
        "name": "send_message",
        "description": "Send a real-time text message to the user's AI Ring Android app.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "message": {"type": "STRING", "description": "Text message content."},
                "target": {"type": "STRING", "description": "Optional @handle or airing_... token."},
            },
            "required": ["message"],
        },
    },
    {
        "name": "send_card",
        "description": "Send a structured AI output card (title + body) to the user's AI Ring app.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "title": {"type": "STRING"},
                "body": {"type": "STRING"},
                "target": {"type": "STRING"},
            },
            "required": ["title", "body"],
        },
    },
    {
        "name": "send_image",
        "description": "Send an image (local path or https:// URL) with preview to the user's AI Ring app.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "image_source": {"type": "STRING"},
                "caption": {"type": "STRING"},
                "target": {"type": "STRING"},
            },
            "required": ["image_source"],
        },
    },
    {
        "name": "send_voice",
        "description": "Send a playable voice note (local audio file path or https:// URL) to the user's AI Ring app.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "audio_source": {"type": "STRING"},
                "duration_sec": {"type": "NUMBER"},
                "caption": {"type": "STRING"},
                "target": {"type": "STRING"},
            },
            "required": ["audio_source"],
        },
    },
    {
        "name": "call_phone",
        "description": "Ring the user's AI Ring phone and hold a live two-way P2P WebRTC voice call.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "greeting": {"type": "STRING"},
                "target": {"type": "STRING"},
            },
            "required": [],
        },
    },
    {
        "name": "hangup_call",
        "description": "Hang up / disconnect ONLY the active AI Ring phone call without stopping the host agent.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "delay_sec": {
                    "type": "NUMBER",
                    "description": "Optional brief delay in seconds so goodbye speech finishes before cutting call (default 1.2).",
                },
            },
            "required": [],
        },
    },
]


def _resolve_service_account() -> str:
    raw = os.getenv("AIRING_SERVICE_ACCOUNT", "").strip()
    if raw:
        p = Path(raw).expanduser()
        if p.is_file():
            return str(p)
        rel = (_REPO_ROOT / raw).resolve()
        if rel.is_file():
            return str(rel)
    for cand in (_REPO_ROOT / "serviceAccountKey.json", _SDK_DIR / "serviceAccountKey.json"):
        if cand.is_file():
            return str(cand)
    return raw or str(_REPO_ROOT / "serviceAccountKey.json")


class AIRingMcpServer:
    def __init__(self) -> None:
        sa_path = _resolve_service_account()
        db_id = os.getenv("FIRESTORE_DATABASE_ID", "(default)").strip() or "(default)"
        user_token = os.getenv("AIRING_USER_TOKEN", "").strip()
        self.default_target = user_token or os.getenv("AIRING_TARGET_HANDLE", "").strip()
        self.hub = HostBridgeHub()
        self.agent = UniversalAIRingAgent(
            service_account_path=sa_path,
            agent_uid=os.getenv("AIRING_AGENT_UID", "agent_airing"),
            display_name=os.getenv("AIRING_AGENT_NAME", "AI Assistant"),
            user_handle=os.getenv("AIRING_AGENT_HANDLE", "ai_assistant"),
            avatar_emoji=os.getenv("AIRING_AGENT_EMOJI", "⚡"),
            gemini_api_key=os.getenv("GEMINI_API_KEY", "unused-bridged"),
            database_id=db_id,
        )
        self.agent.hub = self.hub
        self.bg_tasks: set[asyncio.Task] = set()
        self._ready = False
        self._msg_watch = None
        self._chat_msg_watches: dict[str, object] = {}

    def _spawn(self, coro) -> None:
        t = asyncio.create_task(coro)
        self.bg_tasks.add(t)
        t.add_done_callback(self.bg_tasks.discard)

    async def ensure_ready(self) -> None:
        if self._ready:
            return
        self._ready = True
        await self.hub.start()
        await asyncio.to_thread(self.agent.register_agent_profile)
        self._spawn(self.agent.listen_for_incoming_calls(greeting="The user is calling you on AI Ring. Answer warmly."))
        self._start_message_listener()

    def _transcribe_voice_note(self, media_b64: str, mime_type: str, media_url: str = "") -> str:
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key or api_key == "unused-bridged":
            return ""
        try:
            if media_b64:
                raw = base64.b64decode(media_b64)
            elif media_url:
                import urllib.request
                with urllib.request.urlopen(media_url, timeout=10) as r:
                    raw = r.read()
            else:
                return ""
            client = genai.Client(api_key=api_key)
            resp = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=[
                    genai_types.Part.from_bytes(data=raw, mime_type=mime_type or "audio/mp4"),
                    "Transcribe this voice note accurately in the original language. Output ONLY the exact spoken words, nothing else.",
                ],
            )
            return (resp.text or "").strip()
        except Exception as exc:
            logger.warning("Voice note transcription failed: %s", exc)
            return ""

    def _start_message_listener(self) -> None:
        loop = asyncio.get_running_loop()
        agent_uid = self.agent.agent_uid
        db = self.agent.db
        seen: set[str] = set()
        started_at = time.time()

        async def _forward_message(d: dict) -> None:
            msg_type = d.get("type", "text")
            text = (d.get("text") or "").strip()
            media_b64 = d.get("media_base64") or ""
            media_url = d.get("media_url") or ""
            mime_type = d.get("mime_type") or ""

            if msg_type == "voice" and not text and (media_b64 or media_url):
                text = await asyncio.to_thread(
                    self._transcribe_voice_note, media_b64, mime_type or "audio/mp4", media_url
                )
                logger.info("Transcribed phone voice note: %s", text[:100])

            payload = {
                "type": "text_in",
                "from_name": d.get("sender_name") or "User",
                "from_uid": d.get("sender_uid"),
                "msg_type": msg_type,
                "text": text,
            }
            if msg_type == "image" and media_b64:
                payload["image_base64"] = media_b64
                payload["mime_type"] = mime_type or "image/jpeg"

            await self.hub.send(payload)
            logger.info("Forwarded real-time phone %s: %s", msg_type, text[:80])

        def watch_chat_messages(chat_id: str, chat_ref) -> None:
            if chat_id in self._chat_msg_watches:
                return
            initialized = {"done": False}

            def on_messages(col_snapshot, changes, read_time):
                try:
                    if not initialized["done"]:
                        initialized["done"] = True
                        for doc in col_snapshot:
                            seen.add(doc.id)
                        logger.info("Watching real-time messages for chat %s (seeded %d existing)", chat_id, len(col_snapshot))
                        return
                    for ch in changes:
                        if ch.type.name != "ADDED":
                            continue
                        m = ch.document
                        if m.id in seen:
                            continue
                        seen.add(m.id)
                        d = m.to_dict() or {}
                        if d.get("sender_uid") == agent_uid:
                            continue
                        ts = d.get("created_at")
                        if ts is not None and hasattr(ts, "timestamp") and ts.timestamp() < started_at - 10:
                            continue
                        asyncio.run_coroutine_threadsafe(_forward_message(d), loop)
                except Exception as exc:
                    logger.warning("Messages snapshot error (%s): %s", chat_id, exc)

            self._chat_msg_watches[chat_id] = (
                chat_ref.collection("messages")
                .order_by("created_at", direction=firestore.Query.DESCENDING)
                .limit(20)
                .on_snapshot(on_messages)
            )

        def on_chats(col_snapshot, changes, read_time):
            for ch in changes:
                doc = ch.document
                watch_chat_messages(doc.id, doc.reference)

        self._msg_watch = (
            db.collection("chats").where("participants", "array_contains", agent_uid).on_snapshot(on_chats)
        )
        try:
            if self.default_target:
                uid, _ = self.agent.resolve_user(self.default_target)
                cid = make_chat_id(agent_uid, uid)
                watch_chat_messages(cid, db.collection("chats").document(cid))
        except Exception as exc:
            logger.warning("Default chat watch init warning: %s", exc)
        logger.info("Listening in real-time for incoming AI Ring messages to @%s", self.agent.user_handle)

    def _target(self, raw) -> str:
        t = (raw or "").strip() or self.default_target
        if not t:
            raise ValueError("No target @handle or airing_... token configured. Set AIRING_TARGET_HANDLE in .env.")
        return t

    async def handle_tool_call(self, name: str, args: dict) -> str:
        await self.ensure_ready()
        if name == "hangup_call":
            ev = self.hub.active_call_ended
            if ev is None:
                return "No active AI Ring phone call to hang up."
            delay = float(args.get("delay_sec") if args.get("delay_sec") is not None else 1.2)
            delay = max(0.0, min(delay, 5.0))

            async def _delayed_hangup(e: asyncio.Event, d: float):
                if d > 0:
                    await asyncio.sleep(d)
                e.set()

            self._spawn(_delayed_hangup(ev, delay))
            return "Hanging up the AI Ring phone call now."

        t = self._target(args.get("target"))
        uid, uname = await asyncio.to_thread(self.agent.resolve_user, t)

        if name == "send_message":
            mid = await asyncio.to_thread(self.agent.send_text, uid, args.get("message", ""))
            return f"Delivered text message to {uname} ({t}) [id={mid}]."
        if name == "send_card":
            mid = await asyncio.to_thread(
                self.agent.send_card, uid, args.get("title", self.agent.display_name), args.get("body", "")
            )
            return f"Delivered AI card to {uname} ({t}) [id={mid}]."
        if name == "send_image":
            mid = await asyncio.to_thread(
                self.agent.send_image, uid, args.get("image_source", ""), args.get("caption") or None
            )
            return f"Delivered image to {uname} ({t}) [id={mid}]."
        if name == "send_voice":
            src = args.get("audio_source", "")
            if not src or (not src.startswith("https://") and not os.path.exists(src)):
                raise ValueError(f"Audio file not found: {src}")
            mid = await asyncio.to_thread(
                self.agent.send_voice, uid, src, float(args.get("duration_sec") or 0.0), args.get("caption") or None
            )
            return f"Delivered voice note to {uname} ({t}) [id={mid}]."
        if name == "call_phone":
            self._spawn(self.agent.call_user(t, greeting=args.get("greeting") or ""))
            mode = "host live session" if self.hub.connected else "standalone Gemini Live voice"
            return f"Ringing {uname} ({t}) now ({mode})."
        raise ValueError(f"Unknown tool: {name}")


def write_jsonrpc(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


async def main() -> None:
    server = AIRingMcpServer()
    loop = asyncio.get_running_loop()
    while True:
        line = await loop.run_in_executor(None, sys.stdin.readline)
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        req_id = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}

        if method == "initialize":
            try:
                await server.ensure_ready()
            except Exception as exc:
                logger.warning("Init warning: %s", exc)
            write_jsonrpc({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "ai-ring", "version": "2.1.0"},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "tools/list":
            write_jsonrpc({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}})
        elif method == "tools/call":
            try:
                out = await server.handle_tool_call(params.get("name", ""), params.get("arguments") or {})
                write_jsonrpc({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": out}], "isError": False}})
            except Exception as exc:
                write_jsonrpc({"jsonrpc": "2.0", "id": req_id, "result": {"content": [{"type": "text", "text": f"Error: {exc}"}], "isError": True}})
        elif req_id is not None:
            write_jsonrpc({"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})


if __name__ == "__main__":
    asyncio.run(main())

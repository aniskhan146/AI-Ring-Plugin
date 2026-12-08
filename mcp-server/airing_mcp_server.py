"""
AI Ring — Universal Sovereign MCP Server v2.2.0 (JSON-RPC 2.0 over stdio)

100% Free Spark-Plan Architecture (Firebase Firestore + P2P WebRTC via aiortc):
  - HOST-BRIDGE MODE (PARADOX-AI & live voice assistants):
    When a host voice agent connects to 127.0.0.1:47811, live calls, texts,
    voice notes, and images route directly into the host's own live session.
  - STANDARD MCP AGENT MODE (Antigravity, Claude Code, Codex, Cursor, Gemini CLI):
    No live voice engine required! Agents use 10 capability-aware MCP tools:
      * Messaging & Rich Media: send_message, send_card, send_image, send_voice, send_file
      * 2-Way Phone Chat:       get_messages, wait_for_reply (blocks until user replies on phone!)
      * Live Calling:           call_phone (auto-falls back to urgent card if voice unavailable), hangup_call
      * Introspection:          get_capabilities
    Incoming phone photos are saved locally so coding agents can inspect them via file read.

stdout = pure JSON-RPC 2.0; all logs -> stderr.
"""

import asyncio
import base64
import collections
import json
import logging
import mimetypes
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
try:
    from firebase_admin import firestore  # noqa: E402
    from aicall_sdk import AIRingAgent, make_chat_id  # noqa: E402
except Exception:
    firestore = None  # type: ignore
    AIRingAgent = object  # type: ignore
    make_chat_id = None  # type: ignore
try:
    from google import genai  # noqa: E402
    from google.genai import types as genai_types  # noqa: E402
except Exception:
    genai = None  # type: ignore
    genai_types = None  # type: ignore

BRIDGE_HOST = "127.0.0.1"
BRIDGE_PORT = int(os.getenv("AIRING_BRIDGE_PORT", "47811"))
DOWNLOADS_DIR = Path(os.getenv("AIRING_DOWNLOADS_DIR", str(Path.home() / ".airing" / "downloads")))

_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
_AUDIO_EXTS = {".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac", ".opus"}
_TEXT_EXTS = {
    ".txt", ".md", ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".log", ".csv",
    ".py", ".js", ".ts", ".tsx", ".jsx", ".html", ".css", ".sql", ".sh", ".ps1",
    ".java", ".kt", ".go", ".rs", ".c", ".cpp", ".h", ".xml", ".env.example",
}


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
        "name": "get_capabilities",
        "description": "Inspect AI Ring's active mode (host_bridge vs standalone_mcp), supported output modalities, live-call availability, and unread phone message count.",
        "inputSchema": {"type": "OBJECT", "properties": {}, "required": []},
    },
    {
        "name": "send_message",
        "description": "Send a real-time UTF-8 text message to the user's AI Ring Android app.",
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
        "description": "Send a structured AI output card (title + body) to the user's AI Ring app — ideal for summaries, diffs, reports, or task updates.",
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
        "description": "Send an image (local file path or https:// URL) with inline preview to the user's AI Ring app.",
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
        "name": "send_file",
        "description": "Smart universal file sharing: automatically routes images -> send_image, audio -> send_voice, and code/markdown/text/JSON/log files -> formatted AI Output Card.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "file_path": {"type": "STRING", "description": "Local file path or https:// URL to share."},
                "caption": {"type": "STRING", "description": "Optional caption or note."},
                "target": {"type": "STRING", "description": "Optional @handle or airing_... token."},
            },
            "required": ["file_path"],
        },
    },
    {
        "name": "get_messages",
        "description": "Read recent messages from the user's AI Ring phone chat (including text, auto-transcribed voice notes, and saved local paths for received images). Essential for standard MCP agents (Antigravity, Claude Code, Codex, Cursor).",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "limit": {"type": "INTEGER", "description": "Max messages to return (default 10, max 30)."},
                "unread_only": {"type": "BOOLEAN", "description": "If true, return only new unread phone messages received since last check."},
                "target": {"type": "STRING", "description": "Optional @handle or airing_... token."},
            },
            "required": [],
        },
    },
    {
        "name": "wait_for_reply",
        "description": "Two-way phone chat for non-voice MCP agents (Antigravity, Claude Code, Codex, Cursor): optionally sends `prompt_message` to the user's phone, then waits in real time until the user replies via text, voice note (auto-transcribed), or image.",
        "inputSchema": {
            "type": "OBJECT",
            "properties": {
                "prompt_message": {"type": "STRING", "description": "Optional question or status message to send before waiting."},
                "timeout_sec": {"type": "NUMBER", "description": "Max seconds to wait for a reply (default 120, max 300)."},
                "target": {"type": "STRING", "description": "Optional @handle or airing_... token."},
            },
            "required": [],
        },
    },
    {
        "name": "call_phone",
        "description": "Ring the user's AI Ring phone for a live P2P WebRTC voice call. Automatically falls back to sending an urgent AI Card if the agent has no live voice engine or Gemini API key configured.",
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


def _has_real_gemini_key() -> bool:
    k = os.getenv("GEMINI_API_KEY", "").strip()
    return bool(k and k not in ("unused-bridged", "your_gemini_api_key_here"))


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
        # Standard MCP inbox for non-voice agents (Antigravity, Claude Code, Codex, Cursor)
        self._inbox: collections.deque[dict] = collections.deque(maxlen=50)
        self._reply_waiters: list[asyncio.Future] = []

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
        if self.hub.connected or _has_real_gemini_key():
            self._spawn(self.agent.listen_for_incoming_calls(greeting="The user is calling you on AI Ring. Answer warmly."))
        self._start_message_listener()

    def _save_incoming_media(self, media_b64: str, mime_type: str, msg_type: str) -> str:
        if not media_b64:
            return ""
        try:
            DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)
            ext = mimetypes.guess_extension(mime_type or "") or (".jpg" if msg_type == "image" else ".m4a")
            if ext == ".jpe":
                ext = ".jpg"
            out = DOWNLOADS_DIR / f"airing_{msg_type}_{int(time.time() * 1000)}{ext}"
            out.write_bytes(base64.b64decode(media_b64))
            return str(out)
        except Exception as exc:
            logger.warning("Failed saving incoming media: %s", exc)
            return ""

    def _transcribe_voice_note(self, media_b64: str, mime_type: str, media_url: str = "") -> str:
        if not _has_real_gemini_key():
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
            client = genai.Client(api_key=os.getenv("GEMINI_API_KEY", "").strip())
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
            saved_path = ""

            if msg_type == "voice" and not text and (media_b64 or media_url):
                text = await asyncio.to_thread(
                    self._transcribe_voice_note, media_b64, mime_type or "audio/mp4", media_url
                )
                logger.info("Transcribed phone voice note: %s", text[:100])

            if msg_type in ("image", "voice") and media_b64:
                saved_path = await asyncio.to_thread(self._save_incoming_media, media_b64, mime_type, msg_type)

            inbox_item = {
                "from_name": d.get("sender_name") or "User",
                "from_uid": d.get("sender_uid"),
                "msg_type": msg_type,
                "text": text,
                "media_url": media_url or None,
                "saved_path": saved_path or None,
                "received_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "read": False,
            }
            self._inbox.append(inbox_item)

            # Wake any standard MCP agent waiting in `wait_for_reply()`
            if self._reply_waiters:
                waiters = list(self._reply_waiters)
                self._reply_waiters.clear()
                for fut in waiters:
                    if not fut.done():
                        fut.set_result(inbox_item)

            # Also forward over TCP hub if a live voice host (e.g. PARADOX-AI) is connected
            payload = {
                "type": "text_in",
                "from_name": inbox_item["from_name"],
                "from_uid": inbox_item["from_uid"],
                "msg_type": msg_type,
                "text": text,
            }
            if msg_type == "image" and media_b64:
                payload["image_base64"] = media_b64
                payload["mime_type"] = mime_type or "image/jpeg"
            if saved_path:
                payload["saved_path"] = saved_path

            await self.hub.send(payload)
            logger.info("Received real-time phone %s: %s", msg_type, text[:80] or saved_path)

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

    def _fetch_recent_firestore_messages(self, uid: str, limit: int) -> list[dict]:
        cid = make_chat_id(self.agent.agent_uid, uid)
        docs = (
            self.agent.db.collection("chats")
            .document(cid)
            .collection("messages")
            .order_by("created_at", direction=firestore.Query.DESCENDING)
            .limit(limit)
            .get()
        )
        items = []
        for doc in reversed(docs):
            d = doc.to_dict() or {}
            ts = d.get("created_at")
            items.append({
                "id": doc.id,
                "from_name": d.get("sender_name") or "User",
                "from_agent": d.get("sender_uid") == self.agent.agent_uid,
                "msg_type": d.get("type", "text"),
                "text": d.get("text") or "",
                "card_title": d.get("card_title"),
                "media_url": d.get("media_url"),
                "created_at": ts.isoformat() if hasattr(ts, "isoformat") else str(ts or ""),
            })
        return items

    async def handle_tool_call(self, name: str, args: dict) -> str:
        await self.ensure_ready()

        if name == "get_capabilities":
            can_voice = self.hub.connected or _has_real_gemini_key()
            unread = sum(1 for m in self._inbox if not m.get("read"))
            return json.dumps({
                "version": "2.2.0",
                "mode": "host_bridge" if self.hub.connected else "standalone_mcp",
                "agent_handle": f"@{self.agent.user_handle}",
                "default_target": self.default_target or None,
                "capabilities": {
                    "text_messaging": True,
                    "structured_cards": True,
                    "image_sharing": True,
                    "voice_notes": True,
                    "smart_file_sharing": True,
                    "two_way_phone_chat": True,
                    "live_webrtc_calling": can_voice,
                    "incoming_voice_transcription": _has_real_gemini_key(),
                },
                "unread_inbox_messages": unread,
                "downloads_dir": str(DOWNLOADS_DIR),
            }, ensure_ascii=False, indent=2)

        if name == "hangup_call":
            ev = self.hub.active_call_ended
            if ev is None:
                return "No active AI Ring phone call to hang up."
            delay = max(0.0, min(float(args.get("delay_sec") if args.get("delay_sec") is not None else 1.2), 5.0))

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

        if name == "send_file":
            fp = (args.get("file_path") or "").strip()
            caption = (args.get("caption") or "").strip() or None
            if not fp:
                raise ValueError("file_path is required.")
            ext = Path(fp.split("?")[0]).suffix.lower()
            if ext in _IMAGE_EXTS:
                mid = await asyncio.to_thread(self.agent.send_image, uid, fp, caption)
                return f"Shared image file ({Path(fp).name}) to {uname} ({t}) [id={mid}]."
            if ext in _AUDIO_EXTS:
                mid = await asyncio.to_thread(self.agent.send_voice, uid, fp, 0.0, caption)
                return f"Shared audio file ({Path(fp).name}) as voice note to {uname} ({t}) [id={mid}]."
            if fp.startswith("https://"):
                body = f"{caption + chr(10) if caption else ''}Link: {fp}"
                mid = await asyncio.to_thread(self.agent.send_card, uid, f"File: {Path(fp.split('?')[0]).name or 'Attachment'}", body)
                return f"Shared file link to {uname} ({t}) [id={mid}]."
            p = Path(fp).expanduser()
            if not p.is_file():
                raise ValueError(f"File not found: {fp}")
            if ext in _TEXT_EXTS or p.stat().st_size <= 16384:
                try:
                    content = p.read_text(encoding="utf-8", errors="replace")
                    prefix = f"{caption}\n\n" if caption else ""
                    body = (prefix + content)[:7800]
                    mid = await asyncio.to_thread(self.agent.send_card, uid, f"File: {p.name}", body)
                    return f"Shared text/code file ({p.name}) as AI card to {uname} ({t}) [id={mid}]."
                except Exception:
                    pass
            size_kb = round(p.stat().st_size / 1024, 1)
            body = f"{caption + chr(10) if caption else ''}File: {p.name} ({size_kb} KB)\nLocal path: {p}"
            mid = await asyncio.to_thread(self.agent.send_card, uid, f"File Info: {p.name}", body)
            return f"Shared file summary card ({p.name}) to {uname} ({t}) [id={mid}]."

        if name == "get_messages":
            unread_only = bool(args.get("unread_only", False))
            limit = max(1, min(int(args.get("limit") or 10), 30))
            if unread_only:
                unread = [m for m in self._inbox if not m.get("read")]
                for m in unread:
                    m["read"] = True
                return json.dumps({"unread_count": len(unread), "messages": unread[-limit:]}, ensure_ascii=False, indent=2)
            for m in self._inbox:
                m["read"] = True
            recent = await asyncio.to_thread(self._fetch_recent_firestore_messages, uid, limit)
            return json.dumps({"chat_with": uname, "count": len(recent), "messages": recent}, ensure_ascii=False, indent=2)

        if name == "wait_for_reply":
            prompt_msg = (args.get("prompt_message") or "").strip()
            timeout = max(5.0, min(float(args.get("timeout_sec") or 120.0), 300.0))
            if prompt_msg:
                await asyncio.to_thread(self.agent.send_text, uid, prompt_msg)
            fut: asyncio.Future = asyncio.get_running_loop().create_future()
            self._reply_waiters.append(fut)
            try:
                reply = await asyncio.wait_for(fut, timeout=timeout)
                reply["read"] = True
                return json.dumps({"status": "reply_received", "reply": reply}, ensure_ascii=False, indent=2)
            except asyncio.TimeoutError:
                if fut in self._reply_waiters:
                    self._reply_waiters.remove(fut)
                return json.dumps({"status": "timeout", "message": f"No reply from {uname} within {int(timeout)}s."})

        if name == "call_phone":
            greeting = args.get("greeting") or ""
            if not self.hub.connected and not _has_real_gemini_key():
                # Graceful capability-aware fallback for text-only agents without Gemini Live key
                body = greeting or f"{self.agent.display_name} tried to reach you urgently. Reply here on AI Ring!"
                mid = await asyncio.to_thread(self.agent.send_card, uid, f"Urgent Alert from {self.agent.display_name}", body)
                return (
                    f"Live voice calling is not enabled in this text-only agent (no host bridge or GEMINI_API_KEY). "
                    f"Gracefully fell back to an urgent AI Card delivered to {uname} ({t}) [id={mid}]."
                )
            self._spawn(self.agent.call_user(t, greeting=greeting))
            mode = "host live session" if self.hub.connected else "standalone Gemini Live voice"
            return f"Ringing {uname} ({t}) now ({mode})."

        raise ValueError(f"Unknown tool: {name}")


class RelayMcpServer:
    """
    Zero-Config Ecosystem Relay Mode (v3.0.0):
    End-users only provide AIRING_GATEWAY_URL + AIRING_TOKEN (from the AI Ring Android app).
    ZERO Firebase setup and ZERO serviceAccountKey.json required on the user's machine!
    """

    def __init__(self, gateway_url: str, token: str) -> None:
        self.gateway_url = gateway_url.rstrip("/")
        self.token = token.strip()
        self.agent_uid = os.getenv("AIRING_AGENT_UID", "agent_airing_mcp")
        self.agent_name = os.getenv("AIRING_AGENT_NAME", "AI Assistant")
        self.agent_handle = os.getenv("AIRING_AGENT_HANDLE", "ai_assistant")
        self.user_info: dict | None = None

    async def ensure_ready(self) -> None:
        if self.user_info is not None:
            return
        try:
            res = await self._request("GET", "/v1/me")
            self.user_info = res.get("user") or {}
        except Exception as exc:
            logger.warning("Relay /v1/me check warning: %s", exc)

    async def _request(self, method: str, path: str, payload: dict | None = None, timeout: float = 30.0) -> dict:
        import aiohttp

        headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json"}
        url = f"{self.gateway_url}{path}"
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=timeout)) as session:
            async with session.request(method, url, headers=headers, json=payload) as resp:
                txt = await resp.text()
                if resp.status >= 400:
                    raise RuntimeError(f"Relay HTTP {resp.status}: {txt[:200]}")
                return json.loads(txt) if txt.strip() else {}

    def _encode_local_file(self, src: str) -> tuple[str | None, str | None, str]:
        if src.startswith("https://"):
            return None, src, mimetypes.guess_type(src)[0] or "application/octet-stream"
        p = Path(src).expanduser()
        if not p.is_file():
            raise ValueError(f"File not found: {src}")
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        mime = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
        return b64, None, mime

    async def handle_tool_call(self, name: str, args: dict) -> str:
        await self.ensure_ready()

        if name == "get_capabilities":
            return json.dumps({
                "version": "3.0.0",
                "mode": "ecosystem_relay",
                "gateway_url": self.gateway_url,
                "connected_user": (self.user_info or {}).get("display_name"),
                "capabilities": {
                    "text_messaging": True,
                    "structured_cards": True,
                    "image_sharing": True,
                    "voice_notes": True,
                    "smart_file_sharing": True,
                    "two_way_phone_chat": True,
                    "live_webrtc_calling": False,
                    "zero_firebase_config": True,
                },
            }, ensure_ascii=False, indent=2)

        base_meta = {
            "agent_uid": self.agent_uid,
            "agent_name": self.agent_name,
            "agent_handle": self.agent_handle,
        }

        if name == "send_message":
            res = await self._request("POST", "/v1/messages", {**base_meta, "type": "text", "text": args.get("message", "")})
            return f"Delivered text message via AI Ring Relay to {res.get('to', 'user')} [id={res.get('id')}]."

        if name == "send_card":
            res = await self._request("POST", "/v1/messages", {
                **base_meta, "type": "card", "card_title": args.get("title", self.agent_name), "text": args.get("body", "")
            })
            return f"Delivered AI card via AI Ring Relay to {res.get('to', 'user')} [id={res.get('id')}]."

        if name == "send_image":
            b64, url, mime = self._encode_local_file(args.get("image_source", ""))
            res = await self._request("POST", "/v1/messages", {
                **base_meta, "type": "image", "text": args.get("caption") or "", "media_base64": b64, "media_url": url, "mime_type": mime
            })
            return f"Delivered image via AI Ring Relay [id={res.get('id')}]."

        if name == "send_voice":
            b64, url, mime = self._encode_local_file(args.get("audio_source", ""))
            res = await self._request("POST", "/v1/messages", {
                **base_meta, "type": "voice", "text": args.get("caption") or "", "media_base64": b64, "media_url": url,
                "mime_type": mime, "duration_sec": float(args.get("duration_sec") or 0.0),
            })
            return f"Delivered voice note via AI Ring Relay [id={res.get('id')}]."

        if name == "send_file":
            fp = (args.get("file_path") or "").strip()
            caption = (args.get("caption") or "").strip() or None
            ext = Path(fp.split("?")[0]).suffix.lower()
            if ext in _IMAGE_EXTS:
                return await self.handle_tool_call("send_image", {"image_source": fp, "caption": caption})
            if ext in _AUDIO_EXTS:
                return await self.handle_tool_call("send_voice", {"audio_source": fp, "caption": caption})
            p = Path(fp).expanduser()
            if fp.startswith("https://"):
                return await self.handle_tool_call("send_card", {"title": f"File: {Path(fp.split('?')[0]).name}", "body": f"{caption or ''}\nLink: {fp}".strip()})
            if not p.is_file():
                raise ValueError(f"File not found: {fp}")
            content = p.read_text(encoding="utf-8", errors="replace")[:7800]
            return await self.handle_tool_call("send_card", {"title": f"File: {p.name}", "body": f"{caption + chr(10) + chr(10) if caption else ''}{content}"})

        if name == "get_messages":
            limit = max(1, min(int(args.get("limit") or 10), 30))
            res = await self._request("GET", f"/v1/messages?agent_uid={self.agent_uid}&limit={limit}")
            return json.dumps(res, ensure_ascii=False, indent=2)

        if name == "wait_for_reply":
            prompt_msg = (args.get("prompt_message") or "").strip()
            timeout = max(5.0, min(float(args.get("timeout_sec") or 120.0), 300.0))
            if prompt_msg:
                await self.handle_tool_call("send_message", {"message": prompt_msg})
            res = await self._request("GET", f"/v1/wait-reply?agent_uid={self.agent_uid}&timeout={int(timeout)}", timeout=timeout + 15.0)
            return json.dumps(res, ensure_ascii=False, indent=2)

        if name == "call_phone":
            greeting = args.get("greeting") or f"{self.agent_name} is trying to reach you urgently on AI Ring!"
            return await self.handle_tool_call("send_card", {"title": f"Urgent Alert from {self.agent_name}", "body": greeting})

        if name == "hangup_call":
            return "No active live WebRTC call in ecosystem_relay mode."

        raise ValueError(f"Unknown tool: {name}")


def write_jsonrpc(obj: dict) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


async def main() -> None:
    gw_url = os.getenv("AIRING_GATEWAY_URL", "").strip()
    gw_token = os.getenv("AIRING_TOKEN", "").strip()
    if gw_url and gw_token:
        logger.info("Starting AI Ring MCP in Zero-Config Ecosystem Relay Mode (%s)", gw_url)
        server: object = RelayMcpServer(gw_url, gw_token)
    else:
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
                    "serverInfo": {"name": "ai-ring", "version": "3.0.0"},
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

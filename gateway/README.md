# AI Ring Relay Gateway (Owner-Hosted Ecosystem Server)

Run this lightweight gateway on **your** server (Render Free Tier, Fly.io, Railway, VPS, or Docker) so **any user** of the AI Ring Android app can connect their AI agent (Antigravity, Claude Code, Codex, Cursor, PARADOX-AI) with **just their `airing_...` token** — **no Firebase setup and no `serviceAccountKey.json` on the user's machine!**

## Run Locally
```bash
export AIRING_SERVICE_ACCOUNT=/path/to/serviceAccountKey.json
export FIRESTORE_DATABASE_ID="(default)"
python gateway/relay_server.py
```

## Deploy with Docker (Render / Fly.io / Railway / VPS)
```bash
docker build -f gateway/Dockerfile -t ai-ring-relay .
docker run -p 8787:8787 \
  -e AIRING_SERVICE_ACCOUNT=/secrets/serviceAccountKey.json \
  -e FIRESTORE_DATABASE_ID="(default)" \
  -v $(pwd)/serviceAccountKey.json:/secrets/serviceAccountKey.json:ro \
  ai-ring-relay
```

## Endpoints (Token-Scoped)
- `GET /health` — Health check
- `GET /v1/me` — Verify `Authorization: Bearer airing_...` token
- `POST /v1/messages` — Send text, card, image, or voice note to the token owner's phone
- `GET /v1/messages?limit=10` — Fetch recent messages for the token owner
- `GET /v1/wait-reply?timeout=120` — Wait in real time for the user's next phone reply

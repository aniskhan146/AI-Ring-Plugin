#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVER_SCRIPT="$REPO_ROOT/mcp-server/airing_mcp_server.py"
ENV_FILE="$REPO_ROOT/.env"

echo ""
echo "=== AI Ring Universal Plugin Setup ==="
echo "[1/3] Installing Python dependencies..."
python3 -m pip install --quiet --upgrade -r "$REPO_ROOT/sdk/requirements.txt"
echo "      Dependencies installed."

if [[ ! -f "$ENV_FILE" ]]; then
  echo "[2/3] Configuring .env (press Enter for defaults)..."
  read -r -p "  Path to Firebase serviceAccountKey.json [./serviceAccountKey.json]: " SA_PATH
  SA_PATH="${SA_PATH:-./serviceAccountKey.json}"
  read -r -p "  Firestore Database ID [(default)]: " DB_ID
  DB_ID="${DB_ID:-(default)}"
  read -r -p "  Your AI Ring Android @handle (e.g. @anis): " TARGET
  read -r -p "  AI Agent Display Name [My AI Assistant]: " AGENT_NAME
  AGENT_NAME="${AGENT_NAME:-My AI Assistant}"
  read -r -p "  AI Agent Handle (lowercase, no @) [my_ai_agent]: " AGENT_HANDLE
  AGENT_HANDLE="${AGENT_HANDLE:-my_ai_agent}"
  read -r -p "  Gemini API Key (for voice notes & standalone calls): " GEMINI_KEY

  cat > "$ENV_FILE" <<EOF
AIRING_SERVICE_ACCOUNT=$SA_PATH
FIRESTORE_DATABASE_ID=$DB_ID
AIRING_TARGET_HANDLE=$TARGET
AIRING_AGENT_UID=agent_$AGENT_HANDLE
AIRING_AGENT_NAME=$AGENT_NAME
AIRING_AGENT_HANDLE=$AGENT_HANDLE
AIRING_AGENT_EMOJI=⚡
GEMINI_API_KEY=$GEMINI_KEY
AIRING_BRIDGE_PORT=47811
EOF
  echo "      Saved $ENV_FILE"
else
  echo "[2/3] Using existing $ENV_FILE"
fi

echo "[3/3] Add this to your AI agent's MCP config:"
cat <<EOF
{
  "mcpServers": {
    "ai-ring": {
      "command": "python3",
      "args": ["$SERVER_SCRIPT"],
      "env": {
        "PYTHONUTF8": "1",
        "AIRING_ENV_FILE": "$ENV_FILE"
      }
    }
  }
}
EOF
echo ""
echo "Done! AI Ring is ready."

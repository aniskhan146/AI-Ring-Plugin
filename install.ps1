<#
.SYNOPSIS
  AI Ring — 1-Command Universal Plugin Installer (Windows PowerShell)
.DESCRIPTION
  Installs Python dependencies, configures `.env`, and prints/writes ready-to-use
  MCP configuration for PARADOX-AI, Claude Desktop, Cursor, Antigravity, or any MCP agent.
#>
param(
    [string]$ParadoxRoot = "",
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$ServerScript = Join-Path $RepoRoot "mcp-server\airing_mcp_server.py"
$EnvFile = Join-Path $RepoRoot ".env"

Write-Host "`n=== AI Ring Universal Plugin Setup ===" -ForegroundColor Cyan

# 1. Install Python dependencies
Write-Host "[1/3] Installing Python dependencies..." -ForegroundColor Yellow
python -m pip install --quiet --upgrade -r (Join-Path $RepoRoot "sdk\requirements.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed. Ensure Python 3.10+ is on PATH." }
Write-Host "      Dependencies installed." -ForegroundColor Green

# 2. Interactive .env setup if not present
if (-not (Test-Path $EnvFile) -and -not $NonInteractive) {
    Write-Host "[2/3] Configuring .env (press Enter to keep defaults)..." -ForegroundColor Yellow
    $saPath = Read-Host "  Path to Firebase serviceAccountKey.json [./serviceAccountKey.json]"
    if (-not $saPath) { $saPath = "./serviceAccountKey.json" }
    $dbId = Read-Host "  Firestore Database ID [(default)]"
    if (-not $dbId) { $dbId = "(default)" }
    $target = Read-Host "  Your AI Ring Android @handle (e.g. @anis)"
    $agentName = Read-Host "  AI Agent Display Name [My AI Assistant]"
    if (-not $agentName) { $agentName = "My AI Assistant" }
    $agentHandle = Read-Host "  AI Agent Handle (lowercase, no @) [my_ai_agent]"
    if (-not $agentHandle) { $agentHandle = "my_ai_agent" }
    $geminiKey = Read-Host "  Gemini API Key (for voice notes & standalone calls)"

    @"
AIRING_SERVICE_ACCOUNT=$saPath
FIRESTORE_DATABASE_ID=$dbId
AIRING_TARGET_HANDLE=$target
AIRING_AGENT_UID=agent_$agentHandle
AIRING_AGENT_NAME=$agentName
AIRING_AGENT_HANDLE=$agentHandle
AIRING_AGENT_EMOJI=⚡
GEMINI_API_KEY=$geminiKey
AIRING_BRIDGE_PORT=47811
"@ | Set-Content -Path $EnvFile -Encoding UTF8
    Write-Host "      Saved $EnvFile" -ForegroundColor Green
} else {
    Write-Host "[2/3] Using existing .env (or copy sdk\.env.example -> .env)." -ForegroundColor Green
}

# 3. Optional PARADOX-AI native integration
if ($ParadoxRoot -and (Test-Path $ParadoxRoot)) {
    Write-Host "[3/3] Installing native host-bridge into PARADOX-AI ($ParadoxRoot)..." -ForegroundColor Yellow
    $pluginDir = Join-Path $ParadoxRoot ".agents\plugins\ai-ring\server"
    $toolsDir = Join-Path $ParadoxRoot "data\custom_tools"
    New-Item -ItemType Directory -Force -Path $pluginDir, $toolsDir | Out-Null
    Copy-Item (Join-Path $RepoRoot "plugins\paradox-ai\bridge.js") (Join-Path $pluginDir "bridge.js") -Force
    Copy-Item (Join-Path $RepoRoot "plugins\paradox-ai\custom_tools\airing_*.js") $toolsDir -Force
    Write-Host "      PARADOX-AI plugin & 6 custom tools installed!" -ForegroundColor Green
} else {
    Write-Host "[3/3] Universal MCP Config (add to Claude / Cursor / Antigravity / any MCP client):" -ForegroundColor Yellow
    $cfg = @{
        mcpServers = @{
            "ai-ring" = @{
                command = "python"
                args    = @($ServerScript)
                env     = @{
                    PYTHONUTF8      = "1"
                    AIRING_ENV_FILE = $EnvFile
                }
            }
        }
    } | ConvertTo-Json -Depth 5
    Write-Host $cfg -ForegroundColor White
}

Write-Host "`nDone! AI Ring is ready." -ForegroundColor Cyan

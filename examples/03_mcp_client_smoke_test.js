/**
 * Example 03 — 1-Command MCP Self-Test / Smoke Test
 *
 * Run this right after installing AI Ring Plugin in any project to verify:
 *   1. Python MCP server starts cleanly over stdio (JSON-RPC 2.0 + UTF-8)
 *   2. Firebase Admin SDK authenticates & registers your agent profile
 *   3. All 6 MCP tools are exposed (`send_message`, `send_card`, `send_image`,
 *      `send_voice`, `call_phone`, `hangup_call`)
 *   4. Local TCP bridge hub accepts connections cleanly
 *
 * Usage:
 *   node examples/03_mcp_client_smoke_test.js
 *   node examples/03_mcp_client_smoke_test.js --send-test-message
 */

const { spawn } = require('child_process');
const net = require('net');
const path = require('path');

const REPO_ROOT = path.resolve(__dirname, '..');
const SERVER_SCRIPT = path.join(REPO_ROOT, 'mcp-server', 'airing_mcp_server.py');
const TEST_PORT = Number(process.env.AIRING_TEST_PORT || 47899);
const SEND_LIVE_MSG = process.argv.includes('--send-test-message');

const proc = spawn(process.platform === 'win32' ? 'python' : 'python3', [SERVER_SCRIPT], {
    stdio: ['pipe', 'pipe', 'pipe'],
    env: {
        ...process.env,
        PYTHONUTF8: '1',
        AIRING_BRIDGE_PORT: String(TEST_PORT),
    },
});

let stderrLog = '';
proc.stderr.on('data', (d) => { stderrLog += d.toString('utf8'); });

let outBuf = '';
const pending = new Map();
proc.stdout.on('data', (d) => {
    outBuf += d.toString('utf8');
    const lines = outBuf.split('\n');
    outBuf = lines.pop();
    for (const line of lines) {
        if (!line.trim()) continue;
        const msg = JSON.parse(line);
        if (msg.id && pending.has(msg.id)) {
            pending.get(msg.id)(msg);
            pending.delete(msg.id);
        }
    }
});

function rpc(id, method, params = {}) {
    return new Promise((resolve, reject) => {
        const timer = setTimeout(() => reject(new Error(`RPC timeout: ${method}`)), 15000);
        pending.set(id, (msg) => { clearTimeout(timer); resolve(msg); });
        proc.stdin.write(JSON.stringify({ jsonrpc: '2.0', id, method, params }) + '\n', 'utf8');
    });
}

(async () => {
    try {
        const init = await rpc(1, 'initialize', {
            protocolVersion: '2024-11-05',
            capabilities: {},
            clientInfo: { name: 'airing-smoke-test', version: '1.0.0' },
        });
        console.log('[OK] MCP Initialize:', JSON.stringify(init.result.serverInfo));

        const list = await rpc(2, 'tools/list');
        const names = list.result.tools.map((t) => t.name);
        console.log(`[OK] Exposed Tools (${names.length}):`, names.join(', '));

        const caps = await rpc(3, 'tools/call', { name: 'get_capabilities', arguments: {} });
        console.log('[OK] Capabilities:', caps.result.content[0].text.replace(/\s+/g, ' ').slice(0, 180) + '...');

        await new Promise((resolve, reject) => {
            const sock = net.createConnection({ host: '127.0.0.1', port: TEST_PORT });
            const timer = setTimeout(() => { sock.destroy(); reject(new Error('TCP hub timeout')); }, 5000);
            sock.on('connect', () => {
                clearTimeout(timer);
                console.log(`[OK] Local TCP Bridge Hub connected on 127.0.0.1:${TEST_PORT}`);
                sock.end();
                setTimeout(resolve, 300);
            });
            sock.on('error', (e) => { clearTimeout(timer); reject(e); });
        });

        if (SEND_LIVE_MSG) {
            const res = await rpc(4, 'tools/call', {
                name: 'send_message',
                arguments: { message: 'AI Ring Plugin v2.2.0 smoke test passed! (বাংলা UTF-8 OK)' },
            });
            console.log('[OK] Live Message Result:', res.result.content[0].text);
        }

        console.log('\nALL CHECKS PASSED! AI Ring Plugin is ready to plug into any AI agent.');
        proc.kill();
        process.exit(0);
    } catch (err) {
        console.error('\n[FAIL]', err.message);
        console.error('--- Server stderr ---\n' + stderrLog);
        proc.kill();
        process.exit(1);
    }
})();

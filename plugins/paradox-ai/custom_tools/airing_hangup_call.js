/* PARADOX-AI CUSTOM TOOL: airing_hangup_call */
const path = require('path');
const { invokeAiRing } = require(process.env.AIRING_BRIDGE_PATH || path.resolve(__dirname, '..', '..', '.agents', 'plugins', 'ai-ring', 'server', 'bridge'));

module.exports = {
    name: 'airing_hangup_call',
    description: 'Hang up ONLY the active AI Ring phone call without stopping the host live session.',
    parameters: {
        type: 'OBJECT',
        properties: {
            delay_sec: { type: 'NUMBER', description: 'Brief seconds to let goodbye speech finish before cutting call (default 1.2).' }
        },
        required: []
    },
    handler: async ({ delay_sec } = {}) => invokeAiRing('hangup_call', { delay_sec })
};

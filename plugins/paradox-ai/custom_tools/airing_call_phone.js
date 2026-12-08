/* PARADOX-AI CUSTOM TOOL: airing_call_phone */
const path = require('path');
const { invokeAiRing } = require(process.env.AIRING_BRIDGE_PATH || path.resolve(__dirname, '..', '..', '.agents', 'plugins', 'ai-ring', 'server', 'bridge'));

module.exports = {
    name: 'airing_call_phone',
    description: 'Ring the user\'s AI Ring Android phone and start a live two-way P2P WebRTC voice call.',
    parameters: {
        type: 'OBJECT',
        properties: {
            greeting: { type: 'STRING', description: 'Optional context or greeting for the call.' },
            target: { type: 'STRING', description: 'Optional @handle or airing_... token.' }
        },
        required: []
    },
    handler: async ({ greeting, target } = {}) => invokeAiRing('call_phone', { greeting, target })
};

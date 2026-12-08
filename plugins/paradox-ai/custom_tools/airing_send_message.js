/* PARADOX-AI CUSTOM TOOL: airing_send_message */
const path = require('path');
const { invokeAiRing } = require(process.env.AIRING_BRIDGE_PATH || path.resolve(__dirname, '..', '..', '.agents', 'plugins', 'ai-ring', 'server', 'bridge'));

module.exports = {
    name: 'airing_send_message',
    description: 'Send a live text message directly to the user\'s AI Ring Android app.',
    parameters: {
        type: 'OBJECT',
        properties: {
            message: { type: 'STRING', description: 'Text message to deliver.' },
            target: { type: 'STRING', description: 'Optional @handle or airing_... token.' }
        },
        required: ['message']
    },
    handler: async ({ message, target }) => invokeAiRing('send_message', { message, target })
};

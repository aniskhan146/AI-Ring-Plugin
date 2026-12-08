/* PARADOX-AI CUSTOM TOOL: airing_send_card */
const path = require('path');
const { invokeAiRing } = require(process.env.AIRING_BRIDGE_PATH || path.resolve(__dirname, '..', '..', '.agents', 'plugins', 'ai-ring', 'server', 'bridge'));

module.exports = {
    name: 'airing_send_card',
    description: 'Send a structured AI output card (title + body) to the user\'s AI Ring phone app.',
    parameters: {
        type: 'OBJECT',
        properties: {
            title: { type: 'STRING', description: 'Card title.' },
            body: { type: 'STRING', description: 'Card content.' },
            target: { type: 'STRING', description: 'Optional @handle or airing_... token.' }
        },
        required: ['title', 'body']
    },
    handler: async ({ title, body, target }) => invokeAiRing('send_card', { title, body, target })
};

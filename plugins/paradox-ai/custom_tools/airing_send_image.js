/* PARADOX-AI CUSTOM TOOL: airing_send_image */
const path = require('path');
const { invokeAiRing } = require(process.env.AIRING_BRIDGE_PATH || path.resolve(__dirname, '..', '..', '.agents', 'plugins', 'ai-ring', 'server', 'bridge'));

module.exports = {
    name: 'airing_send_image',
    description: 'Send an image (local file path or https:// URL) with preview to the user\'s AI Ring phone app.',
    parameters: {
        type: 'OBJECT',
        properties: {
            image_source: { type: 'STRING', description: 'Local image file path or https:// URL.' },
            caption: { type: 'STRING', description: 'Optional caption.' },
            target: { type: 'STRING', description: 'Optional @handle or airing_... token.' }
        },
        required: ['image_source']
    },
    handler: async ({ image_source, caption, target }) => invokeAiRing('send_image', { image_source, caption, target })
};

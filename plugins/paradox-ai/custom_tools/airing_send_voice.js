/* PARADOX-AI CUSTOM TOOL: airing_send_voice */
const path = require('path');
const { invokeAiRing, recordVoiceNote } = require(process.env.AIRING_BRIDGE_PATH || path.resolve(__dirname, '..', '..', '.agents', 'plugins', 'ai-ring', 'server', 'bridge'));

module.exports = {
    name: 'airing_send_voice',
    description: 'Send a voice note to the user\'s AI Ring phone. Provide `text` to record it in your own voice, or `audio_source` for an existing audio file/URL.',
    parameters: {
        type: 'OBJECT',
        properties: {
            text: { type: 'STRING', description: 'Spoken text to record as a voice note in your own voice.' },
            audio_source: { type: 'STRING', description: 'Optional existing local audio file path or https:// URL.' },
            duration_sec: { type: 'NUMBER', description: 'Duration for audio_source.' },
            caption: { type: 'STRING', description: 'Optional caption.' },
            target: { type: 'STRING', description: 'Optional @handle or airing_... token.' }
        },
        required: []
    },
    handler: async ({ text, audio_source, duration_sec, caption, target }) => {
        if (audio_source) return await invokeAiRing('send_voice', { audio_source, duration_sec, caption, target });
        if (!text) return { error: 'Provide text (to record in your voice) or audio_source.' };
        recordVoiceNote(text, target).catch(e => console.error('[AI-Ring] Voice note failed:', e.message));
        return { status: 'recording', note: 'Speak ONLY the voice note text when prompted; it will be delivered automatically.' };
    }
};

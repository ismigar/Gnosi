import { createInstance } from 'i18next';
import { describe, expect, it } from 'vitest';
import ca from '../i18n/locales/ca/translation.json';
import en from '../i18n/locales/en/translation.json';
import es from '../i18n/locales/es/translation.json';
import fr from '../i18n/locales/fr/translation.json';
import { resourceProcessingError } from './resourceProcessingError';

describe('resource processing errors', () => {
    it.each(Object.entries({ ca, en, es, fr }))('localizes provider timeouts in %s', async (lng, translation) => {
        const i18n = createInstance();
        await i18n.init({ lng, resources: { [lng]: { translation } } });
        expect(resourceProcessingError('reading_passages_need_manual_review: 1', i18n.t)).toBe(translation.llm_wiki.reading_manual_review_one.replace('{{count}}', '1'));
        expect(resourceProcessingError('reading_passages_need_manual_review: 5', i18n.t)).toBe(translation.llm_wiki.reading_manual_review_other.replace('{{count}}', '5'));
        expect(resourceProcessingError('reading_passages_pending: 1', i18n.t)).toBe(translation.llm_wiki.reading_pending_resume_one);
        expect(resourceProcessingError('reading_passages_pending: 3', i18n.t)).toBe(translation.llm_wiki.reading_pending_resume_other.replace('{{count}}', '3'));
        expect(resourceProcessingError(
            'The AI provider did not respond in time. Retry to resume saved progress.', i18n.t,
        )).toBe(translation.llm_wiki.error_provider_timeout);
        expect(resourceProcessingError('Invalid reading plan: Account for every primary segment', i18n.t)).toBe(translation.llm_wiki.error_reading_evidence);
        expect(resourceProcessingError('Quote must occur verbatim in the supplied original and identify one source passage', i18n.t)).toBe(translation.llm_wiki.error_reading_evidence);
        expect(resourceProcessingError('Invalid repaired passage: notes[0]: needs supporting evidence from its own primary passage', i18n.t)).toBe(translation.llm_wiki.error_reading_evidence);
        expect(resourceProcessingError('memory_edit_anchor_required: old must match exactly once in memory', i18n.t)).toBe(translation.llm_wiki.error_reading_memory);
        expect(resourceProcessingError('Connection error.', i18n.t)).toBe(translation.llm_wiki.error_provider_connection);
        expect(resourceProcessingError('agent_empty_result', i18n.t)).toBe(translation.llm_wiki.error_provider_incomplete);
        expect(resourceProcessingError('reading_batch_response_incomplete', i18n.t)).toBe(translation.llm_wiki.error_provider_incomplete);
        expect(resourceProcessingError('reading_map_synthesis_incomplete: saved maps are retained', i18n.t)).toBe(translation.llm_wiki.error_map_synthesis);
        expect(resourceProcessingError('', i18n.t)).toBe(translation.llm_wiki.error_generic);
        expect(resourceProcessingError('Provider unavailable (503)', i18n.t)).toBe('Provider unavailable (503)');
        expect(resourceProcessingError('Could not parse response content as the length limit was reached - CompletionUsage(completion_tokens=16384, completion_tokens_details=CompletionTokensDetails(reasoning_tokens=16384))', i18n.t))
            .toBe(translation.llm_wiki.error_reasoning_output_limit);
        expect(resourceProcessingError('Could not parse response content as the length limit was reached - CompletionUsage(completion_tokens=16384, reasoning_tokens=2000)', i18n.t))
            .toBe(translation.llm_wiki.error_output_limit);
    });
});

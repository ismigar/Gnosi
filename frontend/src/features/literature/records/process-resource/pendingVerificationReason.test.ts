import { describe, expect, it } from 'vitest';
import type { TFunction } from 'i18next';
import ca from '../../../../shared/i18n/locales/ca/translation.json';
import { pendingVerificationReason } from './pendingVerificationReason';

const caT = ((key: string, options?: Record<string, unknown>) => {
    const parts = key.split('.');
    let current: unknown = ca;
    for (const part of parts) {
        if (current && typeof current === 'object' && part in current) {
            current = (current as Record<string, unknown>)[part];
        } else {
            current = undefined;
            break;
        }
    }
    const fallback = typeof options?.defaultValue === 'string' ? options.defaultValue : key;
    let text = typeof current === 'string' ? current : fallback;
    if (options) {
        for (const [k, v] of Object.entries(options)) {
            if (k !== 'defaultValue' && (typeof v === 'string' || typeof v === 'number')) {
                text = text.replaceAll(`{{${k}}}`, String(v));
            }
        }
    }
    return text;
}) as unknown as TFunction;

describe('pendingVerificationReason', () => {
    it('localizes JOIN exclusion and consolidation validator reasons in Catalan', () => {
        expect(pendingVerificationReason('A candidate needs JOIN or separate review before exclusion.', caT))
            .toBe(ca.llm_wiki.pending_reason_confirm_exclusion);
        expect(pendingVerificationReason('Keep both candidates for the independent editorial decision.', caT))
            .toBe(ca.llm_wiki.pending_reason_confirm_exclusion);
        expect(pendingVerificationReason('A consolidation requires an explicit JOIN and a grounded replacement.', caT))
            .toBe(ca.llm_wiki.pending_reason_consolidation);
        expect(pendingVerificationReason('Retain both complete bodies in the joined explanation or keep separate notes.', caT))
            .toBe(ca.llm_wiki.pending_reason_consolidation);
    });

    it('localizes batch incomplete, schema errors, and reading_quality_unresolved payloads', () => {
        expect(pendingVerificationReason('reading_batch_response_incomplete', caT))
            .toBe(ca.llm_wiki.pending_reason_batch_omitted);
        expect(pendingVerificationReason("156 is not one of [175, 176]\n\nFailed validating 'enum' in schema[2]:", caT))
            .toBe(ca.llm_wiki.pending_reason_invalid_format);
        expect(pendingVerificationReason("changes/note_1/properties/property_1/0: must satisfy enum: ['A']", caT))
            .toBe(ca.llm_wiki.pending_reason_invalid_format);
        expect(pendingVerificationReason('reading_quality_unresolved: ["note_1: La cita continua truncada."]', caT))
            .toBe('La cita continua truncada.');
        expect(pendingVerificationReason('note_7: El passatge necessita revisió.', caT))
            .toBe('El passatge necessita revisió.');
    });
});

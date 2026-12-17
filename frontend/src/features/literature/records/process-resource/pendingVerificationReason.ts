import type { TFunction } from 'i18next';
import { pdfCheckReason } from './pdfCheckReason';

const WRAPPED_FINDING_PATTERNS: ReadonlyArray<RegExp> = [
    /^Substantiate\s+\S+\s+for every affected note,\s+with a changed claim or newly bound original evidence:\s*(.+)$/su,
    /^Explain the disposition of the finding:\s*(.+)$/su,
    /^Assess the correction on the previously affected note or coverage:\s*(.+)$/su,
    /^Account for every finding on each affected note:\s*(.+)$/su,
];

interface StaticReasonRule {
    readonly test: (reason: string) => boolean;
    readonly key: string;
    readonly fallback: string;
}

const STATIC_REASON_RULES: ReadonlyArray<StaticReasonRule> = [
    {
        test: (r) => r.startsWith('Substantiate the correction while preserving its previous source evidence'),
        key: 'llm_wiki.pending_reason_preserve_evidence',
        fallback: 'The proposed correction did not keep every literal quotation from the previous draft.',
    },
    {
        test: (r) => r.startsWith('Reading coverage requires source-grounded review:'),
        key: 'llm_wiki.pending_reason_coverage_review',
        fallback: 'This passage needs a check against the original text so no ideas are lost at a fragment boundary.',
    },
    {
        test: (r) => (
            r.startsWith('The correction must cite an exact quotation from the primary passage')
            || r.startsWith('Choose a known literal quotation from this primary passage')
            || r.startsWith('The evidence quotation belongs to a different primary passage')
            || r.startsWith('The draft quotation must identify one supplied original')
        ),
        key: 'llm_wiki.pending_reason_exact_quote',
        fallback: 'The proposed correction did not include an exact quotation from this passage.',
    },
    {
        test: (r) => (
            r.startsWith('Keep a grounded original note unless an identical copy remains')
            || r.startsWith('Review the proposed exclusion against the full source before removing this note')
            || r.startsWith('A candidate needs JOIN or separate review before exclusion')
            || r.startsWith('Keep both candidates for the independent editorial decision')
        ),
        key: 'llm_wiki.pending_reason_confirm_exclusion',
        fallback: 'Changing or removing this note still needs confirmation against the full original text.',
    },
    {
        test: (r) => (
            r.startsWith('A consolidation requires an explicit JOIN')
            || r.startsWith('Invalid or overlapping consolidation')
            || r.startsWith('Retain both complete bodies in the joined explanation')
            || r.startsWith('Consolidation needs an explicit explanation')
            || r.startsWith('Keep every original citation of both notes')
        ),
        key: 'llm_wiki.pending_reason_consolidation',
        fallback: 'Merging or consolidating these notes still needs review against the original text.',
    },
    {
        test: (r) => r.startsWith("The reviewer's context cannot fit the source and its required amendment"),
        key: 'llm_wiki.pending_reason_context_limit',
        fallback: 'The passage context was too large to complete the automatic correction in one call.',
    },
    {
        test: (r) => (
            r === 'The batch reviewer omitted this original'
            || r === 'Unassigned findings in correction batch'
            || r === 'reading_batch_response_incomplete'
        ),
        key: 'llm_wiki.pending_reason_batch_omitted',
        fallback: 'The automatic review did not complete the check for this passage.',
    },
    {
        test: (r) => (
            r.includes("Failed validating '")
            || /^changes\/note_\d+/u.test(r)
        ),
        key: 'llm_wiki.pending_reason_invalid_format',
        fallback: 'The automatic review response did not match the expected format and needs to be retried.',
    },
    {
        test: (r) => (
            r.startsWith('A disputed note needs')
            || r.startsWith('A disputed reading needs')
            || r.startsWith('A disputed PDF proposal needs')
            || r.startsWith('Assess every affected note')
            || r.startsWith('Select the affected title or body wording')
            || r.startsWith('Select each affected note')
            || r.startsWith('The grouped decision did not allow direct corrections')
            || r.startsWith('A grouped correction must cite its primary')
            || r.startsWith('Identify the draft note actually replaced by this proposal')
            || r.startsWith('Cite the affected wording of the original draft note')
            || r.startsWith('Identify the exact proposed wording and explain the source assessment')
            || r.startsWith('Select a bound citation belonging to the assessed note')
            || r.startsWith('Select each finding once in a decision')
            || r.startsWith('Declare a disposition for each reconstructed claim')
            || r.startsWith('Identify each actual replacement once, or explain its omission')
            || r.startsWith('The disputed wording still exists outside the declared replacements')
            || r.startsWith('Assess each applicable prior claim exactly once on its declared target')
            || r.startsWith('Independently identify the earlier claim and verify its declared disposition')
            || r.startsWith('Only the full-passage coverage check may add notes')
            || r.startsWith('The additional originals used by the previous proposal are unavailable')
        ),
        key: 'llm_wiki.pending_reason_disputed_review',
        fallback: 'This note still needs a confirmed correction or additional evidence from the original text.',
    },
    {
        test: (r) => r.startsWith('A citation-only correction must keep its original source'),
        key: 'llm_wiki.pending_reason_citation_source',
        fallback: 'The quotation fix did not preserve the original passage reference.',
    },
    {
        test: (r) => r === 'Recheck the proposal and its original evidence.',
        key: 'llm_wiki.pending_reason_recheck_proposal',
        fallback: 'The proposed note still needs to be rechecked against the original text.',
    },
];

function stripInternalNotePrefix(text: string): string {
    return text.trim().replace(/^note_\d+(?:\s*[–-]\s*note_\d+)?\s*:\s*/iu, '');
}

export function pendingVerificationReason(reason: string, t: TFunction): string {
    const trimmed = reason.trim();
    if (!trimmed) {
        return t('llm_wiki.pending_reason_unknown', { defaultValue: 'Verification has not finished for this passage.' });
    }
    if (trimmed.startsWith('reading_quality_unresolved:')) {
        const raw = trimmed.slice('reading_quality_unresolved:'.length).trim();
        try {
            const parsed: unknown = JSON.parse(raw);
            if (Array.isArray(parsed) && parsed.length > 0) {
                const localized = parsed
                    .filter((item): item is string => typeof item === 'string' && item.trim().length > 0)
                    .map(item => pendingVerificationReason(item, t));
                if (localized.length > 0) return localized.join(' ');
            }
        } catch {
            // Fall through to standard formatting if not valid JSON.
        }
    }
    const pdf = pdfCheckReason(trimmed, t);
    if (pdf) return pdf;
    if (trimmed.includes('cannot be located as one complete, unambiguous highlight')) {
        return t('llm_wiki.pending_pdf_match', {
            defaultValue: 'Gnosi could not find a single exact match for the quotation to highlight it in the PDF.',
        });
    }
    for (const pattern of WRAPPED_FINDING_PATTERNS) {
        const match = pattern.exec(trimmed);
        if (match?.[1]) {
            const detail = stripInternalNotePrefix(match[1]);
            return t('llm_wiki.pending_reason_substantiate', {
                defaultValue: 'Review observation to confirm against the original text: {{detail}}',
                detail,
            });
        }
    }
    const stripped = stripInternalNotePrefix(trimmed);
    for (const rule of STATIC_REASON_RULES) {
        if (rule.test(trimmed) || (stripped !== trimmed && rule.test(stripped))) {
            return t(rule.key, { defaultValue: rule.fallback });
        }
    }
    return stripped;
}

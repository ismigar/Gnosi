import type { TFunction } from 'i18next';

const PROVIDER_TIMEOUT = 'The AI provider did not respond in time. Retry to resume saved progress.';

export function readingNeedsManualReview(error?: string | null): boolean {
    return /^reading_passages_need_manual_review: [1-9]\d*$/u.test(error?.trim() ?? '');
}

export function resourceProcessingError(error: string | null | undefined, t: TFunction): string {
    if (/\b(?:insufficient[_ ]credits|insufficient_quota|payment required)\b|(?:error code|status)\s*:?\s*402\b/i.test(error ?? '')
        && !/\bcredit_balance_exhausted\b/i.test(error ?? '')) {
        return t('llm_wiki.error_provider_credits', {
            defaultValue: 'The AI provider rejected the request. Check your API credit balance and quota.',
        });
    }
    if (/\bcredit_balance_exhausted\b/i.test(error ?? '')) {
        return t('llm_wiki.error_openai_credits_exhausted', {
            defaultValue: 'OpenAI API credits have run out. Add credits to your OpenAI API account and try again.',
        });
    }
    if (readingNeedsManualReview(error)) {
        return t('llm_wiki.reading_manual_review', { count: Number(error?.split(':')[1]) });
    }
    const pending = /^reading_passages_pending: (\d+)$/u.exec(error?.trim() ?? '');
    if (pending) {
        return t('llm_wiki.reading_pending_resume', { count: Number(pending[1]) });
    }
    if (error?.includes('reading_quality_unresolved') || error?.includes('Reading quality validation failed')) {
        return t('llm_wiki.reading_quality_unresolved');
    }
    if (error?.includes('agent_empty_result') || error?.includes('reading_batch_response_incomplete')) {
        return t('llm_wiki.error_provider_incomplete');
    }
    if (error?.includes('length limit was reached') || error?.includes('LengthFinishReasonError')) {
        const total = /completion_tokens=(\d+)/u.exec(error)?.[1];
        const reasoning = /reasoning_tokens=(\d+)/u.exec(error)?.[1];
        return t(total && reasoning === total ? 'llm_wiki.error_reasoning_output_limit' : 'llm_wiki.error_output_limit');
    }
    if (['Invalid reading plan:', 'Quote must occur verbatim in the supplied original', 'Invalid repaired passage:']
        .some(message => error?.includes(message))) return t('llm_wiki.error_reading_evidence');
    if (error?.includes('memory_edit_anchor_required')) return t('llm_wiki.error_reading_memory');
    if (error?.includes('reading_map_synthesis_incomplete')) return t('llm_wiki.error_map_synthesis');
    if (error?.trim() === 'Connection error.' || error?.includes('OpenAIConnectionError:')) return t('llm_wiki.error_provider_connection');
    for (const key of ['reading_budget_forecast_exceeded', 'reading_queue_budget_exhausted', 'reading_queue_start_failed', 'reading_budget_below_committed_cost', 'reading_budget_exceeds_book_limit', 'reading_budget_exhausted', 'reading_budget_pending_cost', 'reading_budget_unknown_price_or_output_limit', 'reading_estimate_changed', 'reading_checkpoint_incompatible']) {
        if (error?.includes(key)) return t(`llm_wiki.${key}`);
    }
    if (error === PROVIDER_TIMEOUT) {
        return t('llm_wiki.error_provider_timeout', { defaultValue: PROVIDER_TIMEOUT });
    }
    return error?.trim() || t('llm_wiki.error_generic', { defaultValue: 'Error processing the resource' });
}

import { useState } from 'react';
import { bookSpendingCeiling, remainingBookBudget } from './processResourceModel';
import { useTranslation } from 'react-i18next';
import type { ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';
import { useLocaleSettings } from '../../../../shared/i18n/useLocaleSettings';

interface Props {
    readonly estimate: ResourceProcessingEstimate | null;
    readonly estimateError: string;
    /** Durable budget and provider prices remain in USD. Conversion is presentation only. */
    readonly budgetLimit: number;
    readonly onBudgetLimit: (usd: number) => void;
    readonly batchSize: number;
    readonly onBatchSize: (value: number) => void;
    readonly extendingBudget?: boolean;
    readonly extendBudgetError?: string;
    readonly onExtendBudget?: (additionalUsd: number) => void;
}

export function ProcessResourcePreflight({
    estimate, estimateError, budgetLimit, onBudgetLimit, batchSize, onBatchSize,
    extendingBudget = false, extendBudgetError = '', onExtendBudget,
}: Props) {
    const { t } = useTranslation();
    const { numberLocale } = useLocaleSettings();
    const translate = (key: string, defaultValue: string, values: Readonly<Record<string, string | number>> = {}): string =>
        t(`llm_wiki.${key}`, { defaultValue, ...values });
    const currency = estimate?.display_currency?.code ?? 'USD';
    const rate = estimate?.display_currency?.usd_rate ?? 1;
    const money = (usd: number): string => new Intl.NumberFormat(numberLocale, {
        style: 'currency', currency, minimumFractionDigits: 2, maximumFractionDigits: 4,
    }).format(usd * rate);
    const number = (value: number): string => new Intl.NumberFormat(numberLocale, { maximumFractionDigits: 6 }).format(value);
    const spent = estimate?.budget?.spent_usd ?? 0;
    const held = estimate?.budget?.reserved_usd ?? 0;
    const available = remainingBookBudget(estimate, budgetLimit);
    const ceiling = bookSpendingCeiling(estimate);
    const label = translate('budget_limit', 'Spending limit ({{currency}})', { currency });
    const insufficient = estimate?.cost_usd != null && estimate.cost_usd > available;
    const canExtend = Boolean(estimate?.budget && onExtendBudget && (available <= 0 || insufficient));
    const suggestedAdditionalDisplay = Math.max(5, Math.ceil(Math.max(0, (estimate?.cost_usd ?? 5) - available) * rate));
    const [extendDisplayInput, setExtendDisplayInput] = useState<string>('');
    const extendDisplayValue = extendDisplayInput !== '' ? Number(extendDisplayInput) : suggestedAdditionalDisplay;
    const extendUsd = Number.isFinite(extendDisplayValue) && extendDisplayValue > 0 ? extendDisplayValue / rate : 0;
    const extendLabel = translate('budget_extend_label', 'Additional budget ({{currency}})', { currency });

    return <div className="space-y-3 rounded-lg border border-[var(--border-primary)] p-3 text-xs text-[var(--text-secondary)]">
        <label className="flex items-center justify-between gap-3">
            <span>{label}</span>
            <input aria-label={label} type="number" min="0" max={ceiling * rate} step="any" disabled={!estimate}
                value={Number.isFinite(budgetLimit) ? Number((budgetLimit * rate).toFixed(6)) : ''}
                onChange={event => { onBudgetLimit(event.target.valueAsNumber / rate); }}
                className="w-28 rounded border border-[var(--border-primary)] bg-[var(--bg-primary)] p-2 text-[var(--text-primary)]" />
        </label>
        <p>{translate('book_budget_cap', 'Both agents, retries and synthesis share a limit of {{limit}} USD per book.', { limit: ceiling })}</p>
        <label className="flex items-center justify-between gap-3">
            <span>{translate('batch_size', 'Fragments per batch')}</span>
            <select aria-label={translate('batch_size', 'Fragments per batch')} value={batchSize} onChange={event => { onBatchSize(Number(event.target.value)); }}
                className="rounded border border-[var(--border-primary)] bg-[var(--bg-primary)] p-2 text-[var(--text-primary)]">
                {[1, 2, 4].map(size => <option key={size} value={size}>{size}</option>)}
            </select>
        </label>
        {!estimate ? <p>{estimateError || translate('estimate_loading', 'Estimating without AI calls…')}</p> : <>
            <p className="font-semibold text-[var(--text-primary)]">{estimate.model} · {estimate.provider}{estimate.processing_tier === 'flex' ? ` · ${translate('processing_tier_flex', 'Flex')}` : ''}</p>
            {estimate.review_model && <p>{translate('review_with_model', 'Review with {{model}} · {{provider}}', { model: estimate.review_model, provider: estimate.review_provider ?? '' })}</p>}
            {estimate.incompatible_saved_chunks > 0 && <p className="text-red-500">{translate('checkpoint_incompatible_details', '{{count}} saved fragments cannot be reused with the current source or processing settings. They remain saved. Resuming is blocked to avoid paying for a fresh reading. Choose Reprocess to review a fresh estimate before starting again.', { count: estimate.incompatible_saved_chunks })}</p>}
            <p>{translate('estimate_progress', '{{saved}} saved fragments; {{remaining}} remaining; about {{calls}} calls.', { saved: estimate.saved_chunks, remaining: estimate.remaining_chunks, calls: estimate.planned_calls })}</p>
            {estimate.can_publish_saved_review && (
                <p className="rounded border border-emerald-500/30 bg-emerald-500/5 p-2 text-[var(--text-primary)]">
                    {translate('publish_saved_hint', 'All fragments and the joint review are complete. You can publish the reviewed notes now without additional AI calls.')}
                </p>
            )}
            {estimate.batch_size < batchSize && <p role="status">{t('llm_wiki.batch_reduced', { count: estimate.batch_size })}</p>}
            <p className="font-semibold">{translate('budget_available', 'Available within your limit: {{amount}}. Processing pauses before a call that cannot fit and saves progress.', { amount: money(available) })}</p>
            {estimate.priced && estimate.cost_usd !== null ? <>
                <p>{translate('estimate_cost', 'Conservative estimate for all remaining work: {{cost}}.', { cost: money(estimate.cost_usd) })}</p>
                {insufficient && <p role="status" className="font-semibold text-[var(--text-primary)]">{translate('estimate_over_budget', 'The calculation exceeds your available budget. Starting may only complete part of the work; your limit is not raised automatically.')}</p>}
                {canExtend && (
                    <div className="space-y-2 rounded border border-[var(--border-primary)] bg-[var(--bg-secondary)]/50 p-2.5">
                        <div className="flex items-center justify-between gap-2">
                            <label className="flex items-center gap-2 min-w-0">
                                <span>{extendLabel}</span>
                                <input
                                    aria-label={extendLabel}
                                    type="number"
                                    min="1"
                                    max={500 * rate}
                                    step="any"
                                    disabled={extendingBudget}
                                    value={extendDisplayInput !== '' ? extendDisplayInput : String(suggestedAdditionalDisplay)}
                                    onChange={event => { setExtendDisplayInput(event.target.value); }}
                                    className="w-20 rounded border border-[var(--border-primary)] bg-[var(--bg-primary)] p-1.5 text-[var(--text-primary)]"
                                />
                            </label>
                            <button
                                type="button"
                                disabled={extendingBudget || extendUsd <= 0}
                                onClick={() => { if (extendUsd > 0) onExtendBudget?.(extendUsd); }}
                                className="rounded bg-[var(--gnosi-primary)] px-2.5 py-1.5 font-medium text-white disabled:opacity-50"
                            >
                                {extendingBudget
                                    ? translate('budget_extend_busy', 'Authorizing…')
                                    : translate('budget_extend_action', 'Authorize extension')}
                            </button>
                        </div>
                        {extendBudgetError && <p role="alert" className="text-red-500">{extendBudgetError}</p>}
                    </div>
                )}
                <details className="space-y-2">
                    <summary className="cursor-pointer">{translate('estimate_calculation', 'How this is calculated')}</summary>
                    {estimate.processing_tier === 'flex' && <p>{translate('estimate_flex', 'Flex halves the base tariff and may take longer. This estimate includes cache-write overhead and assumes no cache hits. Reservations include the maximum output and cache-write cost; there is no automatic switch to Standard.')}</p>}
                    {estimate.review_model && estimate.cost_in_per_million_usd != null && estimate.cost_out_per_million_usd != null &&
                        <p>{translate('reader_tariff', 'Reader {{model}} · {{provider}} per million tokens · {{input}} input and {{output}} output', { model: estimate.model, provider: estimate.provider, input: money(estimate.cost_in_per_million_usd), output: money(estimate.cost_out_per_million_usd) })}</p>}
                    {estimate.review_model && estimate.review_cost_in_per_million_usd != null && estimate.review_cost_out_per_million_usd != null &&
                        <p>{translate('reviewer_tariff', 'Reviewer {{model}} · {{provider}} per million tokens · {{input}} input and {{output}} output', { model: estimate.review_model, provider: estimate.review_provider ?? '', input: money(estimate.review_cost_in_per_million_usd), output: money(estimate.review_cost_out_per_million_usd) })}</p>}
                    {!estimate.review_model && estimate.cost_in_per_million_usd != null && estimate.cost_out_per_million_usd != null && <p>{translate('estimate_tariff', 'Saved tariff for {{provider}}, per million tokens: {{input}} input and {{output}} output. Other providers’ offers do not apply to this run.', { provider: estimate.provider, input: money(estimate.cost_in_per_million_usd), output: money(estimate.cost_out_per_million_usd) })}</p>}
                    {estimate.cost_with_repairs_usd !== null && <p>{translate('estimate_repairs', 'Conservative scenario with up to two repairs per call and 10% margin: {{cost}}. This is not an authorized charge.', { cost: money(estimate.cost_with_repairs_usd) })}</p>}
                    <p>{translate('estimate_tokens', 'Estimated input: {{input}}; assumed output: {{output}} tokens. Repeated context is included.', { input: number(estimate.input_token_bound), output: number(estimate.output_tokens_assumed) })}</p>
                    <p>{estimate.token_count_method?.startsWith('model:tiktoken:')
                        ? t('llm_wiki.estimate_tokenizer_model')
                        : estimate.token_count_method?.startsWith('reference:tiktoken:')
                            ? t('llm_wiki.estimate_tokenizer_reference')
                            : t('llm_wiki.estimate_tokenizer_bytes')}</p>
                    <p>{translate('estimate_explanation', 'These planning assumptions are not metered usage. The actual charge is recorded from the provider. Resuming uses the same spending limit.')}</p>
                    {currency !== 'USD' && <p>{translate('budget_conversion', 'Billing and the saved limit use USD (limit: {{limit}} USD). Display conversion: 1 USD = {{rate}} {{currency}}; {{source}}.', { limit: number(budgetLimit), rate: number(rate), currency, source: estimate.display_currency?.source ?? '' })}</p>}
                </details>
            </> : <p>{translate('estimate_unpriced', 'The selected model has no verified tariff. Processing is blocked until its price is configured.')}</p>}
            {estimate.budget ? <p>{translate('budget_status', 'Reported: {{spent}}; awaiting confirmation: {{held}}; available: {{remaining}}.', { spent: money(spent), held: money(held), remaining: money(available) })}</p> :
                estimate.saved_chunks > 0 && <p>{translate('budget_legacy', 'This limit covers the remaining work. Spending before the limit was introduced is excluded.')}</p>}
        </>}
    </div>;
}

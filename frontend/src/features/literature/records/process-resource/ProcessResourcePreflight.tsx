import { PendingReviewSteps } from './PendingReviewSteps';
import { PendingVerifications } from './PendingVerifications';
import { BudgetExtension } from './BudgetExtension';
import { LoadingIndicator } from '../../../../shared/ui/loading/ActivityIndicator';
import { useId, useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { profileDisplayName } from '../../../../shared/ai/assistantProfiles';
import type { ReadingGranularity, ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';
import { useLocaleSettings } from '../../../../shared/i18n/useLocaleSettings';
import { DEFAULT_SPENDING_LIMIT_USD, remainingBookBudget } from './processResourceModel';

interface Props {
    readonly estimate: ResourceProcessingEstimate | null;
    readonly estimateError: string;
    /** Durable budget and provider prices remain in USD. Conversion is presentation only. */
    readonly budgetLimit: number;
    readonly onBudgetLimit: (usd: number) => void;
    readonly granularity: ReadingGranularity;
    readonly onGranularity: (value: ReadingGranularity) => void;
    readonly resumePublished?: boolean;
    readonly showWarningHint?: boolean;
    readonly reservationPaused?: boolean;
    readonly extendingBudget?: boolean;
    readonly extendBudgetError?: string;
    readonly onExtendBudget?: (additionalUsd: number) => void;
}

const GRANULARITY_OPTIONS: readonly {
    readonly value: ReadingGranularity;
    readonly labelKey: string;
    readonly defaultLabel: string;
    readonly descKey: string;
    readonly defaultDesc: string;
}[] = [
    {
        value: 'essential',
        labelKey: 'granularity_essential',
        defaultLabel: 'Essential',
        descKey: 'granularity_essential_desc',
        defaultDesc: 'Core theses and key frameworks only (~40–80 notes per book).',
    },
    {
        value: 'balanced',
        labelKey: 'granularity_balanced',
        defaultLabel: 'Balanced',
        descKey: 'granularity_balanced_desc',
        defaultDesc: 'One autonomous note per distinct idea, grouping multi-paragraph developments.',
    },
    {
        value: 'exhaustive',
        labelKey: 'granularity_exhaustive',
        defaultLabel: 'Exhaustive',
        descKey: 'granularity_exhaustive_desc',
        defaultDesc: 'Maximum conceptual detail for dense academic, legal, or philosophical texts.',
    },
];

function parseBudgetAmount(raw: string, currencySymbol: string, decimalSep: string, groupSep: string): number {
    const cleaned = raw.replace(/\s+/g, '').replace(currencySymbol, '');
    if (!cleaned) return Number.NaN;
    if (cleaned.includes(decimalSep)) {
        const withoutGroups = groupSep ? cleaned.split(groupSep).join('') : cleaned;
        return Number(withoutGroups.replace(decimalSep, '.'));
    }
    const dotParts = cleaned.split('.');
    if (dotParts.length === 2 && (dotParts[1]?.length ?? 0) <= 2) {
        return Number(cleaned);
    }
    const withoutGroups = groupSep ? cleaned.split(groupSep).join('') : cleaned;
    return Number(withoutGroups.replace(',', '.'));
}

function PublishGuidanceHint({
    resumePublished,
    canPublishSaved,
    hasPendingVerifications,
    showWarningHint,
    translate,
}: {
    readonly resumePublished: boolean;
    readonly canPublishSaved: boolean;
    readonly hasPendingVerifications: boolean;
    readonly showWarningHint: boolean;
    readonly translate: (key: string, defaultValue: string) => string;
}) {
    if (!resumePublished && canPublishSaved && !hasPendingVerifications) {
        return (
            <p className="rounded border border-emerald-500/30 bg-emerald-500/5 p-2 text-[var(--text-primary)]">
                {translate('publish_saved_hint', 'You can publish the reviewed notes now without additional AI calls.')}
            </p>
        );
    }
    if (showWarningHint) {
        return (
            <p className="rounded border border-amber-500/40 bg-amber-500/5 p-2 text-[var(--text-primary)]">
                {translate(
                    'publish_with_warnings_hint',
                    'Publishing with warnings reuses saved editorial selection and grouping and any saved synthesis. Unfinished checks and PDF highlights will remain pending.',
                )}
            </p>
        );
    }
    return null;
}

function HelpTip({ label, text }: { readonly label: string; readonly text: string }) {
    return (
        <sup className="ml-0.5 align-super">
            <button
                type="button"
                title={text}
                aria-label={label}
                onClick={event => { event.preventDefault(); }}
                className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border border-[var(--border-primary)] bg-[var(--bg-secondary)] text-[9px] font-semibold leading-none text-[var(--text-secondary)] transition-colors hover:border-[var(--gnosi-primary)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-[var(--gnosi-primary)]"
            >
                ?
            </button>
        </sup>
    );
}

function PhaseCostDetails({
    estimate,
    money,
    translate,
}: {
    readonly estimate: ResourceProcessingEstimate;
    readonly money: (usd: number) => string;
    readonly translate: (key: string, defaultValue: string, values?: Readonly<Record<string, string | number>>) => string;
}) {
    if (!estimate.priced || !estimate.phase_costs) return null;
    const rows: readonly [string, number][] = [
        [translate('estimate_phase_reading', 'Reading and text review'), estimate.phase_costs.reading_usd],
        [translate('estimate_phase_visual', 'Visual review'), estimate.phase_costs.visual_usd],
        [translate('estimate_phase_repairs', 'Corrections and extra evidence'), estimate.phase_costs.corrections_usd],
        [translate('estimate_phase_audit', 'Final audit'), estimate.phase_costs.audit_usd],
    ];
    return (
        <details className="text-[var(--text-secondary)]">
            <summary className="cursor-pointer py-1 text-[var(--text-primary)]">
                {translate('estimate_phase_details', 'Estimated cost by phase')}
            </summary>
            <dl className="space-y-1 py-1 tabular-nums">
                {rows.map(([label, amount]) => (
                    <div key={label} className="flex items-baseline justify-between gap-2">
                        <dt>{label}</dt><dd className="shrink-0">{money(amount)}</dd>
                    </div>
                ))}
                {estimate.phase_costs.contingency_usd > 0 && (
                    <>
                        <div className="flex items-baseline justify-between gap-2 border-t border-[var(--border)] pt-1">
                            <dt>{translate('estimate_before_contingency', 'Subtotal before possible audit corrections')}</dt>
                            <dd>{money((estimate.cost_usd ?? 0) - estimate.phase_costs.contingency_usd)}</dd>
                        </div>
                        <div className="flex items-baseline justify-between gap-2">
                            <dt>{translate('estimate_contingency', 'Possible audit corrections included in estimate')}</dt>
                            <dd>{money(estimate.phase_costs.contingency_usd)}</dd>
                        </div>
                    </>
                )}
            </dl>
            <p className="text-xs leading-relaxed">
                {estimate.phase_costs.audit_samples > 0
                    ? translate('audit_history', 'Audit adjusted using {{samples}} comparable calls for this book.', { samples: estimate.phase_costs.audit_samples })
                    : translate('audit_standard', 'The audit uses a general estimate until enough comparable calls are available.')}
            </p>
        </details>
    );
}

export function ProcessResourcePreflight({
    estimate, estimateError, budgetLimit, onBudgetLimit,
    granularity, onGranularity, resumePublished = false, showWarningHint = false, reservationPaused = false, extendingBudget = false, extendBudgetError = '', onExtendBudget,
}: Props) {
    const { t } = useTranslation();
    const { numberLocale } = useLocaleSettings();
    const granularityGroupId = useId();
    const limitInputId = useId();
    const translate = (key: string, defaultValue: string, values: Readonly<Record<string, string | number>> = {}): string =>
        t(`llm_wiki.${key}`, { defaultValue, ...values });
    const currency = estimate?.display_currency?.code ?? 'USD';
    const currencyParts = new Intl.NumberFormat(numberLocale, { style: 'currency', currency }).formatToParts(1234.5);
    const currencySymbol = estimate?.display_currency?.symbol
        || currencyParts.find(part => part.type === 'currency')?.value
        || currency;
    const decimalSep = currencyParts.find(part => part.type === 'decimal')?.value ?? '.';
    const groupSep = currencyParts.find(part => part.type === 'group')?.value ?? (decimalSep === ',' ? '.' : ',');
    const rate = estimate?.display_currency?.usd_rate ?? 1;
    const money = (usd: number): string => new Intl.NumberFormat(numberLocale, {
        style: 'currency', currency, minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: true,
    }).format(usd * rate);
    const plainAmount = (usd: number): string => new Intl.NumberFormat(numberLocale, {
        minimumFractionDigits: 2, maximumFractionDigits: 2, useGrouping: true,
    }).format(usd * rate);
    const parseAmount = (raw: string) => parseBudgetAmount(raw, currencySymbol, decimalSep, groupSep);
    const moneyTone = (usd: number, fallback = 'text-[var(--text-primary)]'): string =>
        usd < 0 ? 'text-red-600 dark:text-red-400' : fallback;
    const number = (value: number): string => new Intl.NumberFormat(numberLocale, { maximumFractionDigits: 0 }).format(value);
    const compactNumber = (value: number): string => new Intl.NumberFormat(numberLocale, {
        notation: 'compact', maximumFractionDigits: 1,
    }).format(value);

    const spent = estimate?.budget?.spent_usd ?? 0;
    const held = estimate?.budget?.reserved_usd ?? 0;
    const available = remainingBookBudget(estimate, budgetLimit);
    const limitLabel = translate('budget_limit', 'Spending limit ({{currency}})', { currency: currencySymbol });
    const insufficient = Boolean(
        estimate?.priced
        && estimate.cost_usd !== null
        && (available < estimate.cost_usd || (Number.isFinite(budgetLimit) && budgetLimit < estimate.cost_usd)),
    );
    const [limitDraft, setLimitDraft] = useState<string | null>(null);
    const formattedLimit = Number.isFinite(budgetLimit) ? plainAmount(budgetLimit) : '';
    const limitValue = limitDraft ?? formattedLimit;
    const activeGranularity = GRANULARITY_OPTIONS.find(option => option.value === granularity) ?? GRANULARITY_OPTIONS[1];

    const readerProfileName = estimate
        ? (profileDisplayName({
            id: estimate.agent_id ?? undefined,
            name: estimate.agent_name ?? undefined,
            managed_by: estimate.agent_managed_by ?? undefined,
        }, t) || translate('agent_reader', 'Reader'))
        : '';
    const reviewerProfileName = estimate?.review_model
        ? (profileDisplayName({
            id: estimate.review_agent_id ?? undefined,
            name: estimate.review_agent_name ?? undefined,
            managed_by: estimate.review_agent_managed_by ?? undefined,
        }, t) || translate('agent_reviewer', 'Reviewer'))
        : '';
    const readerRoute = estimate
        ? `${estimate.model} · ${estimate.provider}${estimate.processing_tier === 'flex' ? ` · ${translate('processing_tier_flex', 'Flex')}` : ''}`
        : '';
    const steps = resumePublished && estimate?.pending_review_steps;
    const reviewerRoute = estimate?.review_model
        ? `${estimate.review_model}${estimate.review_provider ? ` · ${estimate.review_provider}` : ''}`
        : '';

    const budgetExtension = estimate?.priced && estimate.cost_usd != null && estimate.budget && onExtendBudget ? (
        <BudgetExtension
            key={JSON.stringify([estimate.budget.id, currency, rate, estimate.estimate_id])}
            gapUsd={estimate.cost_usd - remainingBookBudget(estimate, estimate.budget.limit_usd)}
            allowCustomWithoutGap={reservationPaused}
            rate={rate} money={money} currencySymbol={currencySymbol}
            busy={extendingBudget} error={extendBudgetError} authorize={onExtendBudget}
        />
    ) : null;

    return <div className="space-y-3 text-xs text-[var(--text-secondary)]">
        {reservationPaused && budgetExtension}
        {steps && steps.length > 0 && <PendingReviewSteps steps={steps} />}
        {estimate?.warnings.includes('pdf_cover_omitted') && (
            <p className="text-[var(--text-secondary)]">{translate('pdf_check_cover', 'Cover detected. It has no notes and is excluded from content verification.')}</p>
        )}
        {estimate?.pending_verifications?.length ? (
            <PendingVerifications checks={estimate.pending_verifications}
                publishing={!resumePublished && Boolean(estimate.can_publish_saved_review || estimate.can_publish_with_warnings)} />
        ) : null}
        <fieldset className="space-y-2 rounded-lg border border-[var(--border-primary)] p-3">
            <legend className="px-1 text-xs font-semibold text-[var(--text-primary)]">
                {translate('granularity_label', 'Reading depth')}
            </legend>
            <div className="grid grid-cols-3 gap-1.5">
                {GRANULARITY_OPTIONS.map(option => {
                    const optionId = `${granularityGroupId}-${option.value}`;
                    const checked = granularity === option.value;
                    return (
                        <label
                            key={option.value}
                            htmlFor={optionId}
                            className={`flex cursor-pointer items-center justify-center gap-1.5 rounded-md border px-2 py-2 text-center font-medium transition-colors ${
                                checked
                                    ? 'border-[var(--gnosi-primary)] bg-[var(--gnosi-primary)]/10 text-[var(--text-primary)]'
                                    : 'border-[var(--border-primary)] bg-[var(--bg-primary)] text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'
                            }`}
                        >
                            <input
                                id={optionId}
                                type="radio"
                                name={`reading-granularity-${granularityGroupId}`}
                                value={option.value}
                                checked={checked}
                                onChange={() => { onGranularity(option.value); }}
                                className="accent-[var(--gnosi-primary)]"
                            />
                            <span>{translate(option.labelKey, option.defaultLabel)}</span>
                        </label>
                    );
                })}
            </div>
            {activeGranularity && (
                <p className="text-[var(--text-secondary)]/90 leading-relaxed">
                    {translate(activeGranularity.descKey, activeGranularity.defaultDesc)}
                </p>
            )}
        </fieldset>

        <div className="space-y-2.5 rounded-lg border border-[var(--border-primary)] p-3">
            {!estimate ? (
                estimateError ? (
                    <div role="alert" className="flex items-start gap-2 text-red-600 dark:text-red-400">
                        <AlertTriangle className="shrink-0 mt-0.5" size={16} />
                        <p className="leading-relaxed [overflow-wrap:anywhere]">{estimateError}</p>
                    </div>
                ) : (
                    <p><LoadingIndicator>{translate('estimate_loading', 'Calculating estimate…')}</LoadingIndicator></p>
                )
            ) : (
                <>
                    <div className="space-y-1">
                        <div className="flex items-baseline justify-between gap-2">
                            <span className="shrink-0 text-[var(--text-secondary)]">{readerProfileName}</span>
                            <span className="font-medium text-[var(--text-primary)] truncate" title={readerRoute}>{readerRoute}</span>
                        </div>
                        {estimate.review_model && (
                            <div className="flex items-baseline justify-between gap-2">
                                <span className="shrink-0 text-[var(--text-secondary)]">{reviewerProfileName}</span>
                                <span className="font-medium text-[var(--text-primary)] truncate" title={reviewerRoute}>{reviewerRoute}</span>
                            </div>
                        )}
                    </div>

                    <div className="space-y-1.5 border-t border-[var(--border-primary)] pt-2.5">
                        {estimate.priced && estimate.cost_usd !== null ? (
                            <div className="flex items-baseline justify-between gap-2">
                                <span>
                                    {translate('estimate_budget_label', 'Estimate')}
                                    <HelpTip
                                        label={translate('estimate_budget_label', 'Estimate')}
                                        text={translate(
                                            'estimate_budget_tooltip',
                                            'Approximate cost to process this resource with the selected models and reading depth. The actual cost may vary slightly depending on the content.',
                                        )}
                                    />
                                </span>
                                <span className={`font-semibold tabular-nums ${moneyTone(estimate.cost_usd)}`}>{money(estimate.cost_usd)}</span>
                            </div>
                        ) : (
                            <p className="text-red-500">{translate('estimate_unpriced', 'The selected model has no verified tariff. Processing is blocked until its price is configured.')}</p>
                        )}

                        <PhaseCostDetails estimate={estimate} money={money} translate={translate} />

                        {estimate.budget && (spent > 0 || held > 0) && (
                            <div className="flex items-baseline justify-between gap-2">
                                <span>{translate('counter_spent', 'Spent')}</span>
                                <span className={`font-semibold tabular-nums ${moneyTone(spent)}`}>{money(spent)}</span>
                            </div>
                        )}
                        {held > 0 && (
                            <div className="flex items-baseline justify-between gap-2">
                                <span>{translate('counter_held', 'Reserved')}</span>
                                <span className={`font-semibold tabular-nums ${moneyTone(held)}`}>{money(held)}</span>
                            </div>
                        )}
                        <div className="flex items-baseline justify-between gap-2">
                            <span>
                                {translate('available_balance_label', 'Available balance')}
                                <HelpTip
                                    label={translate('available_balance_label', 'Available balance')}
                                    text={translate(
                                        'available_balance_tooltip',
                                        'Amount still available to spend on this resource: the spending limit minus what has already been spent or reserved.',
                                    )}
                                />
                            </span>
                            <span className={`font-semibold tabular-nums ${moneyTone(available, insufficient ? 'text-orange-600 dark:text-orange-400' : 'text-[var(--text-primary)]')}`}>
                                {money(available)}
                            </span>
                        </div>

                        <div className="flex items-center justify-between gap-3 pt-0.5">
                            <span>
                                <label htmlFor={limitInputId}>{limitLabel}</label>
                                <HelpTip
                                    label={limitLabel}
                                    text={translate(
                                        'budget_limit_tooltip',
                                        'Maximum amount you authorize to spend on this resource ({{amount}} by default). Processing pauses automatically before exceeding it, and you can adjust it before starting.',
                                        { amount: money(DEFAULT_SPENDING_LIMIT_USD) },
                                    )}
                                />
                            </span>
                            <input
                                id={limitInputId}
                                aria-label={limitLabel}
                                type="text"
                                inputMode="decimal"
                                value={limitValue}
                                onChange={event => {
                                    const raw = event.target.value;
                                    setLimitDraft(raw);
                                    if (raw.trim() === '') {
                                        onBudgetLimit(Number.NaN);
                                        return;
                                    }
                                    const parsed = parseAmount(raw);
                                    if (Number.isFinite(parsed)) {
                                        onBudgetLimit(parsed / rate);
                                    }
                                }}
                                onBlur={() => { setLimitDraft(null); }}
                                className={`w-28 rounded border border-[var(--border-primary)] bg-[var(--bg-primary)] px-2 py-1 text-right tabular-nums ${moneyTone(budgetLimit)}`}
                            />
                        </div>
                    </div>

                {insufficient && (
                    <div
                        role="status"
                        className="flex items-start gap-2 rounded-md border border-orange-500/40 bg-orange-500/10 px-2.5 py-2 text-orange-700 dark:text-orange-300 font-medium"
                    >
                        <AlertTriangle size={14} className="shrink-0 mt-0.5" aria-hidden="true" />
                        <span>
                            {translate(
                                'budget_below_estimate',
                                'Available balance or spending limit is below the estimate. Gnosi will pause before the next request if the forecast exceeds the limit.',
                            )}
                        </span>
                    </div>
                )}

                {estimate.incompatible_saved_chunks > 0 && (
                    <p className="text-red-500">
                        {resumePublished
                            ? translate('published_review_incompatible', 'The saved fragments do not match these settings. Choose the reading depth used originally to resume without rereading.')
                            : translate('checkpoint_incompatible_details', '{{count}} saved fragments cannot be reused with the current source or processing settings. They remain saved. Resuming is blocked to avoid paying for a fresh reading. Choose Reprocess to review a fresh estimate before starting again.', { count: estimate.incompatible_saved_chunks })}
                    </p>
                )}

                <PublishGuidanceHint
                    resumePublished={resumePublished}
                    canPublishSaved={Boolean(estimate.can_publish_saved_review)}
                    hasPendingVerifications={Boolean(estimate.pending_verifications?.length)}
                    showWarningHint={showWarningHint}
                    translate={translate}
                />

                <div className="border-t border-[var(--border-primary)] pt-2.5 space-y-1.5">
                    <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_minmax(0,1.9fr)] gap-2 text-center">
                        <div className="rounded bg-[var(--bg-secondary)]/60 px-2 py-1.5">
                            <div className="text-[10px] text-[var(--text-secondary)] whitespace-nowrap">
                                {translate('counter_fragments', 'Fragments')}
                            </div>
                            <div className="font-semibold text-[var(--text-primary)] tabular-nums whitespace-nowrap">
                                {estimate.saved_chunks > 0
                                    ? `${number(estimate.saved_chunks)}/${number(estimate.chunks_total)}`
                                    : number(estimate.remaining_chunks)}
                            </div>
                        </div>
                        <div className="rounded bg-[var(--bg-secondary)]/60 px-2 py-1.5">
                            <div className="text-[10px] text-[var(--text-secondary)] whitespace-nowrap">
                                {translate('counter_calls', 'Calls')}
                            </div>
                            <div className="font-semibold text-[var(--text-primary)] tabular-nums whitespace-nowrap">
                                {number(estimate.planned_calls)}
                            </div>
                        </div>
                        <div
                            className="rounded bg-[var(--bg-secondary)]/60 px-2 py-1.5"
                            title={`${number(estimate.input_token_bound)} / ${number(estimate.output_tokens_assumed)}`}
                        >
                            <div className="text-[10px] text-[var(--text-secondary)] whitespace-nowrap">
                                {translate('counter_tokens', 'Tokens (in / out)')}
                            </div>
                            <div className="font-semibold text-[var(--text-primary)] tabular-nums whitespace-nowrap">
                                {compactNumber(estimate.input_token_bound)} / {compactNumber(estimate.output_tokens_assumed)}
                            </div>
                        </div>
                    </div>
                </div>

                {!reservationPaused && budgetExtension}
                </>
            )}
        </div>
    </div>;
}

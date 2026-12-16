import { useTranslation } from 'react-i18next';
import type { ResourceProcessingEstimate, ResourceProcessingJob } from '../../../../shared/api/resource-processing';
import { useLocaleSettings } from '../../../../shared/i18n/useLocaleSettings';

export function ReadingProgressDetails({ job, estimate }: {
    readonly job: ResourceProcessingJob;
    readonly estimate: ResourceProcessingEstimate | null;
}) {
    const { t } = useTranslation();
    const { numberLocale } = useLocaleSettings();
    const cost = job.reading_cost;
    const currency = estimate?.display_currency ?? cost?.currency;
    const remaining = cost?.forecast_remaining_usd ?? (job.running ? null : estimate?.cost_usd);
    const total = cost?.forecast_total_usd ?? (remaining != null && estimate?.budget
        ? estimate.budget.spent_usd + remaining : null);
    const overLimit = total != null && job.budget && total > job.budget.spent_usd
        + job.budget.reserved_usd + job.budget.remaining_usd + 1e-12;
    const formatter = new Intl.NumberFormat(numberLocale, { style: 'currency', currency: currency?.code ?? 'USD' });
    const money = (usd: number) => formatter.format(usd * (currency?.usd_rate ?? 1));
    if (!job.chunks_total && !job.review_total && !cost?.models.length) return null;
    return (
        <div className="space-y-1 text-xs tabular-nums text-[var(--text-secondary)]">
            {!!job.chunks_total && <p>{t('llm_wiki.fragments_progress', {
                count: job.chunks_done ?? 0, total: job.chunks_total,
                defaultValue: '{{count}} of {{total}} fragments completed',
            })}</p>}
            {!!job.review_total && <p>{t('llm_wiki.review_count', {
                count: job.review_done ?? 0, total: job.review_total,
                defaultValue: '{{count}} of {{total}} draft notes reviewed',
            })}</p>}
            {cost?.models.map(row => (
                <div key={row.model} className="flex justify-between gap-2">
                    <span className="min-w-0 break-words">{row.model || '–'} · {t('llm_wiki.model_calls', {
                        count: row.calls, defaultValue: '{{count}} calls',
                    })}</span>
                    <span className="shrink-0">{money(row.cost_usd)}</span>
                </div>
            ))}
            {remaining != null && total != null && job.phase !== 'done' && (
                <p>{t('llm_wiki.cost_forecast', {
                    remaining: money(remaining), total: money(total),
                    defaultValue: 'Projected remaining cost {{remaining}} · Total {{total}}',
                })}</p>
            )}
            {job.running && cost?.review_alert && (
                <p role="status" className="font-semibold text-[var(--text-primary)]">
                    {cost.review_alert === 'evidence'
                        ? t('llm_wiki.review_evidence_alert', { defaultValue: 'At least 3 of the last 5 calls requested more evidence. Check spending.' })
                        : t('llm_wiki.review_cost_alert', { defaultValue: 'Review cost per note has more than doubled over the last 5 comparable calls. Check spending.' })}
                </p>
            )}
            {job.phase !== 'done' && cost?.forecast_warning && <p role="status" className="text-[var(--text-primary)] font-semibold">
                {job.running && overLimit
                    ? t('llm_wiki.forecast_pending', 'The forecast exceeds the spending limit. Gnosi will check the budget before the next request.')
                    : job.running
                    ? t('llm_wiki.forecast_warning_running', { defaultValue: 'The forecast is over 15% above the initial estimate. Processing continues with the current spending limit.' })
                    : t('llm_wiki.forecast_warning', { defaultValue: 'The forecast exceeds the spending limit or is over 15% above the initial estimate. Check spending before continuing.' })}
            </p>}
        </div>
    );
}

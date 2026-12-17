import { useTranslation } from 'react-i18next';
import type { ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';
import { useLocaleSettings } from '../../../../shared/i18n/useLocaleSettings';
import type { forecastPause } from './processResourceModel';
import { BudgetExtension } from './BudgetExtension';

interface Props {
    readonly pause: NonNullable<ReturnType<typeof forecastPause>>;
    readonly estimate: ResourceProcessingEstimate;
    readonly busy: boolean;
    readonly error: string;
    readonly authorize: (usd: number) => void;
}

export function ForecastPause({ pause, estimate, busy, error, authorize }: Props) {
    const { t } = useTranslation();
    const { numberLocale } = useLocaleSettings();
    const currency = estimate.display_currency;
    const rate = currency?.usd_rate ?? 1;
    const formatter = new Intl.NumberFormat(numberLocale, { style: 'currency', currency: currency?.code ?? 'USD' });
    const money = (usd: number) => formatter.format(usd * rate);
    const symbol = currency?.symbol ?? '$';
    return (
        <div className="space-y-3 text-sm text-[var(--text-secondary)]">
            <p role="status" className="font-semibold text-[var(--text-primary)]">
                {pause.gap > 0 ? t('llm_wiki.reading_budget_forecast_exceeded', 'Processing paused. The forecast exceeds the spending limit. Increase the budget and continue?')
                    : t('llm_wiki.forecast_covered', 'The budget now covers the forecast. You can resume processing.')}
            </p>
            <dl className="grid grid-cols-[1fr_auto] gap-1 tabular-nums">
                <dt>{t('llm_wiki.counter_spent', 'Spent')}</dt><dd>{money(pause.budget.spent_usd)}</dd>
                <dt>{t('llm_wiki.budget_limit', { currency: symbol, defaultValue: 'Spending limit ({{currency}})' })}</dt><dd>{money(pause.limit)}</dd>
                <dt>{t('llm_wiki.forecast_total', 'Projected total')}</dt><dd>{money(pause.total)}</dd>
            </dl>
            {pause.gap > 0 && <BudgetExtension gapUsd={pause.gap} rate={rate} money={money} currencySymbol={symbol}
                busy={busy} error={error} authorize={authorize} resume />}
        </div>
    );
}

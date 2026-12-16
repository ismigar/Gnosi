import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';

interface Props {
    readonly resume?: boolean;
    readonly gapUsd: number;
    readonly rate: number;
    readonly money: (usd: number) => string;
    readonly currencySymbol: string;
    readonly busy: boolean;
    readonly error: string;
    readonly authorize: (usd: number) => void;
}

type Choice = 'gap' | 'prudent' | 'custom';

export function BudgetExtension({ resume, gapUsd, rate, money, currencySymbol, busy, error, authorize }: Props) {
    const { t } = useTranslation();
    const group = useId();
    const [choice, setChoice] = useState<Choice>('gap');
    const [draft, setDraft] = useState('');
    if (!(gapUsd > 0 && rate > 0 && Number.isFinite(rate) && Number.isFinite(gapUsd))) return null;

    // Round up in display cents, ignoring floating-point noise at cent boundaries.
    const gap = Math.max(1, Math.ceil(Number((gapUsd * rate * 100).toPrecision(14))));
    const prudent = Math.ceil(gap * 6 / 5);
    const custom = /^\d+(?:[.,]\d{1,2})?$/.test(draft.trim())
        ? Math.round(Number(draft.trim().replace(',', '.')) * 100) : 0;
    const cents = { gap, prudent, custom }[choice];
    const max = Math.floor(Number((500 * rate * 100).toPrecision(14)));
    const valid = cents > 0 && cents <= max && (!resume || cents >= gap);
    const usd = (amount: number) => Math.min(500, amount / 100 / rate);
    const label = t('llm_wiki.budget_extend_label', { defaultValue: 'Additional budget ({{currency}})', currency: currencySymbol });
    const options = [
        ['gap', t('llm_wiki.budget_extend_gap', 'Exact gap'), gap],
        ['prudent', t('llm_wiki.budget_extend_prudent', 'Prudent'), prudent],
        ['custom', t('llm_wiki.budget_extend_custom', 'Custom'), null],
    ] as const;
    return (
        <fieldset disabled={busy} className="min-w-0 space-y-2 rounded border border-[var(--border-primary)] p-2.5">
            <legend className="px-1 font-semibold text-[var(--text-primary)]">{label}</legend>
            {options.map(([value, name, amount]) => (
                <label key={value} className="flex items-center gap-2">
                    <input type="radio" name={group} value={value} checked={choice === value}
                        onChange={() => { setChoice(value); }} className="accent-[var(--gnosi-primary)]" />
                    <span>{name}</span>
                    {amount !== null && <span className="ml-auto tabular-nums">{money(amount / 100 / rate)}</span>}
                </label>
            ))}
            {choice === 'custom' && (
                <input aria-label={label} inputMode="decimal" value={draft}
                    onChange={event => { setDraft(event.target.value); }}
                    className="w-full rounded border border-[var(--border-primary)] bg-[var(--bg-primary)] p-1.5 text-[var(--text-primary)]" />
            )}
            <p>{t('llm_wiki.budget_extend_hint', 'The first option covers the estimated shortfall. Prudent adds a 20% margin. The final cost may vary.')}</p>
            {resume && cents > 0 && cents < gap ? <p role="status">{t('llm_wiki.forecast_minimum', {
                defaultValue: 'Choose at least {{amount}} to cover the forecast.', amount: money(gap / 100 / rate),
            })}</p> : !valid && <p role="status">{t('llm_wiki.budget_extend_range', {
                defaultValue: 'Choose a positive amount up to {{max}} with at most two decimal places.', max: money(usd(max)),
            })}</p>}
            <button type="button" disabled={busy || !valid}
                onClick={() => { if (valid && !busy) authorize(usd(cents)); }}
                className="rounded bg-[var(--gnosi-primary)] px-2.5 py-1.5 font-medium text-white disabled:opacity-50">
                {busy ? t('llm_wiki.budget_extend_busy', 'Authorizing…') : resume
                    ? t('llm_wiki.forecast_extend', 'Increase budget and continue')
                    : t('llm_wiki.budget_extend_action', 'Authorize extension')}
                {valid && ' · ' + money(usd(cents))}
            </button>
            {error && <p role="alert" className="text-red-500">{error}</p>}
        </fieldset>
    );
}

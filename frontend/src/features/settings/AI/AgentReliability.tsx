import { useTranslation } from 'react-i18next';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { isJsonRecord, type JsonRecord } from './aiResourcesApi';

function count(value: unknown): number {
    return typeof value === 'number' && Number.isFinite(value) && value >= 0 ? value : 0;
}

function rate(period: JsonRecord, locale: string) {
    const total = count(period.total);
    if (!total) return '—';
    const ok = count(period.ok);
    const percent = new Intl.NumberFormat(locale, { style: 'percent', maximumFractionDigits: 1 }).format(ok / total);
    return [percent, ['(', ok, '/', total, ')'].join('')].join(' ');
}

export function AgentReliability({ dashboard, reload, loading }: {
    readonly dashboard?: JsonRecord | null;
    readonly reload: () => Promise<void>;
    readonly loading: boolean;
}) {
    const { t, i18n } = useTranslation();
    const label = (name: string) => t('agent_reliability.' + name);
    const locale = i18n.resolvedLanguage || 'en';
    const report = isJsonRecord(dashboard?.quality) ? dashboard.quality.reliability : null;
    if (!isJsonRecord(report) || !isJsonRecord(report.current) || !isJsonRecord(report.previous)) return null;
    const { current, previous } = report;
    const causes = isJsonRecord(report.causes) ? Object.entries(report.causes) : [];
    const recent = Array.isArray(report.recent) ? report.recent.filter(isJsonRecord) : [];
    const alerts = Array.isArray(report.alerts) ? report.alerts.filter(isJsonRecord) : [];
    const stats = [
        ['now', rate(current, locale)], ['prior', rate(previous, locale)],
        ['errors', count(current.errors)], ['limited', count(current.limited)], ['unknown', count(current.unknown)],
    ] as const;
    return <fieldset className="ai-history-fieldset">
        <legend>{label('title')}</legend>
        <div className="ai-resources-panel">
            <div className="flex items-center justify-between gap-2">
                <p className="ai-resource-muted">{label('help')}</p>
                <RefreshButton disabled={loading} onClick={() => { void reload(); }} />
            </div>
            <div className="flex flex-wrap gap-2">
                {stats.map(([key, value]) => <article key={key} className="ai-resource-card flex-1">
                    <div className="ai-resource-card__main">
                        <span className="ai-resource-card__copy"><span>{label(key)}</span><strong>{value}</strong></span>
                    </div>
                </article>)}
            </div>
            {alerts.length > 0 && <div role="alert" className="ai-resource-alert">
                <strong>{label('trend_title')}</strong>
                {alerts.map(item => <p key={[item.dimension, item.label].join('/')}>
                    {label('trend_' + String(item.dimension))} · <code>{String(item.label)}</code>
                    {' · '}{count(item.prior)}/10 → {count(item.recent)}/10
                </p>)}
            </div>}
            <details>
                <summary>{label('details')}</summary>
                <p className="ai-resource-muted">{label('range')}</p>
                <p>{['recovered', 'reused', 'verified_writes', 'disconnected'].map(key =>
                    [label(key), count(report[key])].join(' · ')).join('  /  ')}</p>
                {causes.length === 0 ? <p>{label('none')}</p> : <>
                    <h4>{label('causes')}</h4>
                    <p>{causes.map(([key, value]) => [label(key), count(value)].join(' · ')).join('  /  ')}</p>
                    <h4>{label('recent')}</h4>
                    <p className="ai-resource-muted">{label('compare')}</p>
                    <div className="ai-resource-list">
                        {recent.map((item, index) => {
                            const changes = Array.isArray(item.changed) ? item.changed.filter((k): k is string => typeof k === 'string') : [];
                            const comparison = item.compared === true ? changes.map(label).join(', ') || label('same') : label('baseline');
                            return <article className="ai-resource-card" key={[item.when, index].join('-')}>
                                <div className="ai-resource-card__main">
                                    <span className="ai-resource-card__copy">
                                        <strong>{label(String(item.reason))} · {new Date(count(item.when) * 1000).toLocaleString(locale)}</strong>
                                        <span>{label('phase')} · {label('phases.' + String(item.phase))} · <code>{String(item.operation)}</code></span>
                                        <span>{label('changes')} · {comparison}</span>
                                        {typeof item.code === 'string' && item.code && <code>{item.code}</code>}
                                    </span>
                                </div>
                            </article>;
                        })}
                    </div>
                </>}
            </details>
        </div>
    </fieldset>;
}

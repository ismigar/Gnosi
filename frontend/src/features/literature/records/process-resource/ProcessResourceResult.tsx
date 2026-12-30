import { pdfCheckReason } from './pdfCheckReason';
import { AlertTriangle, CheckCircle2, ChevronRight } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { ResourceProcessingJob } from '../../../../shared/api/resource-processing';

const AUTO_EXPAND_LIMIT = 5;

interface SummaryMetric {
    readonly key: string;
    readonly label: string;
    readonly tone?: 'warning';
    readonly value: number;
}

function ResultListItems({ items }: { readonly items: readonly string[] }) {
    return (
        <ol className="max-h-48 overflow-y-auto border-t border-[var(--border-primary)]/70 divide-y divide-[var(--border-primary)]/50 text-xs text-[var(--text-secondary)]">
            {items.map((item, index) => (
                <li
                    key={`${String(index)}-${item}`}
                    className="flex items-baseline gap-2 px-3 py-1.5 leading-relaxed [overflow-wrap:anywhere]"
                >
                    <span
                        aria-hidden="true"
                        className="shrink-0 text-[10px] tabular-nums text-[var(--text-secondary)]/60 select-none"
                    >
                        {index + 1}.
                    </span>
                    <span className="min-w-0 flex-1">{item}</span>
                </li>
            ))}
        </ol>
    );
}

function ResultListSection({
    items,
    label,
    tone,
}: {
    readonly items: readonly string[];
    readonly label: string;
    readonly tone?: 'warning';
}) {
    if (items.length === 0) return null;
    const countBadge = (
        <span
            className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium tabular-nums ${
                tone === 'warning'
                    ? 'bg-amber-500/15 text-[var(--status-warning)]'
                    : 'bg-[var(--bg-secondary)] text-[var(--text-secondary)]'
            }`}
        >
            {items.length}
        </span>
    );

    if (items.length <= AUTO_EXPAND_LIMIT) {
        return (
            <div className="rounded-md border border-[var(--border-primary)]/80 bg-[var(--bg-primary)]/70">
                <div className="flex items-center gap-2 px-2.5 py-2 text-xs font-semibold text-[var(--text-primary)]">
                    <span className="min-w-0 flex-1 truncate">{label}</span>
                    {countBadge}
                </div>
                <ResultListItems items={items} />
            </div>
        );
    }

    return (
        <details className="group rounded-md border border-[var(--border-primary)]/80 bg-[var(--bg-primary)]/70">
            <summary className="flex cursor-pointer list-none items-center gap-2 rounded-md px-2.5 py-2 text-xs font-semibold text-[var(--text-primary)] select-none hover:bg-[var(--bg-secondary)]/60 [&::-webkit-details-marker]:hidden">
                <ChevronRight
                    aria-hidden="true"
                    className="shrink-0 text-[var(--text-secondary)] transition-transform duration-150 group-open:rotate-90"
                    size={14}
                />
                <span className="min-w-0 flex-1 truncate">{label}</span>
                {countBadge}
            </summary>
            <ResultListItems items={items} />
        </details>
    );
}

export function ProcessResourceResult({ job, historical = false }: { readonly historical?: boolean; readonly job: ResourceProcessingJob | null }) {
    const { t } = useTranslation();
    const translate = (key: string, defaultValue: string): string => t(`llm_wiki.${key}`, { defaultValue });
    const created = job?.created ?? [];
    const updated = job?.updated ?? [];
    const warnings = [...new Set(job?.warnings ?? [])].map(warning => {
        // The service also persists this text in historical publication reports.
        if (warning === 'Replacement incomplete. Existing notes were retained for review.') {
            return translate('replacement_incomplete', 'Replacement incomplete. Gnosi kept the original notes for review.');
        }
        const reason = pdfCheckReason(warning, t);
        return reason ? [reason, ...warning.split(' · ').slice(1)].join(' · ') : warning;
    });
    const publishedWithWarnings = job?.published_with_warnings === true;
    const showResultWarning = publishedWithWarnings || warnings.length > 0;
    const ResultIcon = showResultWarning ? AlertTriangle : CheckCircle2;

    const metrics: SummaryMetric[] = [];
    if (created.length > 0) {
        metrics.push({ key: 'created', label: translate('created', 'Created'), value: created.length });
    }
    if (updated.length > 0) {
        metrics.push({ key: 'updated', label: translate('updated', 'Enriched'), value: updated.length });
    }
    if (publishedWithWarnings && typeof job.pending_notes === 'number') {
        metrics.push({
            key: 'pending',
            label: translate('published_pending_notes', 'Notes pending verification'),
            tone: job.pending_notes > 0 ? 'warning' : undefined,
            value: job.pending_notes,
        });
    }
    if (publishedWithWarnings && typeof job.omitted_notes === 'number') {
        metrics.push({
            key: 'omitted',
            label: translate('published_omitted_notes', 'Notes not published'),
            value: job.omitted_notes,
        });
    }

    const result = (
        <div
            className={`rounded-lg border p-3.5 space-y-3 ${
                showResultWarning
                    ? 'border-[var(--status-warning)]/60 bg-amber-500/5'
                    : 'border-green-500/30 bg-green-500/5'
            }`}
        >
            <div className="flex items-start gap-2.5">
                <ResultIcon
                    aria-hidden="true"
                    className={`shrink-0 mt-0.5 ${showResultWarning ? 'text-[var(--status-warning)]' : 'text-green-500'}`}
                    size={18}
                />
                <div className="min-w-0 flex-1">
                    <div className="text-sm font-semibold text-[var(--text-primary)]">
                        {publishedWithWarnings
                            ? translate('published_with_warnings_title', 'Published with warnings')
                            : translate(
                                warnings.length ? 'done_with_warnings' : 'done_title',
                                warnings.length ? 'Saved with observations to review' : 'Resource processed',
                            )}
                    </div>
                    {publishedWithWarnings && !historical ? (
                        <p className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">
                            {translate(
                                'resume_published_review_hint',
                                'Resume the remaining verification when ready. This uses AI and keeps the existing notes.',
                            )}
                        </p>
                    ) : null}
                </div>
            </div>

            {metrics.length > 0 ? (
                <dl className={`grid gap-2 ${metrics.length > 1 ? 'grid-cols-2' : 'grid-cols-1'}`}>
                    {metrics.map(metric => (
                        <div
                            key={metric.key}
                            className="rounded-md border border-[var(--border-primary)]/70 bg-[var(--bg-secondary)]/60 px-2.5 py-2"
                        >
                            <dt className="text-[11px] leading-tight text-[var(--text-secondary)]">
                                {metric.label}
                            </dt>
                            <dd
                                className={`mt-0.5 text-base font-semibold tabular-nums ${
                                    metric.tone === 'warning'
                                        ? 'text-[var(--status-warning)]'
                                        : 'text-[var(--text-primary)]'
                                }`}
                            >
                                {metric.value}
                            </dd>
                        </div>
                    ))}
                </dl>
            ) : null}

            {(created.length > 0 || updated.length > 0 || warnings.length > 0) ? (
                <div className="space-y-2">
                    <ResultListSection
                        items={created}
                        label={translate('created', 'Created')}
                    />
                    <ResultListSection
                        items={updated}
                        label={translate('updated', 'Enriched')}
                    />
                    <ResultListSection
                        items={warnings}
                        label={translate('reading_warnings', 'Reading observations')}
                        tone="warning"
                    />
                </div>
            ) : null}
        </div>
    );

    return historical ? (
        <details className="text-xs text-[var(--text-secondary)]">
            <summary className="cursor-pointer py-1 font-medium text-[var(--text-primary)]">
                {translate('publication_history', 'Previous publication and warnings at that time')}
            </summary>
            <div className="mt-2">{result}</div>
        </details>
    ) : result;
}

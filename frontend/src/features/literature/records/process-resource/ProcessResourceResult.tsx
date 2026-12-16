import { pdfCheckReason } from './pdfCheckReason';
import { AlertTriangle, CheckCircle2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { ResourceProcessingJob } from '../../../../shared/api/resource-processing';

export function ProcessResourceResult({ job, historical = false }: { readonly historical?: boolean; readonly job: ResourceProcessingJob | null }) {
    const { t } = useTranslation();
    const translate = (key: string, defaultValue: string): string => t(`llm_wiki.${key}`, { defaultValue });
    const created = job?.created ?? [];
    const updated = job?.updated ?? [];
    const warnings = [...new Set(job?.warnings ?? [])].map(warning => {
        const reason = pdfCheckReason(warning, t);
        return reason ? [reason, ...warning.split(' · ').slice(1)].join(' · ') : warning;
    });
    const publishedWithWarnings = job?.published_with_warnings === true;
    const showResultWarning = publishedWithWarnings || warnings.length > 0;
    const ResultIcon = showResultWarning ? AlertTriangle : CheckCircle2;
    const result = (
            <div className={`flex items-start gap-3 rounded-lg border p-3 ${showResultWarning ? 'border-[var(--status-warning)]' : 'border-green-500/30 bg-green-500/5'}`}>
                <ResultIcon
                    className={`shrink-0 mt-0.5 ${showResultWarning ? 'text-[var(--status-warning)]' : 'text-green-500'}`}
                    size={18}
                />
                <div className="text-xs text-[var(--text-secondary)]">
                    <div className="text-sm font-semibold text-[var(--text-primary)] mb-1">
                        {publishedWithWarnings
                            ? translate('published_with_warnings_title', 'Published with warnings')
                            : translate(
                                warnings.length ? 'done_with_warnings' : 'done_title',
                                warnings.length ? 'Saved with observations to review' : 'Resource processed',
                            )}
                    </div>
                    {publishedWithWarnings && typeof job.pending_notes === 'number' ? (
                        <div>{translate('published_pending_notes', 'Notes pending verification')}: {job.pending_notes}</div>
                    ) : null}
                    {publishedWithWarnings && typeof job.omitted_notes === 'number' ? (
                        <div>{translate('published_omitted_notes', 'Notes not published')}: {job.omitted_notes}</div>
                    ) : null}
                    {publishedWithWarnings && !historical ? (
                        <p className="mt-2">{translate('resume_published_review_hint',
                            'Resume the remaining verification when ready. This uses AI and keeps the existing notes.')}</p>
                    ) : null}
                    {created.length > 0 ? (
                        <div>
                            {translate('created', 'Created')}: {created.join(', ')}
                        </div>
                    ) : null}
                    {updated.length > 0 ? (
                        <div>
                            {translate('updated', 'Enriched')}: {updated.join(', ')}
                        </div>
                    ) : null}
                    {warnings.length > 0 ? (
                        <div className="mt-2">
                            <div className="font-semibold">
                                {translate('reading_warnings', 'Reading observations')}
                            </div>
                            <ul className="list-disc pl-4">
                                {warnings.map((warning, index) => (
                                    <li key={`${String(index)}-${warning}`}>{warning}</li>
                                ))}
                            </ul>
                        </div>
                    ) : null}
                </div>
            </div>
    );
    return historical ? <details className="text-xs text-[var(--text-secondary)]">
        <summary className="cursor-pointer">{translate('publication_history', 'Previous publication and warnings at that time')}</summary>
        {result}
    </details> : result;
}

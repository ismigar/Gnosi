import { AlertTriangle } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';

type Checks = NonNullable<ResourceProcessingEstimate['pending_verifications']>;

export function PendingVerifications({ checks, publishing }: { checks: Checks; publishing: boolean }) {
    const { t } = useTranslation();
    return (
        <section role="status" className="space-y-2 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3 text-[var(--text-primary)] [overflow-wrap:anywhere]">
            <h3 className="flex items-center gap-2 font-semibold">
                <AlertTriangle size={16} aria-hidden="true" className="shrink-0 text-amber-600 dark:text-amber-400" />
                {t('llm_wiki.pending_verifications', { defaultValue: 'Pending verifications ({{total}})', total: checks.length })}
            </h3>
            {publishing && <p>{t('llm_wiki.pending_publish_notice', {
                defaultValue: 'If you publish now, verification will remain incomplete. No additional AI calls will be made.',
            })}</p>}
            <ol className="space-y-2">
                {checks.map(({ fragment, page, paragraph, section, excerpt, reason }, index) => {
                    const location = [
                        fragment && t('llm_wiki.pending_fragment', { defaultValue: 'Fragment {{value}}', value: fragment }),
                        page && t('llm_wiki.pending_page', { defaultValue: 'Page {{value}}', value: page }),
                        paragraph && t('llm_wiki.pending_paragraph', { defaultValue: 'Paragraph {{value}}', value: paragraph }),
                        section,
                    ].filter(Boolean).join(' · ');
                    const pdf = reason.includes('cannot be located as one complete, unambiguous highlight');
                    return (
                        <li key={index} className="space-y-1 border-t border-amber-500/30 pt-2">
                            <p className="font-semibold">{location || t('llm_wiki.pending_location_unknown', { defaultValue: 'Location unavailable' })}</p>
                            {excerpt && <blockquote className="text-[var(--text-secondary)]" dir="auto">“{excerpt}”</blockquote>}
                            <p>{pdf ? t('llm_wiki.pending_pdf_match', {
                                defaultValue: 'Gnosi could not find a single exact match for the quotation to highlight it in the PDF.',
                            }) : reason || t('llm_wiki.pending_reason_unknown', { defaultValue: 'Verification has not finished for this passage.' })}</p>
                        </li>
                    );
                })}
            </ol>
        </section>
    );
}

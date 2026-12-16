import { useTranslation } from 'react-i18next';
import type { ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';

type Steps = NonNullable<ResourceProcessingEstimate['pending_review_steps']>;

export function PendingReviewSteps({ steps }: { readonly steps: Steps }) {
    const { t } = useTranslation();
    const labels = {
        overview: t('llm_wiki.pending_overview', 'Source overview'),
        joint_map: t('llm_wiki.pending_joint_map', 'Combined map of notes'),
        review: t('llm_wiki.pending_review', 'Joint review of the notes'),
        audit: t('llm_wiki.pending_audit', 'Independent passage verification'),
        synthesis: t('llm_wiki.pending_synthesis', 'Final synthesis of the independent review'),
        publication: t('llm_wiki.pending_publication', 'Update the publication with the saved review'),
    };
    return <section className="space-y-2 rounded-lg border border-[var(--status-warning)] p-3 text-[var(--text-primary)]">
        <h3 className="font-semibold">{t('llm_wiki.pending_now', 'Published with warnings · Remaining work')}</h3>
        <ul className="list-disc pl-4">{steps.map(step => <li key={step}>{labels[step]}</li>)}</ul>
        {steps.length === 1 && steps[0] === 'synthesis' && (
            <p>{t('llm_wiki.synthesis_scope', 'No passages need verification. AI will use the saved reviews to produce the final synthesis without rereading the book.')}</p>
        )}
    </section>;
}

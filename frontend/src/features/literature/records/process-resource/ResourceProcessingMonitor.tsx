import { BusySpinner, ProgressBar } from '../../../../shared/ui/loading/ActivityIndicator';
import { useEffect, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Maximize2, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useModalKeyboard } from '../../../../shared/hooks/useModalKeyboard';
import { useProcessResourceController } from './useProcessResourceController';
import { ProcessResourceModalView } from './ProcessResourceModalView';
import { getProcessPhase, getProgressPercent } from './processResourceModel';
import { dismissResourceProcessingTask, resetResourceProcessingTasks, useResourceProcessingTasks, type ResourceProcessingTask } from './resourceProcessingTasks';
import { ReadingQueuePanel } from './ReadingQueuePanel';
import { useReadingQueue } from './useReadingQueue';
import './resource-processing-monitor.css';

function ProcessingDetails({ task, onClose }: { readonly task: ResourceProcessingTask; readonly onClose: () => void }) {
    const controller = useProcessResourceController({ isOpen: true, keepBackground: true,
        noteId: task.noteId, sourceTableId: task.sourceTableId, title: task.title, onClose });
    const modalRef = useRef<HTMLDivElement>(null);
    useModalKeyboard({ containerRef: modalRef, isOpen: true, onClose, trapFocus: true });
    return <ProcessResourceModalView estimate={controller.estimate} estimateError={controller.estimateError}
        budgetLimit={controller.budgetLimit} onBudgetLimit={controller.setBudgetLimit}
        extendingBudget={controller.extendingBudget} extendBudgetError={controller.extendBudgetError}
        onExtendBudget={(additionalUsd) => { void controller.extendBudget(additionalUsd); }}
        granularity={controller.granularity} onGranularity={controller.setGranularity}
        canStart={controller.canStart}
        canPublishSaved={controller.canPublishSaved} onPublishSaved={() => { void controller.publishSaved(); }}
        canPublishWithWarnings={controller.canPublishWithWarnings} onPublishWithWarnings={controller.publishWithWarnings}
        error={task.error} force={controller.force} fresh={controller.fresh} onReprocess={controller.reprocess} job={task.job} modalRef={modalRef}
        onCancel={onClose} onDismiss={onClose} onStart={() => { void controller.start(); }}
        state={task.state} title={task.title} />;
}

function ProcessingCard({ task, onOpen }: { readonly task: ResourceProcessingTask; readonly onOpen: () => void }) {
    const { t } = useTranslation();
    const phase = getProcessPhase(task.job);
    const progress = getProgressPercent(task.job);
    const running = task.state === 'running';
    const publishedWithWarnings = task.state === 'done' && task.job?.published_with_warnings === true;
    const needsReview = publishedWithWarnings || (task.job?.warnings?.length ?? 0) > 0;
    const Icon = task.state === 'done' && !needsReview ? CheckCircle2 : AlertTriangle;
    const status = running ? t(`llm_wiki.phase_${phase.key}`, phase.defaultLabel)
        : publishedWithWarnings ? t('llm_wiki.published_with_warnings_title', 'Published with warnings')
            : task.state === 'done' ? needsReview ? t('llm_wiki.done_with_warnings', 'Saved with observations to review') : t('llm_wiki.done_title', 'Resource processed')
            : task.job?.error === 'reading_budget_forecast_exceeded' ? t('llm_wiki.forecast_paused', 'Paused · Review budget')
            : t('llm_wiki.background_error', 'Processing needs attention');
    return <article className="resource-processing-card">
        <button type="button" className="resource-processing-card-open" onClick={onOpen}
            aria-label={t('llm_wiki.background_open', { defaultValue: 'Show processing details: {{title}}', title: task.title || t('llm_wiki.modal_title') })}>
            {running ? (progress === null && <BusySpinner size={18} className="text-[var(--gnosi-primary)]" />)
                : <Icon size={18} aria-hidden="true" className={task.state === 'done' && !needsReview ? 'text-green-500' : 'text-[var(--status-warning)]'} />}
            <span className="resource-processing-card-content">
                <span className="resource-processing-card-title">{task.title || t('llm_wiki.modal_title', 'Process resource into the Brain')}</span>
                <span className="resource-processing-card-status" role="status">{status}</span>
                {(task.job?.chunks_total ?? 0) > 0 && <span className="resource-processing-card-status">
                    {t('llm_wiki.fragments_progress', { defaultValue: '{{count}} of {{total}} fragments completed', count: task.job?.chunks_done ?? 0, total: task.job?.chunks_total ?? 0 })}
                </span>}
                {(task.job?.pending_passages ?? 0) > 0 && <span className="resource-processing-card-status">
                    {t('llm_wiki.reading_pending_count', { defaultValue: '{{count}} passages awaiting review', count: task.job?.pending_passages ?? 0 })}
                </span>}
                {running && progress !== null && <ProgressBar className="mt-1" value={progress} label={status} />}
            </span>
            <Maximize2 size={14} aria-hidden="true" />
        </button>
        {!running && <button type="button" className="gnosi-close-btn" onClick={() => { dismissResourceProcessingTask(task.id, true); }}
            aria-label={t('llm_wiki.background_dismiss', { defaultValue: 'Dismiss processing result: {{title}}', title: task.title || t('llm_wiki.modal_title') })}><X /></button>}
    </article>;
}

export function ResourceProcessingMonitor() {
    const { t } = useTranslation();
    const tasks = useResourceProcessingTasks();
    const [selectedId, setSelectedId] = useState<string | null>(null);
    const selected = tasks.find(task => task.id === selectedId && task.background);
    const controls = useReadingQueue(tasks.some(task => task.state === 'running'), true);
    const queue = controls.queue;
    const background = tasks.filter(task => task.background && !(task.job?.phase === 'queued'
        && queue?.items.some(item => item.item_id === task.noteId && item.source_table_id === (task.sourceTableId ?? task.job?.source_table_id))));
    const showQueue = Boolean(queue?.items.length || queue?.paused);
    const visibleItems = queue?.items.filter(item => item.state !== 'running' || !background.some(task =>
        task.state === 'running' && task.noteId === item.item_id && (task.sourceTableId ?? task.job?.source_table_id) === item.source_table_id));
    // The shell remounts this monitor on Vault or account changes, never on navigation.
    useEffect(() => () => { resetResourceProcessingTasks(); }, []);
    return <>
        {(showQueue || background.length > 0) && <section className="resource-processing-monitor" aria-label={t('llm_wiki.background_title', 'Resource processing')}>
            {background.filter(task => task.state === 'running').map(task =>
                <ProcessingCard key={task.id} task={task} onOpen={() => { setSelectedId(task.id); }} />)}
            {showQueue && queue && visibleItems && <div className="resource-processing-card">
                <ReadingQueuePanel controls={{ ...controls, queue: { ...queue, items: visibleItems } }} />
            </div>}
            {background.filter(task => task.state !== 'running').map(task =>
                <ProcessingCard key={task.id} task={task} onOpen={() => { setSelectedId(task.id); }} />)}
        </section>}
        {selected && <ProcessingDetails task={selected} onClose={() => { setSelectedId(null); }} />}
    </>;
}

import { BusySpinner, ProgressBar } from '../../../../shared/ui/loading/ActivityIndicator';
import { type CSSProperties, useEffect, useId, useRef, useState } from 'react';
import { AlertTriangle, CheckCircle2, Maximize2, Pause, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { TFunction } from 'i18next';
import type { ReadingQueue } from '../../../../shared/api/reading-queue';
import { announceFloatingPanelOpen, useExclusiveFloatingPanel } from '../../../../shared/hooks/useExclusiveFloatingPanel';
import { useModalKeyboard } from '../../../../shared/hooks/useModalKeyboard';
import { useProcessResourceController } from './useProcessResourceController';
import { ProcessResourceModalView } from './ProcessResourceModalView';
import { getProcessPhase, getProgressPercent } from './processResourceModel';
import { dismissResourceProcessingTask, resetResourceProcessingTasks, useResourceProcessingTasks, type ResourceProcessingTask } from './resourceProcessingTasks';
import { ReadingQueuePanel } from './ReadingQueuePanel';
import { useReadingQueue } from './useReadingQueue';
import './resource-processing-monitor.css';

type DonutTone = 'running' | 'attention' | 'done' | 'paused';
type RingStyle = CSSProperties & { readonly '--value': number };

interface MonitorSummary {
    readonly tone: DonutTone;
    readonly progress: number | null;
    readonly ringValue: number;
    readonly indeterminate: boolean;
    readonly hasAttention: boolean;
    readonly itemCount: number;
    readonly label: string;
}

function taskNeedsAttention(task: ResourceProcessingTask): boolean {
    if (task.state === 'error') return true;
    return task.state === 'done' && (task.job?.published_with_warnings === true || (task.job?.warnings?.length ?? 0) > 0);
}

function summarizeMonitor(
    background: readonly ResourceProcessingTask[],
    queue: ReadingQueue | null | undefined,
    visibleQueueCount: number,
    t: TFunction,
): MonitorSummary {
    const running = background.filter(task => task.state === 'running');
    const attention = background.filter(taskNeedsAttention);
    const budgetExhausted = Boolean(queue && queue.limit_usd != null && queue.spent_usd >= queue.limit_usd);
    const queueFailed = queue?.items.some(item => item.state === 'error' || item.state === 'interrupted');
    const hasAttention = attention.length > 0 || budgetExhausted || Boolean(queueFailed);
    const queueRunning = queue?.items.some(item => item.state === 'running');
    const queueWaiting = !queue?.paused && queue?.items.some(item => item.state === 'waiting');
    const itemCount = background.length + visibleQueueCount;
    const baseTitle = t('llm_wiki.background_title', 'Resource processing');

    if (running.length > 0 || queueRunning) {
        const values = running
            .map(task => getProgressPercent(task.job))
            .filter((value): value is number => value !== null);
        const progress = values.length > 0 ? Math.round(values.reduce((sum, value) => sum + value, 0) / values.length) : null;
        const label = progress !== null
            ? t('llm_wiki.monitor_donut_progress', { defaultValue: '{{title}}: {{percent}}%', title: baseTitle, percent: progress })
            : t('llm_wiki.monitor_donut_running', { defaultValue: '{{title}}: in progress', title: baseTitle });
        return { tone: 'running', progress, ringValue: progress ?? 28, indeterminate: progress === null, hasAttention, itemCount, label };
    }
    if (hasAttention) {
        return {
            tone: 'attention', progress: null, ringValue: 100, indeterminate: false, hasAttention: true, itemCount,
            label: t('llm_wiki.monitor_donut_attention', { defaultValue: '{{title}}: needs attention', title: baseTitle }),
        };
    }
    if (queueWaiting) {
        return {
            tone: 'running', progress: null, ringValue: 28, indeterminate: true, hasAttention: false, itemCount,
            label: t('llm_wiki.monitor_donut_running', { defaultValue: '{{title}}: in progress', title: baseTitle }),
        };
    }
    if (queue?.paused || queue?.items.some(item => item.state === 'paused')) {
        return {
            tone: 'paused', progress: null, ringValue: 100, indeterminate: false, hasAttention: false, itemCount,
            label: t('llm_wiki.queue_stopped', 'Queue paused'),
        };
    }
    return {
        tone: 'done', progress: 100, ringValue: 100, indeterminate: false, hasAttention: false, itemCount,
        label: t('llm_wiki.monitor_donut_done', { defaultValue: '{{title}}: completed', title: baseTitle }),
    };
}

function ProcessingDonut({
    summary,
    expanded,
    panelId,
    onToggle,
}: {
    readonly summary: MonitorSummary;
    readonly expanded: boolean;
    readonly panelId: string;
    readonly onToggle: () => void;
}) {
    const ringStyle: RingStyle = { '--value': summary.ringValue };
    return <button
        type="button"
        className={`resource-processing-donut resource-processing-donut--${summary.tone}`}
        aria-expanded={expanded}
        aria-controls={panelId}
        aria-label={summary.label}
        title={summary.label}
        onClick={onToggle}
    >
        <progress
            className={`resource-processing-donut-ring${summary.indeterminate ? ' resource-processing-donut-ring--indeterminate' : ''}`}
            value={summary.ringValue}
            max={100}
            aria-hidden="true"
            style={ringStyle}
        />
        <span className="resource-processing-donut-center" aria-hidden="true">
            {summary.tone === 'attention' ? <AlertTriangle size={15} />
                : summary.tone === 'done' ? <CheckCircle2 size={15} />
                : summary.tone === 'paused' ? <Pause size={14} />
                : summary.progress !== null ? <span className="resource-processing-donut-percent">{summary.progress}%</span>
                : <span className="resource-processing-donut-percent">…</span>}
        </span>
        {summary.hasAttention && summary.tone === 'running' && <span className="resource-processing-donut-alert" aria-hidden="true" />}
        {summary.itemCount > 1 && <span className="resource-processing-donut-badge" aria-hidden="true">{summary.itemCount}</span>}
    </button>;
}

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
    const [expanded, setExpanded] = useState(false);
    const monitorRef = useRef<HTMLElement>(null);
    const panelId = useId();
    const selected = tasks.find(task => task.id === selectedId && task.background);
    const controls = useReadingQueue(tasks.some(task => task.state === 'running'), true);
    const queue = controls.queue;
    const background = tasks.filter(task => task.background && !(task.job?.phase === 'queued'
        && queue?.items.some(item => item.item_id === task.noteId && item.source_table_id === (task.sourceTableId ?? task.job?.source_table_id))));
    const showQueue = Boolean(queue?.items.length || queue?.paused);
    const visibleItems = queue?.items.filter(item => item.state !== 'running' || !background.some(task =>
        task.state === 'running' && task.noteId === item.item_id && (task.sourceTableId ?? task.job?.source_table_id) === item.source_table_id));
    const hasActivity = showQueue || background.length > 0;
    const isExpanded = expanded && hasActivity;
    const summary = hasActivity ? summarizeMonitor(background, queue, visibleItems?.length ?? 0, t) : null;

    useExclusiveFloatingPanel('resource-processing', isExpanded, setExpanded);

    useEffect(() => {
        if (!isExpanded || selected) return undefined;
        const onPointerDown = (event: PointerEvent): void => {
            if (monitorRef.current && event.target instanceof Node && !monitorRef.current.contains(event.target)) {
                setExpanded(false);
            }
        };
        const onKeyDown = (event: KeyboardEvent): void => {
            if (event.key === 'Escape') setExpanded(false);
        };
        document.addEventListener('pointerdown', onPointerDown);
        document.addEventListener('keydown', onKeyDown);
        return () => {
            document.removeEventListener('pointerdown', onPointerDown);
            document.removeEventListener('keydown', onKeyDown);
        };
    }, [isExpanded, selected]);

    // The shell remounts this monitor on Vault or account changes, never on navigation.
    useEffect(() => () => { resetResourceProcessingTasks(); }, []);

    const toggleExpanded = (): void => {
        setExpanded(current => {
            const next = !(current && hasActivity);
            if (next) announceFloatingPanelOpen('resource-processing');
            return next;
        });
    };

    const openDetails = (taskId: string): void => {
        setExpanded(false);
        setSelectedId(taskId);
    };

    return <>
        {hasActivity && summary && <section ref={monitorRef} className="resource-processing-monitor" aria-label={t('llm_wiki.background_title', 'Resource processing')}>
            {isExpanded && <div id={panelId} className="resource-processing-popover">
                <header className="resource-processing-popover-header">
                    <span className="resource-processing-popover-title">{t('llm_wiki.background_title', 'Resource processing')}</span>
                    <button type="button" className="gnosi-close-btn" onClick={() => { setExpanded(false); }}
                        aria-label={t('common.close', 'Close')}><X /></button>
                </header>
                <div className="resource-processing-popover-body">
                    {background.filter(task => task.state === 'running').map(task =>
                        <ProcessingCard key={task.id} task={task} onOpen={() => { openDetails(task.id); }} />)}
                    {showQueue && queue && visibleItems && <div className="resource-processing-card">
                        <ReadingQueuePanel controls={{ ...controls, queue: { ...queue, items: visibleItems } }} />
                    </div>}
                    {background.filter(task => task.state !== 'running').map(task =>
                        <ProcessingCard key={task.id} task={task} onOpen={() => { openDetails(task.id); }} />)}
                </div>
            </div>}
            <ProcessingDonut summary={summary} expanded={isExpanded} panelId={panelId} onToggle={toggleExpanded} />
        </section>}
        {selected && <ProcessingDetails task={selected} onClose={() => { setSelectedId(null); }} />}
    </>;
}

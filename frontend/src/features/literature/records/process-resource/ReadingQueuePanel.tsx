import { useState } from 'react';
import { ArrowDown, ArrowUp, ChevronDown, ChevronRight, Pause, Play, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type { QueueCommand, ReadingQueue } from '../../../../shared/api/reading-queue';
import { useReadingQueue } from './useReadingQueue';

type QueueControls = ReturnType<typeof useReadingQueue>;
type Item = ReadingQueue['items'][number];

function QueueSettings({ queue, change }: { readonly queue: ReadingQueue; readonly change: QueueControls['change'] }) {
    const { t } = useTranslation();
    const field = 'w-24 rounded border border-[var(--border-primary)] bg-[var(--bg-primary)] px-2 py-1 text-right tabular-nums';
    const [expanded, setExpanded] = useState(false);
    const Chevron = expanded ? ChevronDown : ChevronRight;
    return <div>
        <button type="button" className="flex items-center gap-1 cursor-pointer text-[var(--text-secondary)]"
            aria-expanded={expanded} onClick={() => { setExpanded(!expanded); }}>
            <Chevron size={14} aria-hidden="true" />
            {t('llm_wiki.queue_settings', 'Queue settings')}
        </button>
        <form hidden={!expanded} className="mt-2 space-y-2" key={JSON.stringify([queue.concurrency, queue.limit_usd])} onSubmit={event => {
            event.preventDefault();
            const data = new FormData(event.currentTarget);
            const limit = data.get('limit');
            void change({ action: 'configure', concurrency: Number(data.get('workers')), limit_usd: limit ? Number(limit) : null });
        }}>
            <label className="flex items-center justify-between gap-2">
                {t('llm_wiki.queue_workers', 'Simultaneous resources')}
                <input className={field} name="workers" type="number" min={1} max={8} required defaultValue={queue.concurrency} />
            </label>
            <label className="flex items-center justify-between gap-2">
                {t('llm_wiki.queue_limit', 'Cumulative limit (USD)')}
                <input className={field} name="limit" type="number" min="0.01" step="0.01"
                    placeholder={t('llm_wiki.queue_unlimited', 'No limit')} defaultValue={queue.limit_usd ?? ''} />
            </label>
            <p className="text-[var(--text-secondary)]">{t('llm_wiki.queue_help', 'Leave blank to remove the queue limit. Individual resource limits still apply.')}</p>
            <button type="submit" className="btn-gnosi btn-gnosi-primary">{t('llm_wiki.queue_save', 'Save queue settings')}</button>
        </form>
    </div>;
}

function QueueRow({ item, change, first, last }: {
    readonly item: Item; readonly change: QueueControls['change']; readonly first: boolean; readonly last: boolean;
}) {
    const { t } = useTranslation();
    const paused = item.state === 'paused';
    const pending = paused || item.state === 'waiting';
    const label = item.state === 'running' ? t('llm_wiki.queue_running', 'Processing')
        : paused ? t('llm_wiki.queue_paused', 'Paused')
            : pending ? t('llm_wiki.phase_queued', 'Waiting in queue')
                : t('llm_wiki.queue_interrupted', 'Stopped. Open the resource to review it.');
    const control = (action: QueueCommand['action'], title: string, Icon: typeof Play, disabled = false) =>
        <button type="button" className="gnosi-close-btn disabled:opacity-40" disabled={disabled}
            title={title} aria-label={`${title}: ${item.title}`}
            onClick={() => { void change({ action, item_id: item.item_id, source_table_id: item.source_table_id }); }}>
            <Icon size={15} aria-hidden="true" />
        </button>;
    return <li className="flex items-center gap-1 border-t border-[var(--border-primary)] py-2">
        <span className="resource-processing-card-content">
            <span className="resource-processing-card-title" title={item.title}>{item.title}</span>
            <span className="resource-processing-card-status">{label}</span>
        </span>
        {pending && <>
            {control('up', t('llm_wiki.queue_up', 'Move earlier'), ArrowUp, first)}
            {control('down', t('llm_wiki.queue_down', 'Move later'), ArrowDown, last)}
            {paused ? control('resume', t('llm_wiki.queue_resume', 'Resume'), Play)
                : control('pause', t('llm_wiki.queue_pause', 'Pause'), Pause)}
        </>}
        {item.state !== 'running' && control('remove', t('llm_wiki.queue_remove', 'Remove from queue'), X)}
    </li>;
}

export function ReadingQueuePanel({ controls, preflight = false }: { readonly controls: QueueControls; readonly preflight?: boolean }) {
    const { t } = useTranslation();
    const { queue, change, busy, failed } = controls;
    if (!queue) return null;
    const pending = queue.items.filter(item => item.state === 'waiting' || item.state === 'paused');
    return <fieldset disabled={busy} className="min-w-0 w-full space-y-2 p-3 text-xs text-[var(--text-primary)]">
        <div className="flex items-center gap-2 justify-between">
            <strong>{queue.paused ? t('llm_wiki.queue_stopped', 'Queue paused') : t('llm_wiki.queue_title', 'Resource queue')}</strong>
            <button type="button" className="btn-gnosi btn-gnosi-secondary"
                onClick={() => { void change({ action: queue.paused ? 'resume' : 'pause' }); }}>
                {queue.paused ? t('llm_wiki.queue_resume_all', 'Resume queue') : t('llm_wiki.queue_pause_all', 'Pause queue')}
            </button>
        </div>
        {queue.paused && <p>{t('llm_wiki.queue_pause_help', 'Active resources will finish. Waiting resources will stay in the queue.')}</p>}
        <p className="text-[var(--text-secondary)] tabular-nums">
            {t('llm_wiki.queue_spent', { defaultValue: 'Spent and reserved: {{amount}} USD', amount: queue.spent_usd.toFixed(4) })}
            {queue.limit_usd != null && ` / ${queue.limit_usd.toFixed(2)} USD`}
        </p>
        {queue.limit_usd != null && queue.spent_usd >= queue.limit_usd &&
            <p role="status" className="text-[var(--status-warning)]">{t('llm_wiki.reading_queue_budget_exhausted')}</p>}
        <QueueSettings queue={queue} change={change} />
        {failed && <p role="alert" className="text-[var(--status-warning)]">{failed === 'reading_budget_below_committed_cost'
            ? t('llm_wiki.reading_budget_below_committed_cost', 'The limit must cover amounts already spent and reserved.')
            : t('llm_wiki.queue_failed', 'Could not change the queue. Check its current state and try again.')}</p>}
        {!preflight && <ol>{queue.items.map(item => <QueueRow key={JSON.stringify([item.source_table_id, item.item_id])}
            item={item} change={change} first={pending[0] === item} last={pending.at(-1) === item} />)}</ol>}
    </fieldset>;
}

export function QueuePreflight() {
    const controls = useReadingQueue(false);
    return <ReadingQueuePanel controls={controls} preflight />;
}

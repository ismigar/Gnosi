import React, { act } from 'react';
import { createInstance } from 'i18next';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import {
    estimateResourceProcessing,
    findResumableResourceProcessing,
    fetchResourceProcessingStatus,
    publishSavedResourceProcessing,
    startResourceProcessing,
    type ResourceProcessingJob,
    type ResourceProcessingStart,
} from '../../../shared/api/resource-processing';
import { changeReadingQueue, fetchReadingQueue } from '../../../shared/api/reading-queue';
import { ProcessResourceModal } from './ProcessResourceModal';
import { toast } from '../../../shared/notifications/toast';
import { defineStorageKey, listStorageKeyNames, removeStorage, stringStorageCodec } from '../../../shared/platform/browser-storage';
import { getResourceProcessingTasks, restoreResourceProcessingTask } from './process-resource/resourceProcessingTasks';


import { buttonWithText, container, doneJob, flushProcessing, render, runningJob, started } from './resourceProcessing.test-utils';

vi.mock('../../../shared/i18n/useLocaleSettings', () => ({ useLocaleSettings: () => ({ numberLocale: 'en-US' }) }));

vi.mock('../../../shared/hooks/useModalKeyboard', () => ({
    useModalKeyboard: vi.fn(),
}));


vi.mock('../../../shared/notifications/toast', () => ({
    toast: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }),
}));


vi.mock('../../../shared/api/reading-queue', () => ({ fetchReadingQueue: vi.fn(), changeReadingQueue: vi.fn() }));

vi.mock('../../../shared/api/resource-processing', () => ({
    estimateResourceProcessing: vi.fn(),
    findResumableResourceProcessing: vi.fn(),
    fetchResourceProcessingStatus: vi.fn(),
    publishSavedResourceProcessing: vi.fn(),
    startResourceProcessing: vi.fn(),
}));


vi.mock('react-i18next', () => {
    const t = (
        key: string,
        fallbackOrOptions?: string | Readonly<Record<string, unknown>>,
    ): string => {
        const fallback = typeof fallbackOrOptions === 'string'
            ? fallbackOrOptions
            : typeof fallbackOrOptions?.defaultValue === 'string'
                ? fallbackOrOptions.defaultValue
                : key;
        return Object.entries(typeof fallbackOrOptions === 'object' ? fallbackOrOptions : {})
            .reduce((text, [name, value]) => (
                typeof value === 'number' || typeof value === 'string'
                    ? text.replace(`{{${name}}}`, String(value)) : text
            ), fallback);
    };
    return { useTranslation: () => ({ t }) };
});

beforeEach(() => {
    for (const name of listStorageKeyNames('local', 'gnosi-resource-processing-dismissed:')) {
        removeStorage(defineStorageKey(name, stringStorageCodec));
    }
    vi.mocked(fetchReadingQueue).mockResolvedValue({ concurrency: 1, limit_usd: null, spent_usd: 0, paused: false, items: [] });
    vi.mocked(findResumableResourceProcessing).mockResolvedValue(null);
});

import { ResourceProcessingMonitor } from './process-resource/ResourceProcessingMonitor';

function ProcessingScreen({ visible = true }: { readonly visible?: boolean }) {
    const [open, setOpen] = React.useState(true);
    return <>
        <button type="button">Keep working</button>
        {visible && open && <ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources"
            title="A long book" onClose={() => { setOpen(false); }} />}
        <ResourceProcessingMonitor />
    </>;
}

function closeDialog(): void {
    const close = document.body.querySelector<HTMLButtonElement>('[role="dialog"] button[aria-label="Close"]');
    if (!close) throw new Error('Missing resource processing close button');
    act(() => { close.click(); });
}

function expandMonitor(): void {
    if (container.querySelector('.resource-processing-popover')) return;
    const donut = container.querySelector<HTMLButtonElement>('.resource-processing-donut');
    if (!donut) throw new Error('Missing resource processing donut trigger');
    act(() => { donut.click(); });
}

async function expectOnlyIdleQueueRefresh() {
    const statusRequests = vi.mocked(fetchResourceProcessingStatus).mock.calls.length;
    const queueRequests = vi.mocked(fetchReadingQueue).mock.calls.length;
    expect(vi.getTimerCount()).toBe(1);
    await act(async () => { await vi.advanceTimersByTimeAsync(30000); });
    expect(fetchReadingQueue).toHaveBeenCalledTimes(queueRequests + 1);
    expect(fetchResourceProcessingStatus).toHaveBeenCalledTimes(statusRequests);
}

describe('resource processing corner monitor', () => {
    it('does not announce unqualified success when a finished job retains observations', async () => {
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        closeDialog();
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({ ...doneJob, warnings: ['Missing PDF highlight', 'Missing PDF highlight'] });
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expect(container.querySelector('.resource-processing-donut--attention')).not.toBeNull();
        expect(container.querySelector('.resource-processing-popover')).toBeNull();
        expandMonitor();
        expect(container.querySelector('.resource-processing-monitor')?.textContent).toContain('Saved with observations to review');
        expect(toast.success).not.toHaveBeenCalled();
        expect(toast).toHaveBeenCalled();
        act(() => { container.querySelector<HTMLButtonElement>('.resource-processing-card-open')?.click(); });
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Saved with observations to review');
        expect(document.body.querySelectorAll('[role="dialog"] li')).toHaveLength(1);
    });
    it('minimizes, updates and reopens details without starting a second job', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({ ...runningJob, pending_passages: 2 });
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        closeDialog();
        expect(document.body.querySelector('[role="dialog"]')).toBeNull();
        expect(container.querySelector('.resource-processing-popover')).toBeNull();
        expect(container.querySelector('.resource-processing-donut')?.textContent).toContain('25%');
        expandMonitor();
        expect(container.querySelector('[role="progressbar"]')?.getAttribute('aria-valuenow')).toBe('25');
        act(() => { buttonWithText('Keep working').focus(); });
        expect(document.activeElement?.textContent).toBe('Keep working');
        expect(container.querySelector('.resource-processing-card-open')?.textContent).toContain('2 passages awaiting review');

        act(() => { container.querySelector<HTMLButtonElement>('.resource-processing-card-open')?.click(); });
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('2 passages awaiting review');
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Planning notes');
        expect(startResourceProcessing).toHaveBeenCalledOnce();
        closeDialog();
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(doneJob);
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expect(container.querySelector('.resource-processing-donut--done')).not.toBeNull();
        expandMonitor();
        expect(container.querySelector('.resource-processing-monitor')?.textContent).toContain('Resource processed');
        await expectOnlyIdleQueueRefresh();
        act(() => { container.querySelector<HTMLButtonElement>('[aria-label="Dismiss processing result: A long book"]')?.click(); });
        expect(container.querySelector('.resource-processing-monitor')).toBeNull();
    });

    it('keeps a pending start visible when the dialog closes before the server responds', async () => {
        let resolveStart!: (response: ResourceProcessingStart) => void;
        vi.mocked(startResourceProcessing).mockReturnValueOnce(new Promise(resolve => { resolveStart = resolve; }));
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        closeDialog();
        expandMonitor();
        expect(container.querySelector('.resource-processing-monitor')?.textContent).toContain('A long book');
        expect(container.querySelector('[role="progressbar"]')).toBeNull();
        expect(container.querySelector('.resource-processing-monitor .gnosi-busy-spinner')).not.toBeNull();
        resolveStart(started);
        await flushProcessing();
        expect(container.querySelector('[role="progressbar"]')?.getAttribute('aria-valuenow')).toBe('25');
        expect(fetchResourceProcessingStatus).toHaveBeenCalledOnce();
    });

    it('keeps monitoring when navigation unmounts the originating page', async () => {
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        await render(<ProcessingScreen visible={false} />);
        expandMonitor();
        expect(container.querySelector('.resource-processing-monitor')?.textContent).toContain('A long book');
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({ ...runningJob, progress: 60 });
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expect(container.querySelector('[role="progressbar"]')?.getAttribute('aria-valuenow')).toBe('60');
    });

    it('keeps an interrupted result visible and resumes it from the details', async () => {
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        closeDialog();
        const interrupted = { ...runningJob, phase: 'partial', running: false, error: 'Provider unavailable' };
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(interrupted);
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expandMonitor();
        expect(container.querySelector('.resource-processing-monitor')?.textContent).toContain('Processing needs attention');
        await expectOnlyIdleQueueRefresh();
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(interrupted);
        act(() => { container.querySelector<HTMLButtonElement>('.resource-processing-card-open')?.click(); });
        await flushProcessing();
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Provider unavailable');
        expect(getResourceProcessingTasks()[0]?.background).toBe(true);
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(null);
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(doneJob);
        await flushProcessing();
        act(() => { buttonWithText('Retry').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenLastCalledWith({ force: false, resource_id: 'note-1', source_table_id: 'resources', max_cost_usd: 5, batch_size: 4, granularity: 'balanced', estimate_id: 'estimate-1' });
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Resource processed');
    });

    it('expands on donut click and collapses on Escape or outside click', async () => {
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        closeDialog();
        const donut = container.querySelector<HTMLButtonElement>('.resource-processing-donut');
        expect(donut?.getAttribute('aria-expanded')).toBe('false');
        expect(container.querySelector('.resource-processing-popover')).toBeNull();
        act(() => { donut?.click(); });
        expect(donut?.getAttribute('aria-expanded')).toBe('true');
        expect(container.querySelector('.resource-processing-popover')).not.toBeNull();
        act(() => { document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
        expect(donut?.getAttribute('aria-expanded')).toBe('false');
        expect(container.querySelector('.resource-processing-popover')).toBeNull();
        act(() => { donut?.click(); });
        expect(container.querySelector('.resource-processing-popover')).not.toBeNull();
        act(() => { document.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })); });
        expect(container.querySelector('.resource-processing-popover')).toBeNull();
    });

    it('ignores a pending start from a previous Vault after the monitor resets', async () => {
        let resolveStart!: (response: ResourceProcessingStart) => void;
        vi.mocked(startResourceProcessing).mockReturnValueOnce(new Promise(resolve => { resolveStart = resolve; }));
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await render(<div />);
        resolveStart(started);
        await flushProcessing();
        expect(getResourceProcessingTasks()).toEqual([]);
        expect(fetchResourceProcessingStatus).not.toHaveBeenCalled();
        expect(vi.getTimerCount()).toBe(0);
    });
});


describe('existing backend resource jobs', () => {
    it('does not reopen an acknowledged warning when revisiting a resource, but keeps its details and shows a new job', async () => {
        const input = { noteId: 'note-1', sourceTableId: 'resources', title: 'Book' };
        const interrupted = { ...runningJob, phase: 'partial', running: false, error: 'Connection error.' };
        const i18n = createInstance();
        await i18n.init({ lng: 'en', resources: { en: { translation: {} } } });
        const restore = (job: ResourceProcessingJob) => {
            act(() => { restoreResourceProcessingTask({ ...input, background: true }, job, i18n.t); });
        };
        const card = () => container.querySelector('.resource-processing-card');
        await render(<ResourceProcessingMonitor />);
        restore(interrupted);
        expandMonitor();
        const dismiss = card()?.querySelector<HTMLButtonElement>('.gnosi-close-btn');
        expect(dismiss).not.toBeNull();
        act(() => { dismiss?.click(); });
        expect(card()).toBeNull();

        restore(interrupted);
        expect(container.querySelector('.resource-processing-monitor')).toBeNull();
        await render(<div />);
        await render(<ResourceProcessingMonitor />);
        restore(interrupted);
        expect(container.querySelector('.resource-processing-monitor')).toBeNull();

        vi.mocked(findResumableResourceProcessing).mockResolvedValue(interrupted);
        await render(<><ResourceProcessingMonitor /><ProcessResourceModal isOpen {...input} onClose={vi.fn()} /></>);
        await flushProcessing();
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Connection error.');
        await render(<ResourceProcessingMonitor />);
        expect(container.querySelector('.resource-processing-monitor')).toBeNull();

        restore({ ...interrupted, job_id: 'job-2' });
        expandMonitor();
        expect(card()?.textContent).toContain('Processing needs attention');
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('shows an already running job on opening without starting or estimating another', async () => {
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(runningJob);
        await render(<ProcessingScreen />);
        await flushProcessing();
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Planning notes');
        expect(getResourceProcessingTasks()[0]?.job?.progress).toBe(25);
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(estimateResourceProcessing).not.toHaveBeenCalled();
        closeDialog();
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({ ...runningJob, progress: 60 });
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expandMonitor();
        expect(container.querySelector('[role="progressbar"]')?.getAttribute('aria-valuenow')).toBe('60');
    });

    it('restores a failed durable job after reopening instead of suggesting completion or a new start', async () => {
        vi.mocked(findResumableResourceProcessing).mockResolvedValue({
            ...runningJob, running: false, phase: 'error', error: 'Connection error.', created: [], updated: [],
        });
        const processed = vi.fn();
        await render(<ProcessResourceModal isOpen noteId="note-1" title="Book" sourceTableId="resources"
            onClose={vi.fn()} onProcessed={processed} />);
        await flushProcessing();
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('llm_wiki.error_provider_connection');
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Connection error.');
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(processed).not.toHaveBeenCalled();
        expect(toast.success).not.toHaveBeenCalled();
        expect(vi.getTimerCount()).toBe(0);
    });

    it('attaches a job that starts externally while the confirmation stays open', async () => {
        await render(<ProcessingScreen />);
        expect(buttonWithText('Process')).toBeDefined();
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(runningJob);
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expect(document.body.querySelector('[role="dialog"]')?.textContent).toContain('Planning notes');
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(getResourceProcessingTasks()[0]?.job?.job_id).toBe('job-1');
    });

    it('exposes offline publication when reopening an interrupted job from the corner monitor', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, saved_chunks: 8, remaining_chunks: 0, can_publish_saved_review: true });
        vi.mocked(publishSavedResourceProcessing).mockResolvedValue(started);
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        closeDialog();
        const interrupted = { ...runningJob, phase: 'partial', running: false, error: 'Provider credit exhausted' };
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(interrupted);
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(interrupted);
        expandMonitor();
        act(() => { container.querySelector<HTMLButtonElement>('.resource-processing-card-open')?.click(); });
        await flushProcessing();
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(doneJob);
        act(() => { buttonWithText('Publish now').click(); });
        await flushProcessing();
        expect(publishSavedResourceProcessing).toHaveBeenCalledWith({ resource_id: 'note-1', source_table_id: 'resources' });
    });

    it('confirms warning publication separately when reopened from the monitor', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        const estimate = { ...defaults, saved_chunks: 8, remaining_chunks: 0, can_publish_with_warnings: true, review_checkpoint_job_id: 'partial-1' };
        vi.mocked(estimateResourceProcessing).mockResolvedValue(estimate);
        const published = { ...doneJob, published_with_warnings: true, pending_notes: 3, omitted_notes: 2 };
        vi.mocked(publishSavedResourceProcessing).mockImplementation(() => {
            vi.mocked(findResumableResourceProcessing).mockResolvedValue(published);
            return Promise.resolve({ ...started, job: published });
        });
        await render(<ProcessingScreen />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        closeDialog();
        const interrupted = { ...runningJob, phase: 'partial' as const, running: false, error: 'reading_passages_pending: 2' };
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(interrupted);
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(interrupted);
        expandMonitor();
        act(() => { container.querySelector<HTMLButtonElement>('.resource-processing-card-open')?.click(); });
        await flushProcessing();
        act(() => { buttonWithText('Publish with warnings').click(); });
        expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
        const confirm = [...document.body.querySelectorAll<HTMLElement>('[role="dialog"]')]
            .find(candidate => candidate.textContent.includes('Publish notes pending verification?'));
        const submit = [...(confirm?.querySelectorAll('button') ?? [])]
            .find(button => button.textContent.trim() === 'Publish with warnings');
        expect(submit).toBeDefined();
        act(() => { submit?.click(); });
        await flushProcessing();
        expect(publishSavedResourceProcessing).toHaveBeenCalledExactlyOnceWith({
            resource_id: 'note-1', source_table_id: 'resources', allow_unverified: true, review_checkpoint_job_id: 'partial-1',
        });
        expect(startResourceProcessing).toHaveBeenCalledTimes(1); // Initial process only.
        const dialog = document.body.querySelector('[role="dialog"]');
        expect(dialog?.textContent).toContain('Published with warnings');
        expect(dialog?.textContent).toContain('Notes pending verification: 3');
        expect(dialog?.textContent).toContain('Notes not published: 2');
        expect(dialog?.textContent).not.toContain('Resource processed');
        expect(dialog?.textContent).not.toContain('Publish with warnings');
        expect(dialog?.textContent).not.toContain('Resume verification');
        expect(dialog?.textContent).not.toContain('Start from scratch');
        expect(dialog?.textContent).not.toContain('Reading depth');
        expect([...(dialog?.querySelectorAll('button') ?? [])].map(b => b.textContent.trim()).filter(Boolean)).toEqual(['Close']);
        expandMonitor();
        expect(container.querySelector('.resource-processing-monitor')?.textContent).toContain('Published with warnings');
        expect(toast.success).not.toHaveBeenCalled();
    });

    it('retries a failed synthesis without offering to publish the same notes again', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(findResumableResourceProcessing).mockResolvedValue({
            ...runningJob, phase: 'partial', running: false, error: 'Synthesis rejected', published_with_warnings: true,
        });
        vi.mocked(estimateResourceProcessing).mockResolvedValue({
            ...defaults, saved_chunks: 8, remaining_chunks: 0, pending_review_steps: ['synthesis'],
            can_publish_saved_review: true, estimate_id: 'retry-synthesis',
        });
        await render(<ProcessResourceModal isOpen force noteId="note-1" title="Book" sourceTableId="resources" onClose={vi.fn()} />);
        await flushProcessing();
        expect(document.body.textContent).toContain('Synthesis rejected');
        expect(document.body.textContent).toContain('No passages need verification');
        expect(document.body.textContent).not.toContain('Publish now');
        act(() => { buttonWithText('Complete the final synthesis').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
            force: false, estimate_id: 'retry-synthesis', resource_id: 'note-1',
        }));
        expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
    });

    it('offers just the current synthesis and keeps old warnings in the publication history', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(findResumableResourceProcessing).mockResolvedValue({
            ...doneJob, published_with_warnings: true, pending_notes: 1, warnings: ['Old cover finding'],
        });
        vi.mocked(estimateResourceProcessing).mockResolvedValue({
            ...defaults, saved_chunks: 8, remaining_chunks: 0, pending_review_steps: ['synthesis'],
            pending_verifications: [], planned_calls: 1, estimate_id: 'only-synthesis',
        });
        await render(<ProcessResourceModal isOpen force noteId="note-1" title="Book" sourceTableId="resources" onClose={vi.fn()} />);
        await flushProcessing();
        expect(document.body.textContent).toContain('No passages need verification');
        expect(document.body.textContent).toContain('Final synthesis of the independent review');
        expect([...document.querySelectorAll('details')].some(item => !item.open && item.textContent.includes('Old cover finding'))).toBe(true);
        expect(startResourceProcessing).not.toHaveBeenCalled();
        act(() => { buttonWithText('Complete the final synthesis').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
            force: false, estimate_id: 'only-synthesis', resource_id: 'note-1',
        }));
        expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
    });

    it('reopens a result published with warnings and only resumes compatible saved review explicitly', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        const published = { ...doneJob, published_with_warnings: true, pending_notes: 3, omitted_notes: 2 };
        vi.mocked(findResumableResourceProcessing).mockResolvedValue(published);
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, saved_chunks: 0, remaining_chunks: 8 });
        const onProcessed = vi.fn();
        const process = <ProcessResourceModal isOpen force noteId="note-1" title="Book" sourceTableId="resources" onClose={vi.fn()} onProcessed={onProcessed} />;
        await render(process);
        await flushProcessing();
        expect(buttonWithText('Resume verification').disabled).toBe(true);
        expect(document.body.textContent).toContain('Published with warnings');
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
        expect(onProcessed).not.toHaveBeenCalled();

        // Simulate reopening after the saved fragments become available again.
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, saved_chunks: 8, remaining_chunks: 0 });
        await render(<></>);
        await render(process);
        await flushProcessing();
        expect(buttonWithText('Resume verification').disabled).toBe(false);
        act(() => { buttonWithText('Resume verification').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({
            resource_id: 'note-1', source_table_id: 'resources', force: false,
        }));
        expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
    });

    it('does not register a late discovery after the dialog closes', async () => {
        let complete!: (job: ResourceProcessingJob | null) => void;
        vi.mocked(findResumableResourceProcessing).mockReturnValueOnce(new Promise(resolve => { complete = resolve; }));
        await render(<ProcessingScreen />);
        expect(buttonWithText('Process').disabled).toBe(true);
        closeDialog();
        complete(runningJob);
        await flushProcessing();
        expect(getResourceProcessingTasks()).toEqual([]);
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });
});

describe('durable resource queue', () => {
    const first = { item_id: 'note-1', source_table_id: 'resources', title: 'Book one', state: 'waiting' };
    const second = { ...first, item_id: 'note-2', title: 'Book two', state: 'paused' };
    const queue = { concurrency: 1, limit_usd: 10, spent_usd: 0.75, paused: false, items: [first, second] };

    async function click(label: string) {
        const button = container.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`);
        expect(button).toBeTruthy();
        await act(async () => { button?.click(); await Promise.resolve(); });
    }

    it('retries a failed first read and discovers new work even after the queue goes idle', async () => {
        vi.mocked(fetchReadingQueue).mockRejectedValueOnce(new Error('offline'));
        await render(<ResourceProcessingMonitor />);
        await act(async () => { await vi.advanceTimersByTimeAsync(5000); });
        expect(fetchReadingQueue).toHaveBeenCalledTimes(2);
        vi.mocked(fetchReadingQueue).mockResolvedValue(queue);
        await act(async () => { await vi.advanceTimersByTimeAsync(30000); });
        expandMonitor();
        expect(container.textContent).toContain('Book one');
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('recovers the ordered list after restart and applies moves, pauses, resumes and removals from the server', async () => {
        vi.mocked(fetchReadingQueue).mockResolvedValue(queue);
        await render(<ResourceProcessingMonitor />);
        expandMonitor();
        const rows = () => [...container.querySelectorAll('li')].map(row => row.textContent);
        expect(rows()).toEqual(['Book oneWaiting in queue', 'Book twoPaused']);
        expect(container.querySelector<HTMLButtonElement>('[aria-label="Move earlier: Book one"]')?.disabled).toBe(true);
        expect(container.textContent).toContain('Spent and reserved: 0.7500 USD / 10.00 USD');
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [second, first] });
        await click('Move earlier: Book two');
        expect(changeReadingQueue).toHaveBeenLastCalledWith({ action: 'up', item_id: 'note-2', source_table_id: 'resources' }, expect.any(AbortSignal));
        expect(rows()).toEqual(['Book twoPaused', 'Book oneWaiting in queue']);
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [{ ...second, state: 'waiting' }, first] });
        await click('Resume: Book two');
        expect(rows()[0]).toBe('Book twoWaiting in queue');
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [second, first] });
        await click('Pause: Book two');
        expect(rows()[0]).toBe('Book twoPaused');
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [first] });
        await click('Remove from queue: Book two');
        expect(rows()).toEqual(['Book oneWaiting in queue']);
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, paused: true });
        await act(async () => { buttonWithText('Pause queue').click(); await Promise.resolve(); });
        expect(changeReadingQueue).toHaveBeenLastCalledWith({ action: 'pause' }, expect.any(AbortSignal));
        vi.mocked(changeReadingQueue).mockResolvedValueOnce(queue);
        await act(async () => { buttonWithText('Resume queue').click(); await Promise.resolve(); });
        expect(changeReadingQueue).toHaveBeenLastCalledWith({ action: 'resume' }, expect.any(AbortSignal));
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('ignores a stale queue from another vault and lets the user resume an empty paused queue', async () => {
        let finish!: (value: typeof queue) => void;
        vi.mocked(fetchReadingQueue).mockReturnValueOnce(new Promise(resolve => { finish = resolve; }))
            .mockResolvedValue({ ...queue, paused: true, items: [] });
        await render(<ResourceProcessingMonitor key="old" />);
        await render(<ResourceProcessingMonitor key="new" />);
        await act(async () => { finish(queue); await Promise.resolve(); });
        expect(container.querySelector('.resource-processing-donut--paused')).not.toBeNull();
        expandMonitor();
        expect(container.textContent).not.toContain('Book one');
        expect(container.textContent).toContain('Queue paused');
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [] });
        await act(async () => { buttonWithText('Resume queue').click(); await Promise.resolve(); });
        expect(container.querySelector('.resource-processing-monitor')).toBeNull();
    });

    it('configures parallelism and the optional global cap before starting any resource', async () => {
        vi.mocked(fetchReadingQueue).mockResolvedValue({ ...queue, items: [] });
        await render(<ProcessingScreen />);
        const set = (name: string, value: string) => {
            const field = document.body.querySelector<HTMLInputElement>(`input[name="${name}"]`);
            if (!field) throw new Error(name);
            field.value = value;
        };
        await act(async () => { buttonWithText('Queue settings').click(); await Promise.resolve(); });
        expect(buttonWithText('Queue settings').getAttribute('aria-expanded')).toBe('true');
        set('workers', '3');
        set('limit', '12.30');
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [], concurrency: 3, limit_usd: 12.3 });
        await act(async () => { buttonWithText('Save queue settings').click(); await Promise.resolve(); });
        expect(changeReadingQueue).toHaveBeenLastCalledWith({ action: 'configure', concurrency: 3, limit_usd: 12.3 }, expect.any(AbortSignal));
        set('limit', '');
        vi.mocked(changeReadingQueue).mockRejectedValueOnce(new Error('offline'));
        await act(async () => { buttonWithText('Save queue settings').click(); await Promise.resolve(); });
        expect(changeReadingQueue).toHaveBeenLastCalledWith({ action: 'configure', concurrency: 3, limit_usd: null }, expect.any(AbortSignal));
        expect(document.body.textContent).toContain('Could not change the queue');
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('polls a waiting resource by its durable resource id and stops tracking it after removal', async () => {
        const waiting = { ...runningJob, phase: 'queued', job_id: 'waiting-1' };
        vi.mocked(startResourceProcessing).mockResolvedValue({ ...started, job_id: waiting.job_id, job: waiting });
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValue(waiting);
        await render(<ProcessingScreen />);
        vi.mocked(fetchReadingQueue).mockResolvedValue(queue);
        await act(async () => { buttonWithText('Process').click(); await Promise.resolve(); });
        expect(fetchResourceProcessingStatus).toHaveBeenCalledWith('note-1', 'resources', expect.any(AbortSignal));
        closeDialog();
        expandMonitor();
        expect(container.textContent).toContain('Waiting in queue');
        vi.mocked(changeReadingQueue).mockResolvedValueOnce({ ...queue, items: [second] });
        await click('Remove from queue: Book one');
        expect(getResourceProcessingTasks()).toEqual([]);
        expect(toast.error).not.toHaveBeenCalled();
    });
});

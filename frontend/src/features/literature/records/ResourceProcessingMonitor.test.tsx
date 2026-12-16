import { closeDialog, expandMonitor, ProcessingScreen } from './resourceMonitor.test-utils';
import { ResourceProcessingMonitor } from './process-resource/ResourceProcessingMonitor';
import React, { act } from 'react';
import { createInstance } from 'i18next';
import { describe, expect, it, vi } from 'vitest';

import { estimateResourceProcessing, findResumableResourceProcessing, fetchResourceProcessingStatus, publishSavedResourceProcessing, startResourceProcessing, type ResourceProcessingJob, type ResourceProcessingStart } from '../../../shared/api/resource-processing';
import { fetchReadingQueue } from '../../../shared/api/reading-queue';
import { ProcessResourceModal } from './ProcessResourceModal';
import { toast } from '../../../shared/notifications/toast';
import { getResourceProcessingTasks, restoreResourceProcessingTask } from './process-resource/resourceProcessingTasks';

import { buttonWithText, container, doneJob, flushProcessing, render, runningJob, started } from './resourceProcessing.test-utils';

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
        const rows = [...document.body.querySelectorAll('[role="dialog"] li')];
        expect(rows.filter(row => row.textContent.includes('Missing PDF highlight'))).toHaveLength(1);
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
        const metrics = [...(dialog?.querySelectorAll('dt') ?? [])]
            .map(term => [term.textContent, term.nextElementSibling?.textContent]);
        expect(metrics).toContainEqual(['Notes pending verification', '3']);
        expect(metrics).toContainEqual(['Notes not published', '2']);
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

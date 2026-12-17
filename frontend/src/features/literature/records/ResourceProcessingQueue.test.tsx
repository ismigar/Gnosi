import { closeDialog, expandMonitor, ProcessingScreen } from './resourceMonitor.test-utils';
import { ResourceProcessingMonitor } from './process-resource/ResourceProcessingMonitor';
import React, { act } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { fetchResourceProcessingStatus, startResourceProcessing } from '../../../shared/api/resource-processing';
import { changeReadingQueue, fetchReadingQueue } from '../../../shared/api/reading-queue';
import { toast } from '../../../shared/notifications/toast';
import { getResourceProcessingTasks } from './process-resource/resourceProcessingTasks';

import { buttonWithText, container, render, runningJob, started } from './resourceProcessing.test-utils';

describe('durable resource queue', () => {
    const first = { item_id: 'note-1', source_table_id: 'resources', title: 'Book one', state: 'waiting' };
    const second = { ...first, item_id: 'note-2', title: 'Book two', state: 'paused' };
    const queue = { concurrency: 1, limit_usd: 10, spent_usd: 0.75, paused: false, items: [first, second] };

    it.each([
        ['error', false, 'attention'],
        ['interrupted', false, 'attention'],
        ['paused', false, 'paused'],
        ['waiting', true, 'paused'],
        ['running', true, 'running'],
        ['waiting', false, 'running'],
    ] as const)('reports a %s item when queue pause is %s', async (state, paused, tone) => {
        vi.mocked(fetchReadingQueue).mockResolvedValue({ ...queue, paused, items: [{ ...first, state }] });
        await render(<ResourceProcessingMonitor />);
        expect(container.querySelector(`.resource-processing-donut--${tone}`)).not.toBeNull();
    });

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

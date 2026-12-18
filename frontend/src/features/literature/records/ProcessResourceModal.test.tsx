import React, { act } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { toast } from '../../../shared/notifications/toast';
import {
    estimateResourceProcessing,
    findResumableResourceProcessing,
    fetchResourceProcessingStatus,
    fetchEditorialPreview,
    startResourceProcessing,
    type ResourceProcessingJob,
} from '../../../shared/api/resource-processing';
import { ProcessResourceModal } from './ProcessResourceModal';

import { buttonWithText, doneJob, flushProcessing, render, runningJob } from './resourceProcessing.test-utils';

vi.mock('../../../shared/i18n/useLocaleSettings', () => ({ useLocaleSettings: () => ({ numberLocale: 'en-US' }) }));

vi.mock('../../../shared/hooks/useModalKeyboard', () => ({
    useModalKeyboard: vi.fn(),
}));

vi.mock('../../../shared/notifications/toast', () => ({
    toast: { error: vi.fn(), success: vi.fn() },
}));

vi.mock('../../../shared/api/reading-queue', () => ({
    fetchReadingQueue: () => Promise.resolve({ concurrency: 1, limit_usd: null, spent_usd: 0, paused: false, items: [] }),
}));

vi.mock('../../../shared/api/resource-processing', () => ({
    estimateResourceProcessing: vi.fn(),
    findResumableResourceProcessing: vi.fn(),
    fetchResourceProcessingStatus: vi.fn(),
    fetchEditorialPreview: vi.fn(),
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
    vi.mocked(findResumableResourceProcessing).mockResolvedValue(null);
});

describe('ProcessResourceModal', () => {
    it('keeps publication intact and does not offer a futile retry for a manual-verification stop', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, running: false, phase: 'partial', published_with_warnings: true, pending_passages: 5,
            error: 'reading_passages_need_manual_review: 5',
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        expect(document.body.textContent).toContain('reading_manual_review');
        const choices = [...document.body.querySelectorAll('button')].map(button => button.textContent);
        expect(choices).not.toContain('Retry');
        expect(choices).not.toContain('Complete only what remains');
        expect(choices).not.toContain('Publish now');
        expect(choices).not.toContain('Publish with warnings');
        expect(choices).toContain('Close');
        expect(startResourceProcessing).toHaveBeenCalledTimes(1);
    });

    it('opens a read-only editorial preview while the manual doubts stay separate', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, running: false, phase: 'partial', published_with_warnings: true, pending_passages: 2,
            error: 'reading_passages_need_manual_review: 2',
        });
        vi.mocked(fetchEditorialPreview).mockResolvedValue({
            published: 3, keep: [], groups: [{ kind: 'compare', notes: [
                { id: 'a', title: 'Index orientation', body: 'From page 13.', references: [{ page: '13' }] },
                { id: 'b', title: 'Navigation guide', body: 'From page 29.', references: [{ page: '29' }] },
            ] }], excluded: [], pending_passages: [{ page: '44', paragraph: '7', excerpt: 'A source passage.', reason: 'Unconfirmed' }],
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        act(() => { buttonWithText('editorial_preview_title').click(); });
        await flushProcessing();
        expect(fetchEditorialPreview).toHaveBeenCalledOnce();
        expect(document.body.textContent).toContain('Index orientation / Navigation guide');
        expect(document.body.textContent).toContain('Unconfirmed');
        expect(document.body.textContent).not.toContain('Publish now');
        expect(startResourceProcessing).toHaveBeenCalledTimes(1);
    });

    it('explains provider timeouts and retries without forcing a fresh run', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, running: false, phase: 'partial',
            error: 'The AI provider did not respond in time. Retry to resume saved progress.',
        });
        await render(<ProcessResourceModal isOpen force noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        expect(document.body.textContent).toContain('The AI provider did not respond in time.');
        expect(vi.getTimerCount()).toBe(0);
        act(() => { buttonWithText('Retry').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenLastCalledWith(expect.objectContaining({
            force: false, resource_id: 'note-1', source_table_id: undefined, max_cost_usd: 5, batch_size: 4, granularity: 'balanced', estimate_id: 'estimate-1',
        }));
    });

    it('stops with a recoverable error when a tracked job disappears', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            resource_id: 'job-1', running: false, phase: 'idle', progress: 0,
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();

        expect(document.body.textContent).toContain('processing status is unavailable');
        expect(document.body.textContent).not.toContain('Reading the source');
        expect(buttonWithText('Retry')).toBeDefined();
        expect(vi.getTimerCount()).toBe(0);
    });

    it('does not overlap slow polls and keeps monitoring after navigation', async () => {
        let resolvePoll: (job: ResourceProcessingJob) => void = () => {};
        vi.mocked(fetchResourceProcessingStatus).mockReturnValueOnce(new Promise((resolve) => {
            resolvePoll = resolve;
        }));
        const onJobUpdate = vi.fn();
        const onProcessed = vi.fn();
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()}
            onJobUpdate={onJobUpdate} onProcessed={onProcessed} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        await act(async () => { await vi.advanceTimersByTimeAsync(6000); });

        expect(fetchResourceProcessingStatus).toHaveBeenCalledTimes(1);
        const signal = vi.mocked(fetchResourceProcessingStatus).mock.calls[0]?.[2];
        expect(signal?.aborted).toBe(false);
        await render(<div />);
        expect(signal?.aborted).toBe(false);
        resolvePoll(doneJob);
        await flushProcessing();
        expect(onJobUpdate).toHaveBeenCalledTimes(1);
        expect(onProcessed).not.toHaveBeenCalled();
        expect(toast.success).toHaveBeenCalledOnce();
        expect(vi.getTimerCount()).toBe(0);
    });

    it('shows reading observations even when no existing notes were updated', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...doneJob, updated: [], warnings: ['A distant definition remains uncertain.'],
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        expect(document.body.textContent).toContain('Reading observations');
        expect(document.body.textContent).toContain('A distant definition remains uncertain.');
    });

    it('shows pending passages while other fragments are processed', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, phase: 'reviewing', chunks_done: 5, chunks_total: 8, pending_passages: 2,
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();
        expect(document.body.textContent).toContain('2 passages awaiting review');
        expect(document.body.textContent).toContain('5 of 8 fragments completed');
        expect(vi.getTimerCount()).toBe(1);
    });

    it('keeps polling while the provider cooldown is in progress', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, phase: 'retrying', chunks_done: 1, chunks_total: 85,
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();

        expect(document.body.textContent).toContain('Waiting for the AI provider');
        expect(document.body.textContent).toContain('retrying automatically');
        expect(document.body.textContent).toContain('1 of 85 fragments completed');
        expect(vi.getTimerCount()).toBe(1);
        expect(toast.error).not.toHaveBeenCalled();

        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(doneJob);
        await act(async () => { await vi.advanceTimersByTimeAsync(1500); });
        expect(document.body.textContent).toContain('Resource processed');
        expect(vi.getTimerCount()).toBe(0);
    });

    it.each([
        ['provider quota', 'Insufficient credits', 'insufficient_quota', 'Check your API credit balance and quota'],
        ['temporary rate limit', 'Rate limit exceeded', '1300', 'The AI provider is limiting requests'],
        ['exhausted OpenAI credits', 'You have no credits remaining', 'credit_balance_exhausted', 'OpenAI API credits have run out'],
    ])('explains %s and resumes a failed force-run without forcing again', async (_case, message, code, warning) => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, running: false, phase: 'partial', chunks_done: 1,
            error: `Error code: 429 - {'message': '${message}', 'code': '${code}'}`,
        });
        await render(<ProcessResourceModal force isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();

        expect(document.body.textContent).toContain(warning);
        expect(document.body.textContent).toContain('Completed fragments are saved');
        expect(document.querySelector('.text-xs.text-red-500')?.firstChild?.textContent).not.toContain(`'code': '${code}'`);
        expect(vi.getTimerCount()).toBe(0);

        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(doneJob);
        act(() => { buttonWithText('Retry').click(); });
        await flushProcessing();

        expect(vi.mocked(startResourceProcessing).mock.calls.map(([request]) => request.force)).toEqual([
            true, false,
        ]);
        expect(document.body.textContent).toContain('Resource processed');
        expect(vi.getTimerCount()).toBe(0);
    });

    it('explains exhausted OpenAI API credits in the dialog and notification', async () => {
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
            ...runningJob, running: false, phase: 'error', chunks_done: 0,
            error: "OpenAIRateLimitError: Error code: 429 - {'error': {'type': 'insufficient_quota', 'code': 'credit_balance_exhausted'}}",
        });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        act(() => { buttonWithText('Process').click(); });
        await flushProcessing();

        const message = 'OpenAI API credits have run out. Add credits to your OpenAI API account and try again.';
        expect(document.body.textContent).toContain(message);
        expect(document.body.textContent).not.toContain('The AI provider is limiting requests');
        expect(toast.error).toHaveBeenCalledWith(message);
    });

    it('blocks paid starts while the read-only estimate is pending', async () => {
        vi.mocked(estimateResourceProcessing).mockReturnValueOnce(new Promise(() => {}));
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(buttonWithText('Process').disabled).toBe(true);
        expect(document.body.querySelector('input[inputmode="decimal"]')).toBeNull();
        act(() => { buttonWithText('Process').click(); });
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(vi.mocked(useModalKeyboard).mock.calls.at(-1)?.[0].confirmDisabled).toBe(true);
    });

    it('blocks an unpriced model after preflight without a paid start', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, priced: false, cost_usd: null, cost_with_repairs_usd: null });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(buttonWithText('Process').disabled).toBe(true);
        expect(document.body.textContent).toContain('no verified tariff');
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('blocks accidental rereading when saved plans are incompatible', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, saved_chunks: 0, incompatible_saved_chunks: 166 });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(buttonWithText('Reprocess').disabled).toBe(false);
        expect(document.body.textContent).toContain('166 saved fragments cannot be reused');
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('requires a fresh estimate and a second click before explicit reprocessing', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockClear();
        vi.mocked(estimateResourceProcessing).mockResolvedValueOnce({ ...defaults, incompatible_saved_chunks: 166 })
            .mockResolvedValue({ ...defaults, estimate_id: 'fresh-estimate', incompatible_saved_chunks: 0 });
        await render(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        await act(async () => { buttonWithText('Reprocess').click(); await Promise.resolve(); });
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(estimateResourceProcessing).toHaveBeenLastCalledWith(expect.objectContaining({ force: true }), expect.any(AbortSignal));
        expect(document.body.textContent).toContain('All configured sources will be processed again');
        await act(async () => { buttonWithText('Reprocess').click(); await Promise.resolve(); });
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ force: true, estimate_id: 'fresh-estimate', max_cost_usd: 5, batch_size: 4 }));
    });

    it('requires confirmation before starting from scratch and requests deletion of linked notes', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockClear();
        vi.mocked(findResumableResourceProcessing).mockResolvedValue({
            job_id: 'job-partial', phase: 'partial', running: false, progress: 50,
            chunks_done: 4, chunks_total: 8, error: 'Interrupted',
        });
        vi.mocked(estimateResourceProcessing)
            .mockResolvedValueOnce({ ...defaults, estimate_id: 'resume-est', saved_chunks: 4, remaining_chunks: 4, incompatible_saved_chunks: 0, existing_linked_notes: 12 })
            .mockResolvedValue({ ...defaults, estimate_id: 'fresh-est', saved_chunks: 0, remaining_chunks: 8, incompatible_saved_chunks: 0, existing_linked_notes: 12 });
        await render(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);

        expect(buttonWithText('Retry')).toBeDefined();
        await act(async () => { buttonWithText('Start from scratch').click(); await Promise.resolve(); });

        // Confirmation dialog is open; nothing started or re-estimated with force yet.
        expect(document.body.textContent).toContain('Start from scratch?');
        expect(document.body.textContent).toContain('12 existing notes linked to this resource will be moved to the trash');
        expect(startResourceProcessing).not.toHaveBeenCalled();

        const confirmButtons = [...document.body.querySelectorAll('button')].filter(b => b.textContent.includes('Start from scratch'));
        await act(async () => { confirmButtons.at(-1)?.click(); await Promise.resolve(); });

        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(estimateResourceProcessing).toHaveBeenLastCalledWith(
            expect.objectContaining({ force: true, resource_id: 'note-1', source_table_id: 'resources' }),
            expect.any(AbortSignal),
        );
        expect(document.body.textContent).toContain('All configured sources will be processed from scratch');
        expect(document.body.textContent).toContain('12 existing notes linked to this resource will be moved to the trash just before the new notes are written');
        expect(document.body.textContent).not.toContain('Completed fragments are saved and will be reused');
        await act(async () => { buttonWithText('Reprocess').click(); await Promise.resolve(); });
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({
            force: true, delete_existing_notes: true, estimate_id: 'fresh-est', resource_id: 'note-1', source_table_id: 'resources',
        }));
    });

    it('lets a published-with-warnings run start from scratch after confirmation', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockClear();
        vi.mocked(findResumableResourceProcessing).mockResolvedValue({
            job_id: 'job-warn', phase: 'done', running: false, progress: 100,
            published_with_warnings: true, chunks_done: 8, chunks_total: 8,
        });
        vi.mocked(estimateResourceProcessing)
            .mockResolvedValueOnce({ ...defaults, estimate_id: 'verify-est', saved_chunks: 8, remaining_chunks: 0, incompatible_saved_chunks: 0, existing_linked_notes: 3 })
            .mockResolvedValue({ ...defaults, estimate_id: 'fresh-est', saved_chunks: 0, remaining_chunks: 8, incompatible_saved_chunks: 0, existing_linked_notes: 3 });
        await render(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);

        expect(buttonWithText('Resume verification')).toBeDefined();
        await act(async () => { buttonWithText('Start from scratch').click(); await Promise.resolve(); });
        const confirmButtons = [...document.body.querySelectorAll('button')].filter(b => b.textContent.includes('Start from scratch'));
        await act(async () => { confirmButtons.at(-1)?.click(); await Promise.resolve(); });

        expect(estimateResourceProcessing).toHaveBeenLastCalledWith(
            expect.objectContaining({ force: true }),
            expect.any(AbortSignal),
        );
        await act(async () => { buttonWithText('Reprocess').click(); await Promise.resolve(); });
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({
            force: true, delete_existing_notes: true, estimate_id: 'fresh-est',
        }));
    });

    it('renders the accessible force-confirmation contract', async () => {
        const onClose = vi.fn();
        await render(
            <ProcessResourceModal
                force
                isOpen
                noteId="note-1"
                onClose={onClose}
                sourceTableId="resources"
                title="Research source"
            />,
        );

        const dialog = document.body.querySelector('[role="dialog"]');
        const closeButton = document.body.querySelector('button[aria-label="Close"]');
        const processButton = buttonWithText('Process');
        expect(dialog?.getAttribute('aria-modal')).toBe('true');
        expect(closeButton).toBeInstanceOf(HTMLButtonElement);
        expect(processButton.dataset.autofocus).toBe('true');
        expect(document.body.textContent).toContain('Research source');
        expect(document.body.textContent).toContain(
            'All configured sources will be processed again',
        );

        const keyboardCall = vi.mocked(useModalKeyboard).mock.calls.at(-1);
        const keyboardOptions = keyboardCall?.[0];
        if (!keyboardOptions) throw new Error('Missing keyboard contract');
        expect(keyboardOptions.isOpen).toBe(true);
        expect(keyboardOptions.confirmDisabled).toBe(false);
        expect(keyboardOptions.trapFocus).toBe(true);
        expect(typeof keyboardOptions.onClose).toBe('function');
        expect(typeof keyboardOptions.onConfirm).toBe('function');
    });

    it('starts, reports and completes a durable processing job', async () => {
        const onClose = vi.fn();
        const onJobUpdate = vi.fn<(job: ResourceProcessingJob) => void>();
        const onProcessed = vi.fn();
        vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce(doneJob);
        await render(
            <ProcessResourceModal
                force
                isOpen
                noteId="note-1"
                onClose={onClose}
                onJobUpdate={onJobUpdate}
                onProcessed={onProcessed}
                sourceTableId="resources"
            />,
        );

        act(() => {
            buttonWithText('Process').click();
        });
        await flushProcessing();

        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({
            force: true,
            resource_id: 'note-1',
            source_table_id: 'resources',
        }));
        expect(fetchResourceProcessingStatus).toHaveBeenCalledWith(
            'job-1',
            'resources',
            expect.any(AbortSignal),
        );
        expect(onJobUpdate.mock.calls).toEqual([[runningJob], [doneJob]]);
        expect(onProcessed).toHaveBeenCalledOnce();
        expect(toast.success).toHaveBeenCalledWith('2 Brain pages updated');
        expect(document.body.textContent).toContain('Resource processed');
        expect(document.body.textContent).toContain('First note');
        expect(document.body.textContent).toContain('Existing note');
        expect(vi.getTimerCount()).toBe(0);
    });

    it('continues a running job in the background when dismissed', async () => {
        const onClose = vi.fn();
        const onContinueInBackground = vi.fn<(
            job: ResourceProcessingJob,
        ) => void>();
        await render(
            <ProcessResourceModal
                isOpen
                noteId="note-1"
                onClose={onClose}
                onContinueInBackground={onContinueInBackground}
                sourceTableId="resources"
            />,
        );
        act(() => {
            buttonWithText('Process').click();
        });
        await flushProcessing();

        expect(document.body.textContent).toContain('Planning notes with AI');
        expect(document.body.textContent).toContain('1 pages');
        expect(document.body.textContent).toContain('follow progress in the corner');
        const progress = document.body.querySelector<HTMLElement>('[role="progressbar"] .gnosi-progress-bar__fill');
        expect(progress?.style.width).toBe('25%');
        act(() => {
            document.body.querySelector<HTMLButtonElement>(
                'button[aria-label="Close"]',
            )?.click();
        });

        expect(onContinueInBackground).toHaveBeenCalledWith(runningJob);
        expect(onClose).toHaveBeenCalledOnce();
    });

    it('ignores a transient poll failure and surfaces a terminal partial job', async () => {
        const partialJob: ResourceProcessingJob = {
            ...runningJob,
            error: 'Provider quota reached',
            phase: 'partial',
            running: false,
        };
        vi.mocked(fetchResourceProcessingStatus)
            .mockRejectedValueOnce(new Error('Temporary gateway failure'))
            .mockResolvedValueOnce(partialJob);
        await render(
            <ProcessResourceModal
                isOpen
                noteId="note-1"
                onClose={vi.fn()}
                sourceTableId="resources"
            />,
        );
        act(() => {
            buttonWithText('Process').click();
        });
        await flushProcessing();
        expect(document.body.textContent).toContain('follow progress in the corner');

        await act(async () => {
            await vi.advanceTimersByTimeAsync(1500);
        });

        expect(fetchResourceProcessingStatus).toHaveBeenCalledTimes(2);
        expect(document.body.textContent).toContain('Provider quota reached');
        expect(vi.getTimerCount()).toBe(0);
    });

    it('localizes a missing Brain-table start error', async () => {
        vi.mocked(startResourceProcessing).mockRejectedValueOnce(
            new Error('No Brain table is configured'),
        );
        await render(
            <ProcessResourceModal
                isOpen
                noteId="note-1"
                onClose={vi.fn()}
                sourceTableId="resources"
            />,
        );
        act(() => {
            buttonWithText('Process').click();
        });
        await flushProcessing();

        const message = 'No Brain table is configured. Create one in Settings';
        expect(document.body.textContent).toContain(message);
        expect(toast.error).toHaveBeenCalledWith(
            'No Brain table is configured. Create one in Settings → Plugins → LLM Wiki.',
        );
    });

    it('does not render content while closed', async () => {
        await render(
            <ProcessResourceModal
                isOpen={false}
                noteId="note-1"
                onClose={vi.fn()}
                sourceTableId="resources"
            />,
        );
        expect(document.querySelector('[role="dialog"]')).toBeNull();
    });
});

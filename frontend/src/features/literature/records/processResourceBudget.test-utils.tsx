import React, { act } from 'react';
import { expect, it, vi } from 'vitest';
import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { toast } from '../../../shared/notifications/toast';
import {
    estimateResourceProcessing,
    fetchResourceProcessingStatus,
    findResumableResourceProcessing,
    startResourceProcessing,
} from '../../../shared/api/resource-processing';
import { ProcessResourceModal } from './ProcessResourceModal';
import { buttonWithText, flushProcessing, render, runningJob } from './resourceProcessing.test-utils';

export function registerResourceBudgetTests() {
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

    it('requires confirmation before starting from scratch and requests conditional replacement of linked notes', async () => {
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
        expect(document.body.textContent).toContain('linked notes (12)');
        expect(document.body.textContent).toContain('validated and indexed without warnings or pending checks');
        expect(startResourceProcessing).not.toHaveBeenCalled();

        const confirmButtons = [...document.body.querySelectorAll('button')].filter(b => b.textContent.includes('Start from scratch'));
        await act(async () => { confirmButtons.at(-1)?.click(); await Promise.resolve(); });

        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(estimateResourceProcessing).toHaveBeenLastCalledWith(
            expect.objectContaining({ force: true, resource_id: 'note-1', source_table_id: 'resources' }),
            expect.any(AbortSignal),
        );
        expect(document.body.textContent).toContain('All configured sources will be processed from scratch');
        expect(document.body.textContent).toContain('linked notes (12) to the trash only if they are unchanged');
        expect(document.body.textContent).not.toContain('Completed fragments are saved and will be reused');
        expect(document.body.textContent).not.toContain('Interrupted');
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
}

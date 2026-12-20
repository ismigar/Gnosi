import { buttonWithText, renderDialog } from './resourceBudget.test-utils';
import React, { act } from 'react';
import { assert, expect, it, vi } from 'vitest';

import { estimateResourceProcessing, findResumableResourceProcessing, fetchResourceProcessingStatus, publishSavedResourceProcessing, startResourceProcessing } from '../../../shared/api/resource-processing';
import { ProcessResourceModal } from './ProcessResourceModal';

import { flushProcessing, runningJob, started } from './resourceProcessing.test-utils';

it('displays fragment, call, and token counters cleanly', async () => {
    const estimate = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...estimate, batch_size: 2, chunks_total: 8, saved_chunks: 4, remaining_chunks: 4, planned_calls: 6, input_token_bound: 12000, output_tokens_assumed: 3000 });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" title="Book" onClose={vi.fn()} />);
    await flushProcessing();
    expect(dialog.textContent).toContain('4/8');
    expect(dialog.textContent).toContain('6');
    expect(dialog.textContent).toContain('12K / 3K');
    expect(dialog.querySelector('select')).toBeNull();
    expect(startResourceProcessing).not.toHaveBeenCalled();
});

it('identifies pending passages before publishing without claiming all checks are complete', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    const passage = 'Context. '.repeat(50) + '\nA title on the cover';
    vi.mocked(estimateResourceProcessing).mockResolvedValue({
        ...defaults, saved_chunks: 8, remaining_chunks: 0, can_publish_saved_review: true,
        pending_verifications: [
            { fragment: '1', page: '1', paragraph: '3', excerpt: passage,
                reason: "PDF citation on page 1 cannot be located as one complete, unambiguous highlight: 'title on the cover'. Select a meaningful exact original quote" },
            { fragment: '4', page: '16', excerpt: 'Another passage', reason: 'Missing evidence' },
        ],
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    const content = dialog.textContent;
    expect(content).toContain('Pending verifications (2)');
    expect(content).toContain('Page 1 · Paragraph 3');
    expect(dialog.querySelector('blockquote')?.textContent).toBe(passage);
    expect(dialog.querySelector('blockquote mark')?.textContent).toBe('title on the cover');
    expect(content).toContain('single exact match');
    expect(content).toContain('Another passage');
    expect(content).toContain('Missing evidence');
    expect(content).not.toContain('publish the reviewed notes now');
    expect(buttonWithText(dialog, 'Publish now').disabled).toBe(false);
    expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
});

it('explains the OCR failure separately from an omitted cover', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(estimateResourceProcessing).mockResolvedValue({
        ...defaults, warnings: ['pdf_cover_omitted'], saved_chunks: 8, remaining_chunks: 0, can_publish_saved_review: true,
        pending_verifications: [
            { fragment: '3', page: '7', paragraph: '2', excerpt: 'A line from the chapter',
                reason: '[pdf:ocr_empty] PDF citation on page 7 cannot be located as one complete, unambiguous highlight' },
            { fragment: '4', page: '8', excerpt: 'A repeated quotation', reason: '[pdf:ocr_ambiguous] Repeated' },
        ],
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    expect(dialog.textContent).toContain('Cover detected');
    expect(dialog.textContent).toContain('OCR detected no words');
    expect(dialog.textContent).toContain('OCR found several matches');
    expect(dialog.textContent).not.toContain('[pdf:');
    expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
});

it('localizes internal English review diagnostics into clear user-facing messages', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(estimateResourceProcessing).mockResolvedValue({
        ...defaults, saved_chunks: 28, remaining_chunks: 0, can_publish_saved_review: true,
        pending_verifications: [
            {
                fragment: '21', page: '39', paragraph: '1', section: 'OPCIONES DE SOFTWARE',
                excerpt: 'fundamental para garantizar la flexibilidad',
                reason: 'Substantiate issue_1 for every affected note, with a changed claim or newly bound original evidence: note_1: La guia formula recomanacions pràctiques sense evidència empírica.',
            },
            {
                fragment: '21', page: '38', paragraph: '6',
                excerpt: 'Independientemente del software elegido',
                reason: 'Substantiate the correction while preserving its previous source evidence: keep the exact quoted excerpt from the previous draft inside body_md as well as in citations',
            },
        ],
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    expect(dialog.textContent).toContain('Review observation to confirm against the original text: La guia formula recomanacions pràctiques sense evidència empírica.');
    expect(dialog.textContent).toContain('The proposed correction did not keep every literal quotation from the previous draft.');
    expect(dialog.textContent).not.toContain('Substantiate issue_1');
    expect(dialog.textContent).not.toContain('note_1:');
    expect(dialog.textContent).not.toContain('inside body_md');
});

it('renders controlled reading pauses with warning tone', async () => {
    vi.mocked(findResumableResourceProcessing).mockResolvedValueOnce({
        ...runningJob, running: false, phase: 'partial', chunks_done: 28, chunks_total: 28,
        error: 'reading_passages_pending: 16',
    });
    const pendingDialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    const warningBox = pendingDialog.querySelector('[data-tone="warning"]');
    expect(warningBox).not.toBeNull();
    expect(warningBox?.getAttribute('role')).toBe('status');
    expect(warningBox?.className).toContain('border-amber-500/40');
    expect(pendingDialog.querySelector('[data-tone="error"]')).toBeNull();
});

it('renders hard processing failures with error tone', async () => {
    vi.mocked(findResumableResourceProcessing).mockResolvedValueOnce({
        ...runningJob, running: false, phase: 'error', chunks_done: 5, chunks_total: 28,
        error: 'Unexpected provider failure',
    });
    const errorDialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    const errorBox = errorDialog.querySelector('[data-tone="error"]');
    expect(errorBox).not.toBeNull();
    expect(errorBox?.getAttribute('role')).toBe('alert');
    expect(errorBox?.className).toContain('border-red-500/30');
    expect(errorDialog.querySelector('[data-tone="warning"]')).toBeNull();
});

it('publishes saved review notes without AI calls even when budget is exhausted', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(estimateResourceProcessing).mockResolvedValue({
        ...defaults, saved_chunks: 8, remaining_chunks: 0, can_publish_saved_review: true,
        budget: { id: 'exhausted', limit_usd: 5, spent_usd: 5, reserved_usd: 0, remaining_usd: 0 },
    });
    vi.mocked(publishSavedResourceProcessing).mockResolvedValue(started);
    vi.mocked(fetchResourceProcessingStatus).mockResolvedValueOnce({
        ...runningJob, running: false, phase: 'done', progress: 100,
        warnings: ['Published from saved review with 3 pending independent-audit passage(s) skipped by operator.'],
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    expect(buttonWithText(dialog, 'Process').disabled).toBe(true);
    expect(dialog.textContent).toContain('publish the reviewed notes now without additional AI calls');
    expect(dialog.textContent).not.toContain('Publish with warnings');
    act(() => { buttonWithText(dialog, 'Publish now').click(); });
    await flushProcessing();
    expect(publishSavedResourceProcessing).toHaveBeenCalledWith({ resource_id: 'note-1', source_table_id: 'resources' });
    expect(startResourceProcessing).not.toHaveBeenCalled();
    expect(dialog.textContent).toContain('Saved with observations to review');
});

it('sends an explicit no-AI override only after confirming warning publication', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    const estimate = { ...defaults, saved_chunks: 8, remaining_chunks: 0, can_publish_with_warnings: true, review_checkpoint_job_id: 'partial-1' };
    vi.mocked(estimateResourceProcessing).mockResolvedValue(estimate);
    vi.mocked(publishSavedResourceProcessing).mockResolvedValue(started);
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={vi.fn()} />);
    expect(dialog.textContent).not.toContain('Publish now');
    expect(dialog.textContent).toContain('editorial selection and grouping');
    expect(dialog.textContent).toContain('PDF highlights');
    act(() => { buttonWithText(dialog, 'Publish with warnings').click(); });
    const readConfirmation = () => {
        const confirm = [...document.body.querySelectorAll<HTMLElement>('[role="dialog"]')]
            .find(candidate => candidate.textContent.includes('Publish notes pending verification?'));
        assert(confirm, 'Missing the explicit warning confirmation');
        return confirm;
    };
    const confirm = readConfirmation();
    expect(confirm.textContent).toContain('“Pending verification” with the reason and source');
    expect(confirm.textContent).toContain('skips the independent review, final editorial selection and grouping, final synthesis, and PDF highlights');
    expect(confirm.textContent).toContain('No additional AI calls');
    expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
    act(() => { buttonWithText(confirm, 'Cancel').click(); });
    expect(publishSavedResourceProcessing).not.toHaveBeenCalled();

    act(() => { buttonWithText(dialog, 'Publish with warnings').click(); });
    act(() => { buttonWithText(readConfirmation(), 'Publish with warnings').click(); });
    await flushProcessing();
    expect(publishSavedResourceProcessing).toHaveBeenCalledExactlyOnceWith({
        resource_id: 'note-1', source_table_id: 'resources', allow_unverified: true, review_checkpoint_job_id: 'partial-1',
    });
    expect(startResourceProcessing).not.toHaveBeenCalled();
});

it('does not expose warning publication without server eligibility or for incompatible saved notes', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(estimateResourceProcessing).mockResolvedValue({
        ...defaults, saved_chunks: 8, remaining_chunks: 0,
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
    expect(dialog.textContent).not.toContain('Publish with warnings');
    const unbound = { ...defaults, can_publish_with_warnings: true, saved_chunks: 8, remaining_chunks: 0 };
    vi.mocked(estimateResourceProcessing).mockResolvedValue(unbound);
    await renderDialog(<ProcessResourceModal isOpen noteId="unbound" onClose={vi.fn()} />);
    expect(dialog.textContent).not.toContain('Publish with warnings');
    const incompatible = { ...unbound, review_checkpoint_job_id: 'partial-1', incompatible_saved_chunks: 8 };
    vi.mocked(estimateResourceProcessing).mockResolvedValue(incompatible);
    await renderDialog(<ProcessResourceModal isOpen noteId="note-2" onClose={vi.fn()} />);
    expect(dialog.textContent).not.toContain('Publish with warnings');
    expect(publishSavedResourceProcessing).not.toHaveBeenCalled();
});

it('surfaces missing-attachment estimate errors and keeps Close secondary when Resume verification is shown', async () => {
    vi.mocked(findResumableResourceProcessing).mockResolvedValueOnce({
        ...runningJob,
        running: false,
        phase: 'done',
        progress: 100,
        chunks_done: 65,
        chunks_total: 65,
        published_with_warnings: true,
        pending_notes: 264,
    });
    vi.mocked(estimateResourceProcessing).mockRejectedValueOnce(
        new Error('No readable configured attachment or URL was found'),
    );
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-missing-pdf" sourceTableId="resources" onClose={vi.fn()} />);
    const alert = dialog.querySelector('[role="alert"]');
    expect(alert?.textContent).toContain('No readable attachment or link was found for this resource');
    expect(dialog.textContent).not.toContain('Could not estimate processing');
    const closeButton = buttonWithText(dialog, 'Close');
    const resumeButton = buttonWithText(dialog, 'Resume verification');
    expect(resumeButton.disabled).toBe(true);
    expect(closeButton.className).not.toContain('bg-[var(--gnosi-primary)]');
    expect(resumeButton.className).toContain('bg-[var(--gnosi-primary)]');
});

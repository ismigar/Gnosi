import React, { act, type ReactElement } from 'react';
import { assert, describe, expect, it, vi } from 'vitest';

import {
    estimateResourceProcessing,
    extendResourceProcessingBudget,
    findResumableResourceProcessing,
    fetchResourceProcessingStatus,
    publishSavedResourceProcessing,
    startResourceProcessing,
} from '../../../shared/api/resource-processing';
import { ProcessResourceModal } from './ProcessResourceModal';


import { flushProcessing, render, runningJob, started } from './resourceProcessing.test-utils';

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
    extendResourceProcessingBudget: vi.fn(),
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

async function renderDialog(element: ReactElement): Promise<HTMLElement> {
    await render(element);
    const dialog = document.body.querySelector<HTMLElement>('[role="dialog"]');
    if (!dialog) throw new Error('Missing resource processing dialog');
    return dialog;
}


function buttonWithText(dialog: HTMLElement, label: string): HTMLButtonElement {
    const button = [...dialog.querySelectorAll('button')]
        .find((candidate) => candidate.textContent.includes(label));
    if (!button) throw new Error(`Missing button: ${label}`);
    return button;
}

describe('Book budget currency', () => {

    it('retains the existing book limit and reported costs on resume', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, chunks_total: 191, saved_chunks: 166, remaining_chunks: 25,
            budget: { id: 'book-budget', limit_usd: 0.75, spent_usd: 0.20, reserved_usd: 0.10, remaining_usd: 0.45 } });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]')?.value).toBe('0.75');
        expect(dialog.textContent).toContain('166/191');
        const summary = dialog.querySelector('input[inputmode="decimal"]')?.closest('label')?.parentElement;
        assert(summary);
        expect([...summary.children].map(row => row.firstElementChild?.textContent)).toEqual([
            'Estimate', 'Spent', 'Reserved', 'Available balance', 'Spending limit ($)',
        ]);
        expect(summary.children[1]?.lastElementChild?.textContent).toBe('$0.20');
        expect(summary.children[2]?.lastElementChild?.textContent).toBe('$0.10');
        act(() => { buttonWithText(dialog, 'Process').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: 0.75, batch_size: 4, estimate_id: 'estimate-1' }));
    });

    it('lets the user pick reading granularity without a batch-size selector or collapsible details wall', async () => {
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(dialog.querySelector('details')).toBeNull();
        expect(dialog.querySelector('select')).toBeNull();
        const essentialRadio = dialog.querySelector<HTMLInputElement>('input[type="radio"][value="essential"]');
        expect(essentialRadio).not.toBeNull();
        expect(essentialRadio?.checked).toBe(false);
        act(() => { essentialRadio?.click(); });
        await flushProcessing();
        expect(estimateResourceProcessing).toHaveBeenLastCalledWith(
            expect.objectContaining({ resource_id: 'note-1', granularity: 'essential' }),
            expect.any(AbortSignal),
        );
        act(() => { buttonWithText(dialog, 'Process').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenLastCalledWith(
            expect.objectContaining({ resource_id: 'note-1', granularity: 'essential' }),
        );
    });

    it.each([
        { limit_usd: 5, spent_usd: 4.1, reserved_usd: .9 },
        { limit_usd: 21.5, spent_usd: 15.2, reserved_usd: 6.3, authorized_limit_usd: 21.5, additional_remaining_usd: 2 },
    ])('disables the action when the server reports an exactly exhausted fractional budget', async details => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults,
            budget: { id: 'exhausted', ...details, remaining_usd: 0 } });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="exhausted" onClose={vi.fn()} />);
        const process = buttonWithText(dialog, 'Process');
        expect(dialog.textContent).toContain('Available balance');
        expect(dialog.textContent).toContain('$0.00');
        expect(process.disabled).toBe(true);
        act(() => { process.click(); });
        await flushProcessing();
        expect(startResourceProcessing).not.toHaveBeenCalled();
    });
    it.each([0, 2])('uses the book-specific approval with %s dollars left on its supplement', async (remaining) => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults,
            budget: { id: 'approved-book', limit_usd: 21.5, authorized_limit_usd: 21.5, spent_usd: 8,
                reserved_usd: 3, remaining_usd: remaining, additional_remaining_usd: remaining } });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="approved-book" onClose={vi.fn()} />);
        const input = dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]');
        expect(input?.value).toBe('21.50');
        expect(dialog.textContent).toContain(`$${String(remaining)}.00`);
        const process = buttonWithText(dialog, 'Process');
        expect(process.disabled).toBe(remaining === 0);
        act(() => { process.click(); });
        await flushProcessing();
        if (remaining) expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: 21.5 }));
        else expect(startResourceProcessing).not.toHaveBeenCalled();
    });

    it('allows setting a spending limit above 5 USD and keeps Process enabled', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, cost_usd: 9.45 });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        const limit = dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]');
        expect(limit?.value).toBe('5.00');
        act(() => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(limit, '10');
            limit?.dispatchEvent(new Event('input', { bubbles: true }));
        });
        act(() => { limit?.dispatchEvent(new FocusEvent('focusout', { bubbles: true })); });
        expect(limit?.value).toBe('10.00');
        expect(buttonWithText(dialog, 'Process').disabled).toBe(false);
        act(() => { buttonWithText(dialog, 'Process').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: 10 }));
    });

    it('shows Flex tier on the model route while keeping the default batch size and limit', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults,
            provider: 'openai', model: 'gpt-6.1-sol', processing_tier: 'flex' });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(dialog.textContent).toContain('gpt-6.1-sol · openai · Flex');
        expect(dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]')?.value).toBe('5.00');
        expect(dialog.querySelector('select')).toBeNull();
        act(() => { buttonWithText(dialog, 'Process').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: 5, batch_size: 4 }));
    });

    it('shows an orange warning when the configured currency estimate exceeds available balance or limit', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults,
            provider: 'openrouter', model: 'openai/gpt-6.1-sol',
            display_currency: { code: 'EUR', symbol: '€', usd_rate: .89087, source: 'test', fetched_at: '2026-10-04' },
            cost_in_per_million_usd: .95, cost_out_per_million_usd: 4,
            cost_usd: 5.764, cost_with_repairs_usd: 24.512 });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        const input = dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]');
        expect(input?.getAttribute('aria-label')).toBe('Spending limit (€)');
        expect(input?.value).toBe('4.45');
        expect(dialog.textContent).toContain('€5.13');
        const warning = dialog.querySelector<HTMLElement>('[role="status"]');
        expect(warning?.textContent).toContain('Available balance or spending limit is below the estimate');
        expect(warning?.className).toContain('orange');
        expect(startResourceProcessing).not.toHaveBeenCalled();
        act(() => { buttonWithText(dialog, 'Process').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: 5 }));
    });

    it('shows each agent profile and its model in a paired run', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults,
            agent_id: 'builtin.llm-wiki.default', agent_name: 'Knowledge', agent_managed_by: 'builtin:llm-wiki',
            provider: 'openai', model: 'gpt-5.6-luna', cost_in_per_million_usd: .20, cost_out_per_million_usd: 1.20,
            review_agent_id: 'builtin.llm-wiki.reviewer', review_agent_name: 'Reading reviewer', review_agent_managed_by: 'builtin:llm-wiki',
            review_provider: 'openrouter', review_model: 'openai/gpt-6.2-sol',
            review_cost_in_per_million_usd: 3, review_cost_out_per_million_usd: 15 });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(dialog.textContent).toContain('Knowledge');
        expect(dialog.textContent).toContain('gpt-5.6-luna · openai');
        expect(dialog.textContent).toContain('Reading reviewer');
        expect(dialog.textContent).toContain('openai/gpt-6.2-sol · openrouter');
    });

    it('converts an edited currency amount to USD without replacing the stored budget on a rerender', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults,
            display_currency: { code: 'EUR', symbol: '€', usd_rate: .8, source: 'test', fetched_at: '2026-10-04' },
            budget: { id: 'book-budget', limit_usd: .75, spent_usd: .2, reserved_usd: .1, remaining_usd: .45 } });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        const input = dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]');
        expect(input?.value).toBe('0.60');
        act(() => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, '');
            input?.dispatchEvent(new Event('input', { bubbles: true }));
        });
        expect(input?.value).toBe('');
        act(() => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, '0.4');
            input?.dispatchEvent(new Event('input', { bubbles: true }));
        });
        expect(dialog.textContent).toContain('€0.16');
        act(() => { input?.dispatchEvent(new FocusEvent('focusout', { bubbles: true })); });
        expect(input?.value).toBe('0.40');
        act(() => { buttonWithText(dialog, 'Process').click(); });
        await flushProcessing();
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: .5 }));
    });

});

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
    act(() => { buttonWithText(dialog, 'Publish with warnings').click(); });
    const readConfirmation = () => {
        const confirm = [...document.body.querySelectorAll<HTMLElement>('[role="dialog"]')]
            .find(candidate => candidate.textContent.includes('Publish notes pending verification?'));
        assert(confirm, 'Missing the explicit warning confirmation');
        return confirm;
    };
    const confirm = readConfirmation();
    expect(confirm.textContent).toContain('“Pending verification” with the reason and source');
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

it('allows authorizing an additional budget extension when the estimate exceeds available budget', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(findResumableResourceProcessing).mockResolvedValue({
        ...runningJob, running: false, phase: 'partial', error: 'reading_budget_exhausted',
        budget: { id: 'book-1', limit_usd: 60, spent_usd: 34, reserved_usd: 25.9, remaining_usd: 0.1 },
    });
    vi.mocked(estimateResourceProcessing)
        .mockResolvedValueOnce({
            ...defaults,
            cost_usd: 9,
            budget: { id: 'book-1', limit_usd: 60, authorized_limit_usd: 60, spent_usd: 34, reserved_usd: 25.9, remaining_usd: 0.1, additional_remaining_usd: 0.1 },
        })
        .mockResolvedValueOnce({
            ...defaults,
            cost_usd: 9,
            budget: { id: 'book-1', limit_usd: 70, authorized_limit_usd: 70, spent_usd: 34, reserved_usd: 25.9, remaining_usd: 10.1, additional_remaining_usd: 10 },
        });
    vi.mocked(extendResourceProcessingBudget).mockResolvedValueOnce({
        id: 'book-1',
        limit_usd: 70,
        authorized_limit_usd: 70,
        spent_usd: 34,
        reserved_usd: 25.9,
        remaining_usd: 10.1,
        additional_remaining_usd: 10,
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="table-1" title="Book" onClose={vi.fn()} />);
    await flushProcessing();
    expect(dialog.textContent).toContain('reading_budget_exhausted');
    const extendButton = buttonWithText(dialog, 'Authorize extension');
    expect(extendButton).toBeTruthy();
    act(() => { extendButton.click(); });
    await flushProcessing();
    const extension = vi.mocked(extendResourceProcessingBudget).mock.calls[0]?.[0];
    assert(extension);
    const { operation_id: operationId, ...payload } = extension;
    expect(operationId).toMatch(/^[a-f0-9-]{36}$/);
    expect(payload).toEqual({
        resource_id: 'note-1',
        source_table_id: 'table-1',
        additional_usd: 8.9,
    });
    expect(dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]')?.value).toBe('70.00');
    expect(dialog.textContent).not.toContain('reading_budget_exhausted');
    expect(buttonWithText(dialog, 'Retry').disabled).toBe(false);
    expect(startResourceProcessing).not.toHaveBeenCalled();
});


it('waits for the refreshed balance before showing a saved budget refusal and retries the unchanged limit', async () => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    const budget = { id: 'existing', limit_usd: 19.476093095725, spent_usd: 6.03, reserved_usd: 0, remaining_usd: 13.446 };
    vi.mocked(findResumableResourceProcessing).mockResolvedValue({
        ...runningJob, running: false, phase: 'partial', error: 'reading_budget_exhausted',
        budget: { ...budget, limit_usd: 10.82, remaining_usd: 0.18 },
    });
    let finish!: () => void;
    const wait = new Promise<void>(resolve => { finish = resolve; });
    vi.mocked(estimateResourceProcessing).mockImplementation(async () => {
        await wait;
        return { ...defaults, budget, cost_usd: 8.65 };
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
    expect(dialog.textContent).not.toContain('reading_budget_exhausted');
    expect(buttonWithText(dialog, 'Retry').disabled).toBe(true);
    await act(async () => { finish(); await wait; });
    expect(dialog.textContent).not.toContain('reading_budget_exhausted');
    act(() => { buttonWithText(dialog, 'Retry').click(); });
    await flushProcessing();
    expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({ max_cost_usd: budget.limit_usd }));
});

it('separates saved fragments, reviewer progress, settled model costs and projections after a stop', async () => {
    vi.mocked(findResumableResourceProcessing).mockResolvedValue({
        ...runningJob, running: false, phase: 'partial', error: 'reading_batch_response_incomplete',
        reading_stop_reason: 'review_output_limit', chunks_done: 124, chunks_total: 124,
        review_done: 411, review_total: 529,
        reading_cost: {
            currency: { code: 'EUR', symbol: '€', usd_rate: 0.9, source: 'test', fetched_at: 'today' },
            models: [{ model: 'reviewer', calls: 277, cost_usd: 10 }],
            forecast_total_usd: 15, forecast_remaining_usd: 5, forecast_warning: true,
        },
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="table-1" onClose={vi.fn()} />);
    await flushProcessing();
    for (const phrase of ['124 of 124', '411 of 529', 'reviewer · 277', '€9.00', '€4.50', '€13.50',
        'forecast exceeds', 'Check spending before continuing', 'reviewer reached its response limit']) {
        expect(dialog.textContent).toContain(phrase);
    }
    expect(startResourceProcessing).not.toHaveBeenCalled();
});

it.each([['gap', 1.91], ['prudent', 2.30], ['custom', 0.41]] as const)(
    'authorizes only the selected %s amount in the displayed currency', async (choice, euros) => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        const budget = { id: 'book', limit_usd: 17.984062, spent_usd: 17.303703, reserved_usd: 0, remaining_usd: 0.680359 };
        const rate = 0.92421;
        vi.mocked(estimateResourceProcessing).mockResolvedValue({
            ...defaults, budget, cost_usd: 2.7458076,
            display_currency: { code: 'EUR', symbol: '€', usd_rate: rate, source: 'test', fetched_at: 'today' },
        });
        vi.mocked(extendResourceProcessingBudget).mockResolvedValue(budget);
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="table-1" onClose={vi.fn()} />);
        await flushProcessing();
        const button = buttonWithText(dialog, 'Authorize extension');
        expect(button.textContent).toContain('€1.91');
        const radio = dialog.querySelector<HTMLInputElement>(`input[value="${choice}"]`);
        assert(radio);
        act(() => { radio.click(); });
        if (choice === 'custom') {
            const field = dialog.querySelector<HTMLInputElement>('input[aria-label="Additional budget (€)"]');
            assert(field);
            for (const value of ['', '0', '-1', '1.234', '462.11', '0,41']) {
                act(() => {
                    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(field, value);
                    field.dispatchEvent(new Event('input', { bubbles: true }));
                });
                expect(button.disabled).toBe(value !== '0,41');
            }
        }
        expect(button.textContent).toContain('€' + euros.toFixed(2));
        expect(extendResourceProcessingBudget).not.toHaveBeenCalled();
        act(() => { button.click(); });
        await flushProcessing();
        expect(extendResourceProcessingBudget).toHaveBeenCalledTimes(1);
        expect(vi.mocked(extendResourceProcessingBudget).mock.calls[0]?.[0].additional_usd).toBeCloseTo(euros / rate, 10);
        expect(startResourceProcessing).not.toHaveBeenCalled();
    },
);

it.each([0, 7])('shows estimated phases in the display currency with %i audit samples', async samples => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    vi.mocked(estimateResourceProcessing).mockResolvedValue({
        ...defaults, cost_usd: 10.5,
        display_currency: { code: 'EUR', symbol: '€', usd_rate: 0.9, source: 'test', fetched_at: 'today' },
        phase_costs: { reading_usd: 1, visual_usd: 2, corrections_usd: 3, audit_usd: 4, contingency_usd: 0.5, audit_samples: samples },
    });
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
    await flushProcessing();
    const details = dialog.querySelector('summary')?.parentElement;
    expect(details?.textContent).toContain('Estimated cost by phase');
    for (const value of ['€0.90', '€1.80', '€2.70', '€3.60', '€9.00', '€0.45', samples ? '7 comparable calls' : 'general estimate']) {
        expect(details?.textContent).toContain(value);
    }
    expect(startResourceProcessing).not.toHaveBeenCalled();
});

it.each(['cost', 'evidence'] as const)('shows a live %s warning without restarting the book', async review_alert => {
    const job = { ...runningJob, chunks_total: 12, reading_cost: { review_alert, forecast_warning: false, models: [] } };
    vi.mocked(findResumableResourceProcessing).mockResolvedValue(job);
    vi.mocked(fetchResourceProcessingStatus).mockResolvedValue(job);
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="table-1" onClose={vi.fn()} />);
    await flushProcessing();
    expect(dialog.textContent).toContain(review_alert === 'cost' ? 'more than doubled' : 'requested more evidence');
    expect(startResourceProcessing).not.toHaveBeenCalled();
});

it('keeps a live forecast warning distinct from a request to resume', async () => {
    const job = { ...runningJob, chunks_total: 28, reading_cost: { forecast_warning: true, models: [] } };
    vi.mocked(findResumableResourceProcessing).mockResolvedValue(job);
    vi.mocked(fetchResourceProcessingStatus).mockResolvedValue(job);
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="table-1" onClose={vi.fn()} />);
    await flushProcessing();
    expect(dialog.textContent).toContain('Processing continues with the current spending limit');
    expect(dialog.textContent).not.toContain('Check spending before continuing');
    expect(startResourceProcessing).not.toHaveBeenCalled();
});

it.each(['leave', 'approve', 'failure'] as const)('handles a forecast pause when the user chooses %s', async choice => {
    const defaults = await vi.mocked(estimateResourceProcessing)({});
    const budget = { id: 'book', limit_usd: 1, spent_usd: 0.61, remaining_usd: 0.39, reserved_usd: 0 };
    vi.mocked(findResumableResourceProcessing).mockResolvedValue({
        ...runningJob, running: false, phase: 'partial', error: 'reading_budget_forecast_exceeded',
        budget, chunks_done: 28, chunks_total: 28, granularity: 'essential',
        reading_cost: { forecast_total_usd: 1.11, forecast_remaining_usd: 0.50, forecast_warning: true, models: [] },
    });
    vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, budget, cost_usd: 0.04 });
    if (choice === 'failure') vi.mocked(extendResourceProcessingBudget).mockRejectedValueOnce(new Error('offline'));
    else vi.mocked(extendResourceProcessingBudget).mockResolvedValue({ ...budget, limit_usd: 1.11, remaining_usd: 0.5 });
    const close = vi.fn();
    const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources" onClose={close} />);
    await flushProcessing();
    for (const value of ['Processing paused', '$0.61', '$1.00', '$1.11', '$0.11']) expect(dialog.textContent).toContain(value);
    expect(dialog.textContent).not.toContain('Retry');
    expect(startResourceProcessing).not.toHaveBeenCalled();
    if (choice === 'leave') {
        act(() => { buttonWithText(dialog, 'Leave paused').click(); });
        await flushProcessing();
        expect(close).toHaveBeenCalled();
        expect(extendResourceProcessingBudget).not.toHaveBeenCalled();
        expect(startResourceProcessing).not.toHaveBeenCalled();
        return;
    }
    const button = buttonWithText(dialog, 'Increase budget and continue');
    act(() => { button.click(); button.click(); });
    await flushProcessing();
    expect(extendResourceProcessingBudget).toHaveBeenCalledTimes(1);
    expect(extendResourceProcessingBudget).toHaveBeenCalledWith(expect.objectContaining({ additional_usd: 0.11 }));
    if (choice === 'failure') {
        expect(startResourceProcessing).not.toHaveBeenCalled();
        expect(dialog.textContent).toContain('Could not extend');
    } else {
        expect(startResourceProcessing).toHaveBeenCalledTimes(1);
        expect(startResourceProcessing).toHaveBeenCalledWith(expect.objectContaining({
            max_cost_usd: 1.11, force: false, granularity: 'essential', estimate_id: 'estimate-1',
        }));
    }
});

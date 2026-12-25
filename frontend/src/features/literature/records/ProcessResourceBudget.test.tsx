import { buttonWithText, renderDialog } from './resourceBudget.test-utils';
import React, { act } from 'react';
import { assert, describe, expect, it, vi } from 'vitest';

import { estimateResourceProcessing, extendResourceProcessingBudget, findResumableResourceProcessing, fetchResourceProcessingStatus, startResourceProcessing } from '../../../shared/api/resource-processing';
import { ProcessResourceModal } from './ProcessResourceModal';

import { flushProcessing, runningJob } from './resourceProcessing.test-utils';

describe('Book budget currency', () => {

    it('retains the existing book limit and reported costs on resume', async () => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        vi.mocked(estimateResourceProcessing).mockResolvedValue({ ...defaults, chunks_total: 191, saved_chunks: 166, remaining_chunks: 25,
            budget: { id: 'book-budget', limit_usd: 0.75, spent_usd: 0.20, reserved_usd: 0.10, remaining_usd: 0.45 } });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" onClose={vi.fn()} />);
        expect(dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]')?.value).toBe('0.75');
        expect(dialog.textContent).toContain('166/191');
        const limit = dialog.querySelector<HTMLInputElement>('input[inputmode="decimal"]');
        assert(limit);
        const label = limit.labels?.[0];
        expect(label?.textContent).toBe('Spending limit ($)');
        expect(label?.control).toBe(limit);
        const summary = limit.parentElement?.parentElement;
        assert(summary);
        expect([...summary.children].map(row => row.firstElementChild?.textContent)).toEqual([
            'Estimate?', 'Spent', 'Reserved', 'Available balance?', 'Spending limit ($)?',
        ]);
        const helpButtons = [...summary.querySelectorAll<HTMLButtonElement>('sup button')];
        expect(helpButtons.map(btn => btn.getAttribute('aria-label'))).toEqual([
            'Estimate', 'Available balance', 'Spending limit ($)',
        ]);
        expect(helpButtons.every(btn => Boolean(btn.getAttribute('title')?.trim()))).toBe(true);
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


it.each(['reading_budget_pending_cost', 'reading_budget_exhausted'] as const)(
    'offers a manual extension after %s even when the estimate fits the available balance', async (error) => {
        const defaults = await vi.mocked(estimateResourceProcessing)({});
        const rate = 0.934;
        const budget = { id: 'existing', limit_usd: 10.352, authorized_limit_usd: 10.352,
            spent_usd: 9.501, reserved_usd: 0.401, remaining_usd: 0.45, additional_remaining_usd: 0.45 };
        vi.mocked(findResumableResourceProcessing).mockResolvedValue({
            ...runningJob, running: false, phase: 'partial', published_with_warnings: true, error, budget,
        });
        vi.mocked(estimateResourceProcessing).mockResolvedValue({
            ...defaults, budget, cost_usd: 0.118, saved_chunks: 8, remaining_chunks: 0,
            pending_review_steps: ['audit', 'synthesis'],
            display_currency: { code: 'EUR', symbol: '€', usd_rate: rate, source: 'test', fetched_at: 'today' },
            pending_verifications: [{ fragment: '11', page: '20', excerpt: 'Original source', reason: 'Unresolved' }],
        });
        vi.mocked(extendResourceProcessingBudget).mockResolvedValue({
            ...budget, limit_usd: 11, authorized_limit_usd: 11, remaining_usd: 1.098,
        });
        const dialog = await renderDialog(<ProcessResourceModal isOpen noteId="note-1" sourceTableId="table-1" onClose={vi.fn()} />);
        await flushProcessing();
        const button = buttonWithText(dialog, 'Authorize extension');
        const field = dialog.querySelector<HTMLInputElement>('input[aria-label="Additional budget (€)"]');
        assert(field);
        expect(button.disabled).toBe(true);
        expect(dialog.textContent).toContain('no reliable minimum');
        expect(dialog.textContent.indexOf('Additional budget (€)')).toBeLessThan(
            dialog.textContent.indexOf('Pending verifications (1)'),
        );
        expect(dialog.textContent).not.toContain('Exact gap');
        expect(dialog.textContent).not.toContain('Publish now');
        act(() => {
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(field, '0,60');
            field.dispatchEvent(new Event('input', { bubbles: true }));
        });
        expect(extendResourceProcessingBudget).not.toHaveBeenCalled();
        expect(button.disabled).toBe(false);
        act(() => { button.click(); });
        await flushProcessing();
        expect(extendResourceProcessingBudget).toHaveBeenCalledTimes(1);
        expect(vi.mocked(extendResourceProcessingBudget).mock.calls[0]?.[0].additional_usd).toBeCloseTo(0.60 / rate, 10);
        expect(startResourceProcessing).not.toHaveBeenCalled();
    },
);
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

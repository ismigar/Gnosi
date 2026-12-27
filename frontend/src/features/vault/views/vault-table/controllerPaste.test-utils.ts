import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { transportFetch } from '../../../../shared/api/transports';
import { pushModalLayer } from '../../../../shared/hooks/useModalKeyboard';
import type { VaultTableProps } from './types';
import type { TableController } from './useTableController';

type MountController = (extra?: Partial<VaultTableProps>) => {
  model: () => TableController;
  unmount: () => void;
};

export function registerControllerPasteTests(mountController: MountController) {
  it('lets the browser copy selected dialog text before resuming cell shortcuts', () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    vi.stubGlobal('navigator', { clipboard: { writeText } });
    const table = mountController();
    act(() => { table.model().setActiveCell({ rowId: 'a', field: 'Text' }); table.model().claimKeyboard(); });
    const dialog = document.body.appendChild(document.createElement('div'));
    dialog.textContent = 'Translation instructions';
    const modal = pushModalLayer({ current: dialog });
    const copy = () => document.body.dispatchEvent(new KeyboardEvent('keydown', {
      key: 'c', metaKey: true, bubbles: true, cancelable: true,
    }));
    try {
      window.getSelection()?.selectAllChildren(dialog);
      expect(copy()).toBe(true);
      expect(writeText).not.toHaveBeenCalled();
    } finally {
      window.getSelection()?.removeAllRanges();
      dialog.remove();
      modal.release();
    }
    expect(copy()).toBe(false);
    expect(writeText).toHaveBeenCalledWith('alpha');
  });
  it('fills the selected range with relative formulas and preserves the source', async () => {
    const table = mountController({ notes: [
      { id: 'one', title: 'One', metadata: { Score: '=B1*2' } },
      { id: 'two', title: 'Two', metadata: { Score: 0 } },
      { id: 'three', title: 'Three', metadata: { Score: 0 } },
    ] });
    const rows = table.model().navRows;
    act(() => { table.model().setAnchorCell({ rowId: rows[0]?.id ?? '', field: 'Score' }); table.model().setActiveCell({ rowId: rows[2]?.id ?? '', field: 'Score' }); });
    await act(async () => { await table.model().fillDown(); });
    expect(transportFetch).toHaveBeenCalledWith('/api/vault/pages/two', expect.objectContaining({ body: JSON.stringify({ metadata: { Score: '=B2*2' } }) }));
    expect(transportFetch).toHaveBeenCalledWith('/api/vault/pages/three', expect.objectContaining({ body: JSON.stringify({ metadata: { Score: '=B3*2' } }) }));
    table.unmount();
  });
  it('pastes into noncontiguous selected rows and uses fresh external clipboard text', async () => {
    const readText = vi.fn().mockResolvedValue('external');
    vi.stubGlobal('navigator', { clipboard: { readText, writeText: vi.fn().mockResolvedValue(undefined) } });
    const table = mountController();
    act(() => { table.model().setActiveCell({ rowId: 'a', field: 'Text' }); });
    act(() => { table.model().handleCopyCells(); table.model().selectAll(['parent', 'b']); });
    await act(async () => { await table.model().handlePasteCells(); });
    expect(transportFetch).toHaveBeenCalledWith('/api/vault/pages/parent', expect.objectContaining({ body: JSON.stringify({ metadata: { Text: 'external' } }) }));
    expect(transportFetch).toHaveBeenCalledWith('/api/vault/pages/b', expect.objectContaining({ body: JSON.stringify({ metadata: { Text: 'external' } }) }));
    expect(transportFetch).toHaveBeenCalledTimes(2);
    table.unmount();
  });
  it('resolves formula ranges and selected-row paste beyond the loaded batch', async () => {
    const rows = Array.from({ length: 220 }, (_, index) => ({ id: `row-${String(index)}`, title: String(index).padStart(3, '0'), metadata: { Score: index, Text: index === 0 ? '=SUM(B1:B220)' : '' } }));
    const table = mountController({ notes: rows, schema: { Score: 'number', Text: 'text' }, activeView: { id: 'large', sorts: [{ field: 'title', direction: 'asc' }] } });
    const first = table.model().noteById.get('row-0');
    if (!first) throw new Error('Missing first row');
    expect(table.model().navRows.length).toBeLessThan(220);
    expect(table.model().getCalculatedFieldValue('Text', first)).toBe(24090);
    act(() => { table.model().setActiveCell({ rowId: 'row-0', field: 'Score' }); });
    // Internal copies work when the system clipboard is unavailable.
    vi.stubGlobal('navigator', { clipboard: { readText: vi.fn().mockRejectedValue(new Error('denied')) } });
    act(() => { table.model().handleCopyCells(); table.model().selectAll(['row-219']); });
    await act(async () => { await table.model().handlePasteCells(); });
    expect(transportFetch).toHaveBeenCalledWith('/api/vault/pages/row-219', expect.objectContaining({ body: JSON.stringify({ metadata: { Score: 0 } }) }));
    table.unmount();
  });
  it('keeps paste available when a row-selection checkbox has focus', async () => {
    vi.stubGlobal('navigator', { clipboard: { readText: vi.fn().mockResolvedValue('42') } });
    const table = mountController();
    const checkbox = document.createElement('input'); checkbox.type = 'checkbox';
    table.model().tableContainerRef.current?.append(checkbox);
    act(() => { table.model().setActiveCell({ rowId: 'a', field: 'Score' }); table.model().selectAll(['b']); table.model().claimKeyboard(); });
    checkbox.focus();
    await act(async () => { checkbox.dispatchEvent(new KeyboardEvent('keydown', { key: 'v', ctrlKey: true, bubbles: true, cancelable: true })); await Promise.resolve(); });
    expect(transportFetch).toHaveBeenCalledWith('/api/vault/pages/b', expect.objectContaining({ body: JSON.stringify({ metadata: { Score: 42 } }) }));
    table.unmount();
  });
  it('broadcasts one value across a two-dimensional selection', async () => {
    const table = mountController({ schema: { Score: 'number', Text: 'text' } });
    act(() => { table.model().setActiveCell({ rowId: 'a', field: 'Score' }); table.model().setAnchorCell({ rowId: 'b', field: 'Text' }); });
    await act(async () => { await table.model().handlePasteCells('42'); });
    expect(transportFetch).toHaveBeenCalledTimes(2);
    for (const id of ['a', 'b']) expect(table.model().noteById.get(id)?.metadata).toMatchObject({ Score: 42, Text: '42' });
    table.unmount();
  });
}

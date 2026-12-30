import { fetchVaultPage, patchVaultPage } from '../../../../shared/api/vaults';
import { notifyError } from '../../../../shared/notifications/notifyError';
import { patchVaultTablePage } from '../../../../shared/api/vault-table';
import { transportFetch } from '../../../../shared/api/transports';
import { subscribeWindowEvent } from '../../../../shared/platform/browser-events';
import { PaneVisibilityContext } from '../../../../shared/ui/PaneVisibility';
import { OPTION_COLOR_PALETTE } from '../../../../shared/records/model/optionCatalogUtils';
import { act, useLayoutEffect, type Key } from 'react';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../../tests/mount-react';
import { useTableController, type TableController } from './useTableController';
import { TableLayout } from './TableLayout';
import { keyboardOwnership } from './keyboardOwnership';
import type { TableNote, VaultTableProps } from './types';
import type { TableVirtualizerOptions } from './tableVirtualizerStore';
const fixture = vi.hoisted(() => ({
  t: (key: string, fallback?: unknown): string => typeof fallback === 'string' ? fallback : key,
  emptyVirtualRows: false, virtualKeys: null as Key[] | null,
  isEnabled: () => false, getSettings: () => ({}),
  virtualizer: { scrollToIndex: vi.fn(), measureElement: vi.fn() },
  preview: { close: vi.fn(), getTitleProps: () => ({}), active: null, preview: null, openForKeyboard: vi.fn() },
}));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: fixture.t, i18n: { language: 'en' } }) }));
vi.mock('./useTableVirtualizer', () => ({ useTableVirtualizer: (options: TableVirtualizerOptions) => ({
  rowVirtualizer: fixture.virtualizer, virtTotalSize: options.count * 56,
  virtualRows: Array.from({ length: fixture.emptyVirtualRows ? 0 : options.count }, (_, index) => ({ index, key: fixture.virtualKeys?.[index] ?? options.getItemKey?.(index) ?? index, start: index * 56, end: (index + 1) * 56, size: 56, lane: 0 })),
}) }));
vi.mock('../../../../shared/plugins/usePlugins', () => ({ usePlugins: () => ({ isEnabled: fixture.isEnabled, getPluginSettings: fixture.getSettings }) }));
vi.mock('../../../../shared/auth/auth-context', () => ({ useAuth: () => ({ user: { name: 'Fixture' } }) }));
vi.mock('../../../../shared/i18n/useLocaleSettings', () => ({ useLocaleSettings: () => ({ numberLocale: 'en-US', dateLocale: 'en-US' }) }));
vi.mock('../../../../shared/editor/useTitlePreview', () => ({ useTitlePreview: () => fixture.preview }));
vi.mock('../../../../shared/api/vault-table', () => ({ patchVaultTablePage: vi.fn(), createVaultTablePage: vi.fn(), executeVaultTableButtonAction: vi.fn() }));
vi.mock('../../../../shared/api/vaults', async importOriginal => ({
  ...await importOriginal<typeof import('../../../../shared/api/vaults')>(), fetchVaultPage: vi.fn(), patchVaultPage: vi.fn(),
}));
vi.mock('../../../../shared/api/transports', () => ({ transportFetch: vi.fn() }));
vi.mock('../../../../shared/api/brain', () => ({ fetchLlmWikiConfig: vi.fn() }));
vi.mock('../../../../shared/api/vault-schema', () => ({ fetchOptionCatalogs: vi.fn(), removeTableOption: vi.fn() }));
vi.mock('../../../../shared/notifications/notifyError', () => ({ notifyError: vi.fn() }));
vi.mock('../../../../shared/notifications/toast', () => ({ toast: Object.assign(vi.fn(), { success: vi.fn(), error: vi.fn() }) }));
const cleanups: (() => void)[] = [];
const frames: FrameRequestCallback[] = [];
const row = (id: string): TableNote => ({ id, title: id, metadata: { Text: `value-${id}`, table_id: 'table' } });
const rows = [row('a'), row('b'), row('c')] as const;
beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true); vi.clearAllMocks(); frames.length = 0; fixture.emptyVirtualRows = false; fixture.virtualKeys = null;
  vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => { frames.push(callback); return frames.length; });
  vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} unobserve() {} });
  keyboardOwnership.owner = null;
});
afterEach(() => { for (const cleanup of cleanups.splice(0)) cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); });
function mountTable(extra: Partial<VaultTableProps> = {}) {
  let model: TableController | undefined;
  const props: VaultTableProps = { notes: rows, schema: { Text: 'text' }, activeView: { id: 'view', table_id: 'table', sorts: [], visibleProperties: ['title', 'Text'] }, onNoteSelect: vi.fn(), ...extra };
  function Probe({ input }: { input: VaultTableProps }) {
    const current = useTableController(input); useLayoutEffect(() => { model = current; });
    return <TableLayout model={current} />;
  }
  const tree = (input: VaultTableProps, visible = true) => <PaneVisibilityContext.Provider value={visible}><Probe input={input} /></PaneVisibilityContext.Provider>;
  const mounted = mountTestComponent(tree(props)); cleanups.push(mounted.unmount);
  return { ...mounted, model: () => { if (!model) throw new Error('Missing table model'); return model; },
    refresh: (next: Partial<VaultTableProps>, visible = true) => { mounted.render(tree({ ...props, ...next }, visible)); } };
}
function viewport(container: HTMLElement) {
  const found = container.querySelector<HTMLElement>('[data-vault-table-scroll]');
  if (!found) throw new Error('Missing table viewport'); return found;
}
it.each([false, true])('keeps every catalog status legible independently of its color (list=%s)', isListView => {
  const options = OPTION_COLOR_PALETTE.map((color, i) => ({ name: `State ${String(i)}`, color }));
  const table = mountTable({
    isListView,
    notes: options.map(({ name }) => ({ id: name, title: name, metadata: { Text: name } })),
    schema: { Text: 'status', Text_config: { options } },
  });
  const cells = [...table.container.querySelectorAll('td[data-grid-field="Text"]')];
  expect(cells.map(cell => cell.textContent).sort()).toEqual(options.map(option => option.name).sort());
  const colors = cells.map(cell => cell.querySelector<HTMLElement>('[aria-hidden=true]')?.style.backgroundColor);
  expect(colors.every(Boolean)).toBe(true);
  expect(new Set(colors).size).toBe(options.length);
  expect(cells.every(cell => !cell.querySelector('[style*="color"]:not([aria-hidden=true])'))).toBe(true);
});
it('reveals the active cell and returns to a scrolling title in a narrow pane', () => {
  const table = mountTable();
  const scroll = viewport(table.container);
  const title = scroll.querySelector<HTMLElement>('td[data-title-cell]');
  const gutter = title?.previousElementSibling;
  const text = title?.nextElementSibling;
  if (!title || !gutter || !text) throw new Error('Missing first data row');
  Object.defineProperty(scroll, 'clientWidth', { value: 390 });
  title.style.position = 'relative';
  vi.spyOn(gutter, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 112, 48));
  vi.spyOn(title, 'getBoundingClientRect').mockImplementation(() => new DOMRect(112 - scroll.scrollLeft, 0, 250, 48));
  vi.spyOn(text, 'getBoundingClientRect').mockImplementation(() => new DOMRect(362 - scroll.scrollLeft, 0, 180, 48));
  act(() => { table.model().moveCursor(0, 1, false); });
  expect(text.getBoundingClientRect().right).toBeLessThanOrEqual(scroll.clientWidth);
  expect(text.getAttribute('data-active-cell')).toBe('true');
  expect(table.container.querySelector<HTMLInputElement>('[aria-label="table.formula_input"]')?.value).toBe(text.textContent);
  act(() => { table.model().moveCursor(0, -1, true); });
  expect(scroll.scrollLeft).toBe(0);
  expect(title.getAttribute('data-active-cell')).toBe('true');
  expect(text.getAttribute('aria-selected')).toBe('true');
});
it('keeps the loaded window, selected column and scroll when unrelated records are inserted', () => {
  const original = Array.from({ length: 160 }, (_, index) => row(`row-${String(index)}`));
  const table = mountTable({ notes: original });
  act(() => { table.model().setVisibleRowsCount(150); table.model().setActiveCell({ rowId: 'row-120', field: 'Text' }); });
  const scroll = viewport(table.container); scroll.scrollTop = 6200; scroll.scrollLeft = 175;
  table.refresh({ notes: [row('new'), ...original] });
  expect(table.model().visibleRowsCount).toBe(150);
  expect(table.model().activeCell).toEqual({ rowId: 'row-120', field: 'Text' });
  expect(table.model().navRowIndexById.has('row-120')).toBe(true);
  expect(scroll.scrollTop).toBe(6200); expect(scroll.scrollLeft).toBe(175);
});
it('preserves a surviving input, focus and caret when refreshed records reorder', () => {
  const table = mountTable();
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); table.model().setEditingCell({ rowId: 'b', field: 'Text', originalMetaKey: 'Text' }); });
  const selector = '[data-grid-row="b"][data-grid-field="Text"] input, [data-grid-row="b"][data-grid-field="Text"] textarea';
  const input = table.container.querySelector<HTMLInputElement | HTMLTextAreaElement>(selector);
  if (!input) throw new Error('Missing cell editor'); input.focus(); input.setSelectionRange(1, 4);
  table.refresh({ notes: [rows[2], rows[0], { ...rows[1], title: 'Renamed' }] });
  expect(table.container.querySelector(selector)).toBe(input);
  expect(document.activeElement).toBe(input);
  expect(input.selectionStart).toBe(1); expect(input.selectionEnd).toBe(4);
  expect(table.model().noteById.get('b')?.title).toBe('Renamed');
});
it('loads the new batch containing an active record moved by refreshed values', () => {
  const original = Array.from({ length: 160 }, (_, index) => row(`row-${String(index)}`));
  const table = mountTable({ notes: original });
  act(() => { table.model().setActiveCell({ rowId: 'row-0', field: 'Text' }); });
  table.refresh({ notes: [...original].reverse() });
  expect(table.model().activeCell).toEqual({ rowId: 'row-0', field: 'Text' });
  expect(table.model().navRowIndexById.has('row-0')).toBe(true);
  expect(table.model().visibleRowsCount).toBe(200);
});
it('falls back within a surviving column when the selected record disappears, without stealing editor focus', () => {
  const table = mountTable();
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); });
  const outside = document.createElement('input'); document.body.appendChild(outside); cleanups.push(() => { outside.remove(); });
  outside.focus(); table.refresh({ notes: [rows[0], rows[2]] });
  expect(table.model().activeCell).toEqual({ rowId: 'a', field: 'Text' });
  expect(document.activeElement).toBe(outside);
});
it('returns to an already retained cell and range without centering or changing either scroll axis', () => {
  const restored = vi.fn(); const table = mountTable({ onRecordFocusRestored: restored });
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); table.model().setAnchorCell({ rowId: 'a', field: 'Text' }); });
  const scroll = viewport(table.container); scroll.scrollTop = 84; scroll.scrollLeft = 130;
  fixture.virtualizer.scrollToIndex.mockClear();
  table.refresh({ restoreRecordFocus: { recordId: 'b', requestId: 'return' } });
  expect(table.model().activeCell).toEqual({ rowId: 'b', field: 'Text' });
  expect(table.model().anchorCell).toEqual({ rowId: 'a', field: 'Text' });
  expect(fixture.virtualizer.scrollToIndex).not.toHaveBeenCalled();
  expect(scroll.scrollTop).toBe(84); expect(scroll.scrollLeft).toBe(130);
  expect(restored).toHaveBeenCalledWith('return');
  const outside = document.createElement('textarea'); document.body.appendChild(outside); cleanups.push(() => { outside.remove(); });
  outside.focus(); for (const frame of frames.splice(0)) frame(0);
  expect(document.activeElement).toBe(outside);
});

it('clears both cell references when the last record is removed and consumes its return request', () => {
  const restored = vi.fn(); const table = mountTable({ notes: [rows[0]], onRecordFocusRestored: restored });
  act(() => { table.model().setActiveCell({ rowId: 'a', field: 'Text' }); table.model().setAnchorCell({ rowId: 'a', field: 'title' }); });
  table.refresh({ notes: [], restoreRecordFocus: { recordId: 'a', requestId: 'deleted' } });
  expect(table.model().activeCell).toBeNull(); expect(table.model().anchorCell).toBeNull();
  expect(restored).toHaveBeenCalledExactlyOnceWith('deleted');
});

it('keeps virtualized space available while the hidden viewport has no measured rows', () => {
  const table = mountTable();
  fixture.emptyVirtualRows = true;
  table.refresh({ notes: [...rows] });
  const spacer = table.container.querySelector<HTMLTableCellElement>('tr[aria-hidden="true"] td');
  expect(spacer?.style.height).toBe(`${String(rows.length * 56)}px`);
});

it('does not run queued focus restoration after its pane becomes inactive', () => {
  const table = mountTable();
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); });
  table.refresh({ restoreRecordFocus: { recordId: 'b', requestId: 'queued-return' } });
  viewport(table.container).focus();
  table.refresh({}, false);
  const focus = vi.spyOn(viewport(table.container), 'focus');
  for (const frame of frames.splice(0)) frame(0);
  expect(focus).not.toHaveBeenCalled();
});

it('keeps editor identity and caret while virtualizer keys lag behind reordered descriptors', () => {
  const table = mountTable();
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); table.model().setEditingCell({ rowId: 'b', field: 'Text', originalMetaKey: 'Text' }); });
  const selector = '[data-grid-row="b"][data-grid-field="Text"] input, [data-grid-row="b"][data-grid-field="Text"] textarea';
  const input = table.container.querySelector<HTMLInputElement | HTMLTextAreaElement>(selector);
  if (!input) throw new Error('Missing cell editor');
  input.focus(); input.setSelectionRange(1, 4);
  fixture.virtualKeys = table.model().virtualRows.map(item => item.key);
  table.refresh({ notes: [rows[2], rows[0], rows[1]] });
  expect(table.container.querySelector(selector)).toBe(input);
  expect(document.activeElement).toBe(input);
  expect([input.selectionStart, input.selectionEnd]).toEqual([1, 4]);
});
it('preserves selection when refreshed values move its record into a collapsed group', () => {
  const grouped = rows.map((note, i) => ({ ...note, metadata: { ...note.metadata, Text: i === 2 ? 'right' : 'left' } }));
  const table = mountTable({ notes: grouped, activeView: { id: 'view', table_id: 'table', groupBy: 'Text', visibleProperties: ['title', 'Text'] } });
  act(() => { table.model().setExpandedGroups(new Set(['left'])); });
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); table.model().setAnchorCell({ rowId: 'a', field: 'Text' }); });
  table.refresh({ notes: grouped.map(note => note.id === 'b' ? { ...note, metadata: { ...note.metadata, Text: 'right' } } : note), activeView: { id: 'view', table_id: 'table', groupBy: 'Text', visibleProperties: ['title', 'Text'] } });
  expect(table.model().expandedGroups.has('right')).toBe(true);
  expect(table.model().activeCell).toEqual({ rowId: 'b', field: 'Text' });
  expect(table.model().anchorCell).toEqual({ rowId: 'a', field: 'Text' });
});
it('respects an intentional collapse without reopening the selected record group', () => {
  const grouped = rows.map(note => ({ ...note, metadata: { ...note.metadata, Text: 'left' } }));
  const table = mountTable({ notes: grouped, activeView: { id: 'view', table_id: 'table', groupBy: 'Text' } });
  act(() => { table.model().setExpandedGroups(new Set(['left'])); });
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); });
  act(() => { table.model().setExpandedGroups(new Set()); });
  expect(table.model().expandedGroups.has('left')).toBe(false);
});

it('preserves selection when a refreshed record becomes a child of another collapsed group', () => {
  const grouped = rows.map((note, i) => ({ ...note, metadata: { ...note.metadata, Text: i === 2 ? 'right' : 'left' } }));
  const activeView = { id: 'view', table_id: 'table', groupBy: 'Text', enableSubitems: true };
  const table = mountTable({ notes: grouped, activeView });
  act(() => { table.model().setExpandedGroups(new Set(['left'])); });
  act(() => { table.model().setActiveCell({ rowId: 'b', field: 'Text' }); table.model().setAnchorCell({ rowId: 'a', field: 'Text' }); });
  table.refresh({ notes: grouped.map(note => note.id === 'b' ? { ...note, metadata: { ...note.metadata, parent_id: 'c' } } : note), activeView });
  expect(table.model().expandedRows.has('c')).toBe(true);
  expect(table.model().expandedGroups.has('right')).toBe(true);
  expect(table.model().activeCell).toEqual({ rowId: 'b', field: 'Text' });
  expect(table.model().anchorCell).toEqual({ rowId: 'a', field: 'Text' });
});

it('preserves selected rendered root whose parent is excluded by a view filter', () => {
  const initial = rows.map(note => ({...note, metadata:{...note.metadata, Text:'left', Keep:note.id === 'c' ? 'no':'yes', ...(note.id === 'b' ? {parent_id:'c'}:{})}}));
  const view = {id:'view',table_id:'table',groupBy:'Text',enableSubitems:true,filters:[{field:'Keep',operator:'equals',value:'yes'}]};
  const table = mountTable({notes:initial,schema:{Text:'text',Keep:'text'},activeView:view});
  act(() => {table.model().setExpandedGroups(new Set(['left']));table.model().setExpandedRows(new Set(['c']));});
  act(() => {table.model().setActiveCell({rowId:'b',field:'Text'});table.model().setAnchorCell({rowId:'a',field:'Text'});});
  expect(table.model().sortedNotes.map(note=>note.id)).toEqual(['a','b']);
  table.refresh({notes:initial.map(note => note.id === 'b' ? {...note,metadata:{...note.metadata,Text:'right'}}:note),schema:{Text:'text',Keep:'text'},activeView:view});
  expect(table.model().expandedGroups.has('right')).toBe(true);
  expect(table.model().activeCell).toEqual({rowId:'b',field:'Text'});
  expect(table.model().anchorCell).toEqual({rowId:'a',field:'Text'});
});

it('compacts a period cell when focus leaves the editor, even without changing the date', () => {
  const table = mountTable({
    notes: [{ ...rows[0], metadata: { ...rows[0].metadata, Period: '2026-08-02/2026-08-09' } }],
    schema: { Period: 'period' },
    activeView: { id: 'view', table_id: 'table', sorts: [], visibleProperties: ['title', 'Period'] },
  });
  const cell = table.container.querySelector('[data-grid-row="a"][data-grid-field="Period"]');
  if (!cell) throw new Error('Missing period cell');
  act(() => { table.model().setEditingCell({ rowId: 'a', field: 'Period', originalMetaKey: 'Period' }); });
  const [start, end] = cell.querySelectorAll<HTMLInputElement>('input[type="text"]');
  if (!start || !end) throw new Error('Missing period boundaries');
  act(() => { start.focus(); });
  const editorSurface = start.parentElement;
  if (!editorSurface) throw new Error('Missing date editor surface');
  act(() => { editorSurface.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })); });
  expect(document.activeElement).toBe(start);
  act(() => { end.focus(); });
  expect(cell.contains(end)).toBe(true);
  expect(document.activeElement).toBe(end);
  act(() => { end.blur(); });
  expect(cell.querySelector('input')).toBeNull();
  expect(cell.textContent).toContain('2026');
  expect(table.model().editingCell).toBeNull();
});

it('compacts an unchanged author cell when focus leaves its controls', () => {
  const table = mountTable({
    schema: { Authors: 'autoria' },
    activeView: { id: 'view', table_id: 'table', sorts: [], visibleProperties: ['title', 'Authors'] },
  });
  const cell = table.container.querySelector('[data-grid-row="a"][data-grid-field="Authors"]');
  if (!cell) throw new Error('Missing author cell');
  act(() => { table.model().setEditingCell({ rowId: 'a', field: 'Authors', originalMetaKey: 'Authors' }); });
  const author = cell.querySelector('button');
  if (!author) throw new Error('Missing add author button');
  act(() => { author.focus(); });
  act(() => { author.blur(); });
  expect(cell.contains(author)).toBe(false);
  expect(table.model().editingCell).toBeNull();
});

it('saves author deletion when leaving an editor whose wrapper has focus', async () => {
  const table = mountTable({
    notes: [{ ...rows[0], metadata: { ...rows[0].metadata, Authors: [{ nom: 'Ada' }] } }],
    schema: { Authors: 'autoria' },
    activeView: { id: 'view', table_id: 'table', sorts: [], visibleProperties: ['title', 'Authors'] },
  });
  const cell = table.container.querySelector('[data-grid-row="a"][data-grid-field="Authors"]');
  if (!cell) throw new Error('Missing author cell');
  act(() => { table.model().setEditingCell({ rowId: 'a', field: 'Authors', originalMetaKey: 'Authors' }); });
  const remove = cell.querySelector('[title="Delete"]');
  if (!remove) throw new Error('Missing remove author control');
  act(() => { remove.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true })); });
  expect(patchVaultTablePage).not.toHaveBeenCalled();
  await act(async () => { viewport(table.container).focus(); await Promise.resolve(); });
  expect(patchVaultTablePage).toHaveBeenCalledExactlyOnceWith('a', { metadata: { Authors: [] } });
  expect(table.model().editingCell).toBeNull();
});

it('does not steal focus or start a title edit while the table search changes', () => {
  const results = [{ ...rows[1], title: 'Zettelkasten', metadata: { ...rows[1].metadata, Text: 'Zettelkasten' } }, { ...rows[2], title: 'Zettel method', metadata: { ...rows[2].metadata, Text: 'Zettel method' } }];
  const table = mountTable({ notes: results });
  const search = document.createElement('input');
  search.setAttribute('type', 'search');
  document.body.appendChild(search);
  cleanups.push(() => { search.remove(); });
  act(() => { viewport(table.container).focus(); table.model().setActiveCell({ rowId: 'b', field: 'title' }); });
  const flushFocus = () => { act(() => { for (const frame of frames.splice(0)) frame(0); }); };
  flushFocus();
  expect(table.model().activeCell).toEqual({ rowId: 'b', field: 'title' });
  search.focus();
  for (const key of ['z', 'e', 't', 't']) {
    act(() => { document.activeElement?.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true })); });
    search.value += key;
    table.refresh({ searchTerm: search.value, notes: [...results] });
    expect(table.model().navRows.map(row => row.id)).toContain('b');
    flushFocus();
    expect(document.activeElement).toBe(search);
    expect(table.model().editingCell).toBeNull();
  }
  expect(patchVaultTablePage).not.toHaveBeenCalled();
  expect(transportFetch).not.toHaveBeenCalled();
});

it('requires explicit title editing and never saves a draft on blur or Escape', () => {
  const table = mountTable();
  const grid = viewport(table.container);
  const titleCell = table.container.querySelector<HTMLElement>('[data-title-cell="b"]');
  if (!titleCell) throw new Error('Missing fixture title cell');
  const before = titleCell.textContent;
  const trigger = (target: EventTarget, key: string) => {
    act(() => { target.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true })); });
  };
  const editor = () => titleCell.querySelector<HTMLInputElement>('input');

  act(() => { grid.focus(); table.model().setActiveCell({ rowId: 'b', field: 'title' }); });
  trigger(grid, 'x');
  expect(editor()).toBeNull();

  trigger(grid, 'F2');
  const draft = editor();
  if (!draft) throw new Error('Explicit F2 should open the title editor');
  draft.value = 'Accidental text';
  act(() => { draft.dispatchEvent(new FocusEvent('focusout', { bubbles: true })); });
  expect(editor()).toBeNull();
  expect(titleCell.textContent).toBe(before);
  expect(transportFetch).not.toHaveBeenCalled();

  trigger(grid, 'Enter');
  const second = editor();
  if (!second) throw new Error('Explicit Enter should open the title editor');
  second.value = 'Cancel me';
  trigger(second, 'Escape');
  expect(editor()).toBeNull();
  expect(titleCell.textContent).toBe(before);
  expect(transportFetch).not.toHaveBeenCalled();
});

function titleKeys(target: HTMLElement, key: string, modifiers: KeyboardEventInit = {}) {
  const event = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, key, ...modifiers });
  target.dispatchEvent(event);
  return event;
}
function editTitle(table: ReturnType<typeof mountTable>, id: string, draft: string) {
  act(() => {
    viewport(table.container).focus();
    table.model().setActiveCell({ rowId: id, field: 'title' });
    table.model().beginEditActive();
  });
  const input = table.container.querySelector<HTMLInputElement>(`[data-title-cell="${id}"] input`);
  if (!input) throw new Error('Missing title editor');
  input.value = draft;
  return input;
}
function titleServer() {
  const server = { title: 'a', revision: 1 };
  vi.mocked(fetchVaultPage).mockReset().mockImplementation(id => Promise.resolve({
    id, title: server.title, etag: String(server.revision), content: 'original body', folder: '', metadata: { unrelated: 'preserve' },
  }));
  vi.mocked(patchVaultPage).mockReset().mockImplementation((id, patch) => {
    if (patch.expected_etag !== String(server.revision) || typeof patch.title !== 'string') return Promise.reject(new Error('Conflict'));
    server.title = patch.title;
    server.revision++;
    return Promise.resolve({ id, status: 'success', message: '', title: server.title, content: 'original body', folder: '', metadata: { unrelated: 'preserve' } });
  });
  return server;
}
it('restores a title saved with Enter even if Cmd+Z arrives before the save completes, and redoes via Ctrl+Shift+Z', async () => {
  const server = titleServer();
  const table = mountTable();
  const input = editTitle(table, 'a', 'New title');
  const grid = viewport(table.container);
  const external = vi.fn();
  const unsubscribe = subscribeWindowEvent('keydown', external);
  try {
    act(() => { expect(titleKeys(input, 'z', { metaKey: true }).defaultPrevented).toBe(false); });
    expect(patchVaultPage).not.toHaveBeenCalled();
    act(() => { titleKeys(input, 'Enter'); });
    await act(async () => { expect(titleKeys(grid, 'z', { metaKey: true }).defaultPrevented).toBe(true); await Promise.resolve(); });
    expect(external).not.toHaveBeenCalled();
    expect(patchVaultPage).toHaveBeenNthCalledWith(1, 'a', { title: 'New title', expected_etag: '1' }, expect.anything());
    expect(patchVaultPage).toHaveBeenNthCalledWith(2, 'a', { title: 'a', expected_etag: '2' }, expect.anything());
    expect(table.model().noteById.get('a')?.title).toBe('a');
    await act(async () => { expect(titleKeys(grid, 'Z', { ctrlKey: true, shiftKey: true }).defaultPrevented).toBe(true); await Promise.resolve(); });
    expect(patchVaultPage).toHaveBeenNthCalledWith(3, 'a', { title: 'New title', expected_etag: '3' }, expect.anything());
    expect(server.title).toBe('New title');
    expect(table.model().noteById.get('a')?.title).toBe('New title');
  } finally { unsubscribe(); }
});
it('does not undo a title overwritten elsewhere or steal undo from another input', async () => {
  const server = titleServer();
  const table = mountTable();
  const input = editTitle(table, 'a', 'My title');
  await act(async () => { titleKeys(input, 'Enter'); await Promise.resolve(); });
  const search = document.createElement('input');
  document.body.append(search);
  try {
    search.focus();
    expect(titleKeys(search, 'z', { ctrlKey: true }).defaultPrevented).toBe(false);
    expect(patchVaultPage).toHaveBeenCalledTimes(1);
    server.title = 'Newer title';
    server.revision++;
    const grid = viewport(table.container);
    grid.focus();
    await act(async () => { expect(titleKeys(grid, 'z', { metaKey: true }).defaultPrevented).toBe(true); await Promise.resolve(); });
    expect(patchVaultPage).toHaveBeenCalledTimes(1);
    expect(notifyError).toHaveBeenCalledWith('table-title-history', expect.any(Error), 'table.title_history_error');
    expect(server.title).toBe('Newer title');
  } finally { search.remove(); }
});

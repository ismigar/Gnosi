import { ACTIVE_VAULT_ID_KEY, storageSet } from '../../../shared/api/vault-context';
import { currentRequestContext } from '../../../shared/api/request-context';
import { defineStorageKey, removeStorage, stringStorageCodec } from '../../../shared/platform/browser-storage';
import { type ReactElement } from 'react';
import { recordScope } from './recordBatch';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import * as vault from '../../../shared/api/vaults';
import * as views from '../../../shared/api/vault-views';
import { CATALOG, DETAIL, PAGE, PAGE_ID, OTHER_ID, installApiDefaults, pageBookmarks, renderActions, toastMocks } from './test-support';
vi.mock('../../../shared/api/vaults');
vi.mock('../../../shared/api/vault-views');
vi.mock('../../../shared/api/daily-notes');
vi.mock('../../../shared/api/drawings');
let harness: Awaited<ReturnType<typeof renderActions>>;
beforeEach(async () => {
  vi.clearAllMocks();
  installApiDefaults();
  harness = await renderActions();
  await harness.run(state => { state.setRegistry(CATALOG); state.setPages([PAGE]); });
});
afterEach(async () => { await harness.unmount(); });
describe('editor and page mutations', () => {
    it('tracks only confirmed bulk deletions and treats 404 as already deleted', async () => {
        vi.mocked(vault.deleteVaultPageInBatch).mockRejectedValueOnce({ response: { status: 404 } }).mockRejectedValueOnce({ response: { status: 403 } });
        await harness.run(state => state.handleDeleteSelected(new Set([PAGE_ID, OTHER_ID])));
        expect(harness.current.undoStack).toEqual([{ type: 'delete', scope: recordScope(), ids: [PAGE_ID] }]);
        expect(harness.current.redoStack).toEqual([]);
    });
    it('pins undo and queued writes to their originating vault', async () => {
        const original = currentRequestContext().vaultId;
        const key = defineStorageKey(ACTIVE_VAULT_ID_KEY, stringStorageCodec);
        const reset = () => {
            if (original) storageSet(ACTIVE_VAULT_ID_KEY, original);
            else removeStorage(key);
        };
        try {
            await harness.run(state => state.handleDeleteSelected(new Set([PAGE_ID])));
            const render = toastMocks.call.mock.lastCall?.[0] as (item: { id: string }) =>
                ReactElement<{ children: ReactElement<{ onClick: () => void }>[] }>;
            const undo = render({ id: 'notice' }).props.children[1];
            expect(undo).toBeDefined();
            storageSet(ACTIVE_VAULT_ID_KEY, 'another-vault');
            await harness.run(state => { undo?.props.onClick(); return state.undoLastOperation(); });
            expect(vault.restoreVaultPageInBatch).not.toHaveBeenCalled();
            reset();
            const remove = vi.mocked(vault.deleteVaultPageInBatch).mockClear();
            let finish!: () => void;
            const pending = new Promise<void>(resolve => { finish = resolve; });
            remove.mockImplementation(async id => {
                await pending;
                return { id, status: 'soft_deleted', retention_days: 90 };
            });
            await harness.run(async state => {
                const done = state.handleDeleteSelected(new Set(['a', 'b', 'c', 'd', 'e']));
                storageSet(ACTIVE_VAULT_ID_KEY, 'another-vault');
                finish();
                await done;
            });
            expect(remove).toHaveBeenCalledTimes(4);
            expect(harness.current.undoStack).toHaveLength(1);
        } finally { reset(); }
    });
    it('keeps a completely failed undo available for retry', async () => {
        vi.mocked(vault.restoreVaultPageInBatch).mockRejectedValueOnce({ response: { status: 503 } });
        await harness.run(state => { state.setUndoStack([{ type: 'delete', scope: recordScope(), ids: [PAGE_ID] }]); });
        await harness.run(state => state.undoLastOperation());
        expect(harness.current.undoStack).toEqual([{ type: 'delete', scope: recordScope(), ids: [PAGE_ID] }]);
        expect(harness.current.redoStack).toEqual([]);
    });
    it('moves only successful redo IDs back to undo after partial failure', async () => {
        vi.mocked(vault.deleteVaultPageInBatch).mockRejectedValueOnce({ response: { status: 404 } }).mockRejectedValueOnce({ response: { status: 403 } });
        await harness.run(state => { state.setRedoStack([{ type: 'delete', scope: recordScope(), ids: [PAGE_ID, OTHER_ID] }]); });
        await harness.run(state => state.redoLastOperation());
        expect(harness.current.undoStack).toEqual([{ type: 'delete', scope: recordScope(), ids: [PAGE_ID] }]);
        expect(harness.current.redoStack).toEqual([]);
    });
    it('rolls back relation undo locally when its metadata patch fails', async () => {
        const operation = { type: 'relation_unlink' as const, pageId: PAGE_ID, field: 'Relation', metadataKey: 'fld_relation', previousValue: ['one', 'two'], nextValue: ['one'] };
        vi.mocked(vault.patchVaultPage).mockRejectedValueOnce(new Error('synthetic relation failure'));
        await harness.run(state => { state.setUndoStack([operation]); state.setTabs([{ ...PAGE, metadata: { fld_relation: ['one'] } }]); });
        await harness.run(state => state.undoLastOperation());
        expect(harness.current.undoStack).toEqual([operation]);
        expect(harness.current.tabs[0]?.metadata?.fld_relation).toEqual(['one']);
        expect(vault.patchVaultPage).toHaveBeenCalledWith(PAGE_ID, { metadata: { fld_relation: ['one', 'two'] } });
    });
  it('keeps body content on metadata-only updates and updates every visible cache', async () => {
    const row = { ...PAGE, content: 'do not lose' };
    await harness.run(state => {
      state.setTabs([row]);
      state.setPages([row]);
      state.setTableNotes([row]);
      state.setVisibleTableRecordsById({ table: [row] });
    });
    await harness.run(state => { state.handleEditorUpdate(PAGE_ID, undefined, { title: 'Renamed', metadata: { favorite: true } }); });
    for (const row of [harness.current.tabs[0], harness.current.pages[0], harness.current.tableNotes[0], harness.current.visibleTableRecordsById.table?.[0]]) {
      expect(row).toMatchObject({ title: 'Renamed', content: 'do not lose', metadata: { favorite: true } });
    }
    expect(harness.current.globalIndex[PAGE_ID]).toBe('Renamed');
    expect(vault.saveVaultPage).not.toHaveBeenCalled();
  });
  it('renames only the title and leaves etag mediation to the shared API', async () => {
    await harness.run(state => state.handleRenamePage(PAGE_ID, 'New title'));
    expect(vault.patchVaultPage).toHaveBeenCalledWith(PAGE_ID, { title: 'New title' });
  });
  it('uses the canonical page bookmark action without writing page content or metadata', async () => {
    await harness.run(state => { state.setTabs([{ ...PAGE, content: 'body' }]); });
    await harness.run(state => state.handleToggleFavorite(PAGE_ID));
    expect(pageBookmarks.setPage).toHaveBeenCalledWith(PAGE_ID, 'Page', true);
    expect(harness.current.bookmarkedPageIds.has(PAGE_ID)).toBe(true);
    expect(vault.patchVaultPage).not.toHaveBeenCalled();
    expect(harness.current.tabs[0]?.content).toBe('body');
  });
  it('can add and remove pages whose titles exceed the bookmark name limit', async () => {
    const title = 'Long page title '.repeat(20);
    await harness.run(state => { state.setTabs([{ ...PAGE, title, content: 'keep body' }]); });
    await harness.run(state => state.handleToggleFavorite(PAGE_ID));
    const label = pageBookmarks.setPage.mock.calls[0]?.[1];
    expect(label).toBeTruthy();
    expect(label?.length).toBeLessThanOrEqual(200);
    expect(harness.current.bookmarkedPageIds.has(PAGE_ID)).toBe(true);
    await harness.run(state => state.handleToggleFavorite(PAGE_ID));
    expect(pageBookmarks.setPage).toHaveBeenLastCalledWith(PAGE_ID, label, false);
    expect(harness.current.bookmarkedPageIds.has(PAGE_ID)).toBe(false);
    expect(harness.current.tabs[0]?.title).toBe(title);
    expect(harness.current.tabs[0]?.content).toBe('keep body');
    expect(vault.patchVaultPage).not.toHaveBeenCalled();
  });
  it('uses a saved-view route for table stars without writing a synthetic page id', async () => {
    await harness.run(state => { state.setTabs([{ id: 'table:table', tableId: 'table', title: 'Table view', isTable: true }]); state.setActiveViewId('kanban'); });
    await harness.run(state => state.handleToggleFavorite('table:table'));
    expect(pageBookmarks.setRoute).toHaveBeenCalledWith('/knowledge/table/table/view/kanban', 'Table view', true);
    expect(pageBookmarks.setPage).not.toHaveBeenCalled();
    expect(vault.patchVaultPage).not.toHaveBeenCalled();
  });
  it.each(['favorite', 'rename'] as const)('preserves newer saved text when %s sees an older page snapshot', async action => {
    let storedContent = 'newer autosaved text';
    vi.mocked(vault.fetchVaultPage).mockResolvedValue({ ...DETAIL, content: 'older snapshot' });
    vi.mocked(vault.saveVaultPage).mockImplementation((_id, input) => {
      storedContent = input.content;
      return Promise.resolve({ ...DETAIL, status: 'updated', message: 'updated' });
    });
    vi.mocked(vault.patchVaultPage).mockImplementation((_id, input) => {
      if (typeof input.content === 'string') storedContent = input.content;
      return Promise.resolve({ ...DETAIL, status: 'updated', message: 'updated' });
    });
    await harness.run(state => action === 'favorite'
      ? state.handleToggleFavorite(PAGE_ID)
      : state.handleRenamePage(PAGE_ID, 'Renamed'));
    expect(storedContent).toBe('newer autosaved text');
  });
  it('keeps page data and bookmark membership on a failed bookmark write', async () => {
    await harness.run(state => { state.setTabs([{ ...PAGE, content: 'keep body' }]); });
    pageBookmarks.setPage.mockRejectedValueOnce(new Error('synthetic bookmark failure'));
    await harness.run(state => state.handleToggleFavorite(PAGE_ID));
    expect(harness.current.bookmarkedPageIds.has(PAGE_ID)).toBe(false);
    expect(harness.current.pages[0]?.metadata?.favorite).toBeUndefined();
    expect(harness.current.tabs[0]?.content).toBe('keep body');
    expect(vault.patchVaultPage).not.toHaveBeenCalled();
  });
  it('passes board updates unchanged and rethrows failures for optimistic rollback', async () => {
    const error = new Error('synthetic rejected patch');
    vi.mocked(vault.patchVaultPage).mockRejectedValueOnce(error);
    await expect(harness.current.handleUpdateNote(PAGE_ID, { metadata: { fld_status: 'Done' } })).rejects.toBe(error);
    expect(vault.patchVaultPage).toHaveBeenCalledWith(PAGE_ID, { metadata: { fld_status: 'Done' } });
  });
  it('persists parent moves in both the top-level and metadata fields', async () => {
    await harness.run(state => state.handleMovePage(PAGE_ID, OTHER_ID));
    expect(vault.patchVaultPage).toHaveBeenCalledWith(PAGE_ID, { parent_id: OTHER_ID, metadata: { parent_id: OTHER_ID } });
  });
  it('patches option catalogs using stable field IDs', async () => {
    await harness.run(state => state.handleAddSchemaOption('table', 'fld_status', [{ name: 'New', color: 'blue' }]));
    expect(vault.patchVaultTableProperty).toHaveBeenCalledWith('table', 'fld_status', { config: { options: [{ name: 'New', color: 'blue' }] } });
  });
});
describe('templates and views', () => {
  it.each([null, PAGE_ID])('creates a wiki page under %s without table metadata', async parentId => {
    await harness.run(state => state.createTabPage('Child', { parentId }));
    expect(vault.createVaultPage).toHaveBeenCalledWith({
      title: 'Child', content: '', parent_id: parentId, is_database: false,
    });
  });
  it('uses the chosen template and keeps the entered title', async () => {
    const metadata = { is_template: true, is_default_template: true, table_id: 'other', Status: 'Draft' };
    vi.mocked(vault.fetchVaultPage).mockResolvedValueOnce({ ...DETAIL, metadata, content: 'Template body' });
    await harness.run(state => state.createTabPage('Article', { tableId: 'other', templateId: PAGE_ID }));
    expect(vault.fetchVaultPage).toHaveBeenCalledWith(PAGE_ID);
    expect(vault.createVaultPage).toHaveBeenCalledWith({
      title: 'Article', content: 'Template body', is_database: false,
      metadata: { table_id: 'other', database_table_id: 'other', Status: 'Draft', is_template: false, is_default_template: false },
    });
  });
    it('keeps nested metadata intact when applying shared default formulas', async () => {
        const values = ['one', 'two'];
        await harness.run(state => { state.setRegistry({ ...CATALOG, tables: [{ ...CATALOG.tables[0], id: 'table', name: 'Table', database_id: 'db', properties: [{ name: 'Copy', type: 'text', defaultFormula: '{Relation}' }] }] }); });
        const result = harness.current.applySchemaDefaults('table', { Relation: values, extension: { flag: true } });
        expect(result).toEqual({ Relation: values, extension: { flag: true }, Copy: 'one,two' });
        expect(result.Relation).toBe(values);
    });
  it('respects an explicit blank record even with a default template', async () => {
    await harness.run(state => { state.setPages([{ ...PAGE, metadata: { table_id: 'table', is_template: true, is_default_template: true } }]); });
    await harness.run(state => state.createTabPage('Blank', { tableId: 'table', templateId: null }));
    expect(vault.fetchVaultPage).not.toHaveBeenCalled();
    expect(vault.createVaultPage).toHaveBeenCalledWith({
      title: 'Blank', content: '', is_database: false, metadata: { table_id: 'table', database_table_id: 'table' },
    });
  });
  it('rejects a template moved to another table before submission', async () => {
    vi.mocked(vault.fetchVaultPage).mockResolvedValueOnce({ ...DETAIL, metadata: { is_template: true, table_id: 'other' } });
    await expect(harness.current.createTabPage('Article', { tableId: 'table', templateId: PAGE_ID })).rejects.toThrow();
    expect(vault.createVaultPage).not.toHaveBeenCalled();
  });
  it('creates records from explicit templates without persisting their template ID', async () => {
    vi.mocked(vault.fetchVaultPage).mockResolvedValueOnce({ ...DETAIL, title: 'Template', content: 'template body', metadata: { id: 'template', is_template: true, marker: 'keep' } });
    await harness.run(state => state.handleAddNewNote('table', 'template'));
    expect(vault.createVaultPage).toHaveBeenCalledWith({
      title: 'Template', content: 'template body', is_database: false,
      metadata: { id: undefined, is_template: false, marker: 'keep', table_id: 'table', database_table_id: 'table' }
    });
  });
  it('retains the distinct create-record flag reset for default templates', async () => {
    vi.mocked(vault.fetchVaultPage).mockResolvedValueOnce({ ...DETAIL, title: 'Template', metadata: { is_template: true, is_default_template: true } });
    await harness.run(state => state.handleCreateRecordForTable('table', 'template'));
    expect(vault.createVaultPage).toHaveBeenCalledWith(expect.objectContaining({ metadata: { is_template: false, is_default_template: false, id: undefined, table_id: 'table', database_table_id: 'table' } }));
  });
  it('never saves the virtual default view', async () => {
    await harness.run(state => state.handleUpdateView({ id: 'default', name: 'Ignored' }));
    expect(views.updateVaultView).not.toHaveBeenCalled();
  });
  it('retains main-view canonicalization and column descriptor payloads', async () => {
    const custom = { id: 'custom', table_id: 'table', name: 'Custom', type: 'table', visibleProperties: [{ tableId: 'table', fieldKey: 'Status' }] };
    await harness.run(state => { state.setRegistry({ ...CATALOG, views: [...CATALOG.views, custom] }); });
    await harness.run(state => state.handleUpdateView({ id: 'custom', table_id: 'table', visibleProperties: ['Status'] }));
    expect(views.updateVaultView).toHaveBeenCalledWith('custom', { id: 'custom', table_id: 'table', visibleProperties: [{ tableId: 'table', fieldKey: 'Status' }], is_main: false });
  });
  it('gives a virtual main view a unique identity before saving its reordered columns', async () => {
    vi.mocked(views.createVaultView).mockResolvedValue({ id: 'saved-main' });
    await harness.run(state => state.handleUpdateView({ id: 'default', table_id: 'table', visibleProperties: ['title', 'Date', 'Status'] }));
    expect(views.createVaultView).toHaveBeenCalledWith(expect.objectContaining({ table_id: 'table', visibleProperties: ['title', 'Date', 'Status'], is_main: true }));
    expect(vi.mocked(views.createVaultView).mock.calls[0]?.[0]?.id).not.toBe('default');
    expect(views.updateVaultView).not.toHaveBeenCalled();
    expect(harness.current.activeViewId).toBe('saved-main');
  });
  it.each([
    { name: 'Page copy', embedded: true, hidden: true },
    { name: 'Published copy', embedded: false, hidden: false, is_main: false },
    { name: 'Taula principal', embedded: false, hidden: false, is_main: false },
  ])('keeps the saved page view "$name" out of legacy main-view selection and migration', async options => {
    const copy = { id: 'page-copy', table_id: 'table', type: 'table', ...options,
      sorts: [{ field: 'Date', direction: 'desc' }] };
    await harness.run(state => { state.setRegistry({ ...CATALOG, views: [copy] }); });
    expect(harness.current.getTableViews('table').map(v => v.id)).toEqual(['default', copy.id]);
    expect(harness.current.getPreferredInitialViewId([copy])).toBe('default');
    await harness.run(state => { state.migrateMainViewForTable('table'); });
    expect(views.updateVaultView).not.toHaveBeenCalled();
  });
  it('preserves reordered main columns in rendering, saves and migration', async () => {
    const main = { id: 'main-columns', table_id: 'table', name: 'Main Table', type: 'table', is_main: true, visibleProperties: ['title', 'Date', 'Status'] };
    await harness.run(state => { state.setRegistry({ ...CATALOG, views: [main] }); });
    expect(harness.current.getTableViews('table')[0]?.visibleProperties).toEqual(main.visibleProperties);
    await harness.run(state => state.handleUpdateView({ ...main, visibleProperties: ['title', 'Status', 'Date'] }));
    expect(views.updateVaultView).toHaveBeenCalledWith(main.id, expect.objectContaining({ visibleProperties: ['title', 'Status', 'Date'], is_main: true }));
    vi.mocked(views.updateVaultView).mockClear();
    await harness.run(state => { state.setRegistry({ ...CATALOG, views: [main] }); });
    await harness.run(state => { state.migrateMainViewForTable('table'); });
    expect(views.updateVaultView).toHaveBeenCalled();
    for (const [, patch] of vi.mocked(views.updateVaultView).mock.calls) expect(patch.visibleProperties).toEqual(main.visibleProperties);
  });
  it('creates dashboards with the existing JSON body and metadata', async () => {
    await harness.run(state => { state.handleOpenCreatePrompt(null, false, false, true); });
    await harness.run(state => { state.setPromptModal(previous => ({ ...previous, inputValue: 'Dashboard' })); });
    await harness.run(state => state.executeCreateContent());
    expect(vault.createVaultPage).toHaveBeenCalledWith({ title: 'Dashboard', content: '{\n  \n}', parent_id: null, is_database: false, metadata: { is_dashboard: true, content_format: 'json' } });
  });
});

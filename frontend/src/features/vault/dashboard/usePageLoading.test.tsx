import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { createInstance } from 'i18next';
import { expect, it, vi } from 'vitest';
import { usePageLoading } from './usePageLoading';

const pageId = '11111111-1111-4111-8111-111111111111';
vi.mock('../../../shared/api/vaults', () => ({
    fetchVaultPage: vi.fn(() => Promise.resolve({ id: '11111111-1111-4111-8111-111111111111', title: 'Favorite', content: 'Saved text', metadata: {} })),
    resolveVaultTitle: vi.fn(),
}));
vi.mock('../../../shared/notifications/notifyError', () => ({ notifyError: vi.fn() }));
vi.mock('../../../shared/routing/vaultRouting', () => ({
    knowledgeDocumentType: () => 'page', vaultPath: () => '/synthetic/knowledge',
}));

it.each([null, 'table-id'])('opens a favorite while catalogs remain pending (table %s)', async tableId => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
    const pendingCatalog = new Promise<never>(() => {});
    const context: Parameters<typeof usePageLoading>[0] = {
        activeTabId: null, activeLoadAbortRef: { current: null }, consumedRecordReturnFocusRef: { current: null },
        setConsumedRecordReturnFocus: vi.fn(), globalIndex: {}, navigate: vi.fn(), nestedPath: undefined,
        pageRequestAbortersRef: { current: new Map() }, pageRequestInFlightRef: { current: new Map() },
        pages: [], pagesRef: { current: [] }, recordReturnFocusSequenceRef: { current: 0 },
        setActiveTabId: vi.fn(), setActiveTableId: vi.fn(), setRecordReturnFocus: vi.fn(),
        setTabs: vi.fn(), setViewMode: vi.fn(), t: createInstance().t, tabs: [],
        fetchFullPages: vi.fn(() => pendingCatalog), fetchPagesByTable: vi.fn(() => pendingCatalog),
        pushToHistory: vi.fn(), resolvePageTableId: () => tableId,
    };
    let loader: ReturnType<typeof usePageLoading> | undefined;
    function Harness() { loader = usePageLoading(context); return null; }
    const root = createRoot(document.createElement('div'));
    try {
        act(() => { root.render(<Harness />); });
        await act(async () => { await loader?.loadPage(pageId); });
        expect(context.setActiveTabId).toHaveBeenCalledWith(pageId);
        expect(context.setTabs).toHaveBeenCalledTimes(1);
        expect(context.setViewMode).toHaveBeenCalledWith('editor');
        expect(context.pushToHistory).toHaveBeenCalledWith({ type: 'editor', id: pageId, resourceType: 'page' });
        expect(context.fetchFullPages).toHaveBeenCalledTimes(1);
        if (tableId) expect(context.fetchPagesByTable).toHaveBeenCalledWith(tableId);
    } finally {
        act(() => { root.unmount(); });
        vi.unstubAllGlobals();
    }
}, 2000);

import { fetchVaultPage } from '../../../shared/api/vaults';
import { inFlightSaves } from '../editor/editorState';

it('reloads an open page tab and bumps reloadNonce when content changes, skipping in-flight saves', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
    vi.mocked(fetchVaultPage).mockResolvedValueOnce({
        id: pageId,
        title: 'Book',
        content: '<!-- gnosi:resource-thesis -->\n\nNew abstract\n\n<!-- /gnosi:resource-thesis -->\n\n# Notes',
        metadata: { 'Processat pel Cervell': '2026-12-25' },
        etag: 'etag-1',
        folder: '',
    });
    let currentTabs = [{ id: pageId, title: 'Book', content: '# Notes', metadata: {} }];
    const setTabs = vi.fn((updater: unknown) => {
        if (typeof updater === 'function') currentTabs = (updater as (prev: typeof currentTabs) => typeof currentTabs)(currentTabs);
    });
    const context: Parameters<typeof usePageLoading>[0] = {
        activeTabId: pageId, activeLoadAbortRef: { current: null }, consumedRecordReturnFocusRef: { current: null },
        setConsumedRecordReturnFocus: vi.fn(), globalIndex: {}, navigate: vi.fn(), nestedPath: undefined,
        pageRequestAbortersRef: { current: new Map() }, pageRequestInFlightRef: { current: new Map() },
        pages: [], pagesRef: { current: [] }, recordReturnFocusSequenceRef: { current: 0 },
        setActiveTabId: vi.fn(), setActiveTableId: vi.fn(), setRecordReturnFocus: vi.fn(),
        setTabs, setViewMode: vi.fn(), t: createInstance().t, tabs: currentTabs,
        fetchFullPages: vi.fn(() => Promise.resolve([])), fetchPagesByTable: vi.fn(() => Promise.resolve()),
        pushToHistory: vi.fn(), resolvePageTableId: () => null,
    };
    let loader: ReturnType<typeof usePageLoading> | undefined;
    function Harness() { loader = usePageLoading(context); return null; }
    const root = createRoot(document.createElement('div'));
    try {
        act(() => { root.render(<Harness />); });
        let ok = false;
        await act(async () => { ok = Boolean(await loader?.reloadOpenPageTab(pageId)); });
        expect(ok).toBe(true);
        expect(currentTabs[0]?.content).toContain('New abstract');
        expect((currentTabs[0] as { reloadNonce?: number } | undefined)?.reloadNonce).toBe(1);

        inFlightSaves.set(pageId, { content: 'Local draft', metadata: {}, timestamp: Date.now(), promise: Promise.resolve() });
        await act(async () => { ok = Boolean(await loader?.reloadOpenPageTab(pageId)); });
        expect(ok).toBe(false);
    } finally {
        inFlightSaves.delete(pageId);
        act(() => { root.unmount(); });
        vi.unstubAllGlobals();
    }
}, 2000);

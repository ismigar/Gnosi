import { act, StrictMode, useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { resetApiTestStorage } from '../../../../tests/api-request';
import type { DashboardController } from './useDashboardController';
import { useDocumentTabs } from './useDocumentTabs';
import { useVaultHome } from './useVaultHome';
import { useSavedWorkspaces } from './useSavedWorkspaces';
import type { Tab, ViewMode } from './types';

const mocks = vi.hoisted(() => ({ vault: 'one', page: vi.fn(), loadHome: vi.fn() }));
vi.mock('../../../shared/api/vault-home', () => ({ fetchVaultHome: () => Promise.resolve('home') }));
vi.mock('../../../shared/api/vault-context', () => ({ getActiveVaultId: () => mocks.vault }));
vi.mock('../../../shared/api/vaults', () => ({ fetchVaultPage: mocks.page }));
vi.mock('../../../shared/api/drawings', () => ({ fetchDrawing: vi.fn() }));

const original: Tab[] = [
    { id: 'note', title: 'Note', content: 'Draft' },
    { id: 'pdf', title: 'Book', isPdf: true, kind: 'pdf', src: '/book.pdf', location: { pageNumber: 8 } },
    { id: 'missing', title: 'Deleted' },
];
let actions: ReturnType<typeof useDocumentTabs>;
let current: DashboardController;
function Session({ initial, route }: { initial: Tab[]; route?: string }) {
    const [tabs, setTabs] = useState(initial);
    const [activeTabId, setActiveTabId] = useState<string | null>(initial.at(1)?.id ?? initial[0]?.id ?? null);
    const [splitTabIds, setSplitTabIds] = useState(initial.length > 1 ? ['note'] : []);
    const [splitTableIds, setSplitTableIds] = useState<string[]>([]);
    const directTable = route?.startsWith('table/');
    const [viewMode, setViewMode] = useState<ViewMode>(directTable ? 'table' : 'editor');
    const [activeViewId, setActiveViewId] = useState(directTable ? 'by-author' : null);
    const [paneSizes, setPaneSizes] = useState([55, 45]);
    const dashboard = {
        loadPage: mocks.loadHome, tabs, setTabs, activeTabId, setActiveTabId, splitTabIds, setSplitTabIds, splitTableIds, setSplitTableIds,
        paneSizes, setPaneSizes, activeTableId: directTable ? 'books' : null, activeViewId, loading: false, isRegistryLoading: false,
        nestedPath: route, viewMode, setViewMode, registry: { tables: [{ id: 'books' }], views: [] },
        activeLoadAbortRef: useRef(null), pageRequestAbortersRef: useRef(new Map<string, AbortController>()),
        setActiveTableId: vi.fn(), setActiveViewId, pushToHistory: vi.fn(),
    } as unknown as DashboardController;
    const handlers = useDocumentTabs(dashboard);
    useVaultHome(dashboard);
    useSavedWorkspaces(dashboard);
    useLayoutEffect(() => {
        current = dashboard;
        actions = handlers;
    });
    return null;
}
const env = globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean };
afterEach(() => {
    resetApiTestStorage();
    mocks.vault = 'one';
    delete env.IS_REACT_ACT_ENVIRONMENT;
});
async function mount(initial: Tab[] = [], route?: string) {
    env.IS_REACT_ACT_ENVIRONMENT = true;
    const root = createRoot(document.createElement('div'));
    mocks.page.mockImplementation((id: string) => {
        if (id === 'missing') throw new Error('404');
        return Promise.resolve({ id, title: 'Fresh', content: 'Saved' });
    });
    await act(async () => { root.render(<StrictMode><Session initial={initial} route={route} /></StrictMode>); await Promise.resolve(); });
    return () => { act(() => { root.unmount(); }); };
}
describe('Knowledge sessions', () => {
    it('restores valid tabs in order with fresh content, splits and no stale citation, then remembers closures', async () => {
        (await mount(original))();
        mocks.vault = 'two';
        const other = await mount();
        expect(current.tabs).toEqual([]);
        other();
        mocks.vault = 'one';
        mocks.loadHome.mockClear();
        const close = await mount();
        expect(mocks.loadHome).not.toHaveBeenCalled();
        expect(current.tabs.map(tab => tab.id)).toEqual(['note', 'pdf']);
        expect(current.tabs[0]?.content).toBe('Saved');
        expect(current.tabs[1]?.location).toBeNull();
        expect(current.activeTabId).toBe('pdf');
        expect(current.splitTabIds).toEqual(['note']);
        expect(current.paneSizes[0]).toBeCloseTo(55);
        expect(current.paneSizes[1]).toBeCloseTo(45);
        act(() => { actions.handleCloseOthers('note'); });
        expect(current.activeTabId).toBe('note');
        expect(current.splitTabIds).toEqual([]);
        expect(current.tabs.map(tab => tab.id)).toEqual(['note']);
        close();
        const last = await mount();
        expect(current.tabs.map(tab => tab.id)).toEqual(['note']);
        act(() => { actions.handleTabClose('note'); });
        last();
        (await mount())();
        expect(current.tabs).toEqual([]);
    });
    it('promotes a direct table into the matching tab and keeps its requested view', async () => {
        (await mount([...original, { id: 'table:books', isTable: true, tableId: 'books', title: 'Books' }]))();
        const close = await mount([], 'table/books/view/by-author');
        expect(current.tabs.map(tab => tab.id)).toEqual(['note', 'pdf', 'table:books']);
        expect(current.activeTabId).toBe('table:books');
        expect(current.activeViewId).toBe('by-author');
        expect(current.viewMode).toBe('editor');
        close();
    });
    it('keeps an explicit route active while restoring siblings', async () => {
        (await mount(original))();
        const close = await mount([{ id: 'linked', title: 'Linked' }], 'page/linked');
        expect(current.activeTabId).toBe('linked');
        expect(current.tabs.map(tab => tab.id)).toEqual(['note', 'pdf', 'linked']);
        close();
    });
});

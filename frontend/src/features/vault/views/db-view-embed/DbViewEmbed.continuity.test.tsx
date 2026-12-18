import { dispatchWindowEvent } from '../../../../shared/platform/browser-events';
import { emitAppEvent as emitContextEvent, subscribeAppEvent } from '../../../../shared/platform/app-events';
import { resetBrowserTestStorage } from '../../../../../tests/browser-storage';
import { GlobalTooltip } from '../../../../shared/ui/tooltip/GlobalTooltip';
import React, { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { DbViewEmbed } from '../DbViewEmbed';
import { VaultGallery } from '../VaultGallery';
import { VaultTimeline } from '../../../../shared/record-views/VaultTimeline';
import { VaultEditorContext, type VaultEditorContextValue } from '../../../../shared/editor/VaultEditorContext';
import { PaneVisibilityContext } from '../../../../shared/ui/PaneVisibility';
import type { VaultViewBodyProps } from '../VaultViewBody';
import { defineStorageKey, readStorage, removeStorage, stringStorageCodec } from '../../../../shared/platform/browser-storage';
import * as api from './api';
import { ACTIVE_VAULT_ID_KEY, storageSet } from '../../../../shared/api/vault-context';
import { pinnedKey, selectedKey } from './preferences';
import type { EmbedBlock, EmbedView, NavApi } from './types';

const fixture = vi.hoisted(() => {
    const state: { body?: VaultViewBodyProps; renderGallery?: boolean; timeline?: boolean; } = {};
    return state;
});
vi.mock('./api', () => ({
    fetchPageViews: vi.fn(), fetchVaultViews: vi.fn(), fetchVaultPagesByTable: vi.fn(), fetchVaultPage: vi.fn(),
    createPageInTable: vi.fn(), updateVaultView: vi.fn(), createVaultView: vi.fn(), fetchVaultViewUsage: vi.fn(), deleteVaultView: vi.fn(),
    deleteVaultPage: vi.fn(), applyVaultTemplate: vi.fn(), patchPageMetadata: vi.fn(), patchSectionConfig: vi.fn(),
    apiErrorDetail: (_error: unknown, fallback: string) => fallback,
    apiErrorStatus: (error: unknown) => typeof error === 'object' && error !== null && 'status' in error ? error.status : undefined,
}));
vi.mock('./diagnostics', () => ({ reportEmbedError: vi.fn() }));
vi.mock('../../../literature/records/ReferenceImportExport', () => ({ ReferenceImportExport: () => <span>Reference IO</span> }));
vi.mock('../../../agent/inbox/BrainTools', () => ({ BrainTools: ({ tableId, onChanged }: { readonly tableId: string; readonly onChanged: () => void }) => <button data-testid="brain-tools" onClick={onChanged}>{tableId}</button> }));
vi.mock('../../../../shared/ui/previews/IconRenderer', () => ({ IconRenderer: () => <span aria-hidden="true">icon</span> }));
vi.mock('../VaultViewBody', () => ({
    VaultViewBody: (props: VaultViewBodyProps) => {
        fixture.body = props;
        if (fixture.timeline) return <VaultTimeline notes={props.notes} allNotes={props.allNotes} schema={props.schema} activeView={props.activeView} onUpdateNote={props.onUpdateNote} />;
        if (fixture.renderGallery) return <VaultGallery
            activeView={props.activeView} notes={props.notes} schema={props.schema}
            viewStateScope={props.viewStateScope} searchTerm="" />;
        return <div data-testid="body" data-type={props.type}>{props.notes?.map(note => <button key={note.id} onClick={() => { props.onNoteSelect?.(note.id); }}>{note.title}</button>)}</div>;
    }
}));
vi.mock('../../../../shared/i18n/useLocaleSettings', () => ({
    useLocaleSettings: () => ({ currencyCode: 'EUR', dateFormat: 'locale', dateLocale: 'en-US', decimalSymbol: '.', numberLocale: 'en-US' }),
}));
vi.mock('../../../../shared/plugins/usePlugins', () => ({
    usePlugins: () => ({ isEnabled: () => false, getPluginSettings: () => ({}) }),
}));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string, fallback?: unknown) => {
    if (key === 'views_header.filtered_records_count' && fallback && typeof fallback === 'object' && 'count' in fallback && 'total' in fallback) {
        return `${String(fallback.count)} of ${String(fallback.total)} records`;
    }
    return typeof fallback === 'string' ? fallback : key;
} }) }));

Object.assign(globalThis, { IS_REACT_ACT_ENVIRONMENT: true });
const anchor: EmbedView = { id: 'anchor', name: 'Main', table_id: 'books', type: 'table', visibleProperties: ['title'], tabs: ['other'] };
const other: EmbedView = { id: 'other', name: 'Other', table_id: 'books', type: 'feed', visibleProperties: ['title'], filters: [{ field: 'title', operator: 'contains', value: 'Beta' }], plugin: { keep: true } };
const section: EmbedView = { view_id: 'anchor', heading: 'Library', heading_level: 2, source_table_id: 'books', view_type: 'table', visible_properties: ['title'], plugin: 'preserved' };
const block: EmbedBlock = { id: 'block', props: { view_id: 'anchor' } };
const openPage = vi.fn<(id: string) => void>();
const openConfig = vi.fn<(...args: unknown[]) => unknown>();
const register = vi.fn<(id: string, nav: NavApi | null) => void>();
const exit = vi.fn<(id: string | undefined, direction: string) => void>();
let container: HTMLDivElement;
let root: Root;
let context: VaultEditorContextValue;

beforeEach(() => {
    vi.resetAllMocks(); fixture.body = undefined; fixture.renderGallery = false; fixture.timeline = false;
    resetBrowserTestStorage('session');
    vi.stubGlobal('requestAnimationFrame', (callback: FrameRequestCallback) => window.setTimeout(() => { callback(0); }, 0));
    vi.stubGlobal('cancelAnimationFrame', (id: number) => { window.clearTimeout(id); });
    vi.mocked(api.fetchPageViews).mockResolvedValue({ page_id: 'page', sections: [section] });
    vi.mocked(api.fetchVaultViews).mockResolvedValue([anchor, other]);
    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValue([
        { id: 'a', title: 'Alpha', metadata: { table_id: 'books' } },
        { id: 'b', title: 'Beta', metadata: { table_id: 'books' } },
        { id: 'template', title: 'Template', metadata: { is_template: true, tags: ['old'] } },
    ]);
    vi.mocked(api.fetchVaultPage).mockResolvedValue({ id: 'template', title: 'Template full', content: '# Template', metadata: { server: true, tags: ['new'] } });
    vi.mocked(api.createPageInTable).mockResolvedValue({ id: 'created', title: 'Created', content: '', metadata: {}, folder: '', status: 'ok', message: '' });
    vi.mocked(api.updateVaultView).mockResolvedValue({ status: 'ok' });
    vi.mocked(api.deleteVaultView).mockResolvedValue({ status: 'ok' });
    vi.mocked(api.patchSectionConfig).mockImplementation((_page, previous, patch) => Promise.resolve({ ...previous, ...patch }));
    vi.mocked(api.fetchVaultViewUsage).mockResolvedValue({ count: 1, pages: [{ id: 'linked', title: 'Linked page', path: 'linked.md' }], view_id: 'other' });
    context = { pageId: 'page', registry: { databases: [], tables: [{ id: 'books', properties: [{ name: 'title', type: 'title' }] }], views: [anchor, other] }, allTables: [], idToTitle: {}, onCreateRecord: null, onDeletePage: null, onEditSchema: null, onOpenParallel: null, onOpenPage: (id: unknown) => { if (typeof id === 'string') openPage(id); }, onOpenPageViewModal: openConfig, registerEmbedNav: register, exitEmbedToEditor: exit, viewSectionNonce: 0 };
    container = document.createElement('div'); document.body.appendChild(container); root = createRoot(container);
});
afterEach(async () => {
    await act(async () => { await Promise.resolve(); root.unmount(); });
    container.remove(); vi.unstubAllGlobals();
    for (const key of [pinnedKey('page', 'anchor'), selectedKey('page', 'anchor'), 'gnosi.view.quickPresets.desktop.page.anchor', 'gnosi.view.lastLoad.page.anchor']) removeStorage(defineStorageKey(key, stringStorageCodec));
});
async function render(value: EmbedBlock = block, tooltip = false): Promise<void> {
    await act(async () => { await Promise.resolve(); root.render(<VaultEditorContext.Provider value={context}><DbViewEmbed block={value} />{tooltip && <GlobalTooltip />}</VaultEditorContext.Provider>); });
    await act(async () => { await Promise.resolve(); await new Promise(resolve => setTimeout(resolve, 5)); });
}
async function click(element: Element | null | undefined): Promise<void> {
    if (!element) throw new Error('Missing clickable element');
    await act(async () => { await Promise.resolve(); element.dispatchEvent(new MouseEvent('click', { bubbles: true })); });
}
it('immediately displays the saved ordering when the same block adopts its customized view', async () => {
    await render();
    const rows = () => [...container.querySelectorAll('[data-testid="body"] button')].map(node => node.textContent);
    expect(rows()).toEqual(['Alpha', 'Beta']);
    const customized = { ...anchor, id: 'custom', sorts: [{ field: 'title', direction: 'desc' }] };
    vi.mocked(api.fetchPageViews).mockResolvedValue({ page_id: 'page', sections: [section, { ...section, view_id: 'custom' }] });
    vi.mocked(api.fetchVaultViews).mockResolvedValue([anchor, other, customized]);
    context = { ...context, viewSectionNonce: 1 };
    await render({ ...block, props: { view_id: 'custom' } });
    expect(rows()).toEqual(['Beta', 'Alpha']);
});
it('keeps view state scoped to the saved anchor across regenerated editor blocks', async () => {
    await render();
    const savedScope = fixture.body?.viewStateScope;
    expect(savedScope).toBe(JSON.stringify(['embed', 'page', 'anchor']));
    await act(async () => { await Promise.resolve(); root.unmount(); });
    root = createRoot(container);
    await render({ ...block, id: 'regenerated-block' });
    expect(fixture.body?.viewStateScope).toBe(savedScope);
    context = { ...context, pageId: 'another-page' };
    await render({ ...block, id: 'another-block' });
    expect(fixture.body?.viewStateScope).toBe(JSON.stringify(['embed', 'another-page', 'anchor']));
});
it('restores the real gallery groups when returning from a PDF rebuilds the resource editor', async () => {
    fixture.renderGallery = true;
    const gallery: EmbedView = { ...anchor, type: 'gallery', groupBy: 'Status', galleryPreview: 'none' };
    vi.mocked(api.fetchVaultViews).mockResolvedValue([gallery]);
    context = { ...context, registry: { ...context.registry, views: [gallery] } };
    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValue([
        { id: 'reading', title: 'Reading note', metadata: { table_id: 'books', Status: 'Reading notes' } },
        { id: 'index', title: 'Index note', metadata: { table_id: 'books', Status: 'Index notes' } },
    ]);
    await render({ ...block, id: 'first-editor-block' });
    const group = () => [...container.querySelectorAll<HTMLButtonElement>('button[aria-expanded]')]
        .find(element => element.textContent.includes('Reading notes'));
    expect(group()?.getAttribute('aria-expanded')).toBe('false');
    await click(group());
    expect(group()?.getAttribute('aria-expanded')).toBe('true');
    await act(async () => { await Promise.resolve(); root.render(<div>PDF tab</div>); });
    await render({ ...block, id: 'second-editor-block' });
    expect(group()?.getAttribute('aria-expanded')).toBe('true');
    expect(container.textContent).toContain('Reading note');
    await click(group());
    await act(async () => { await Promise.resolve(); root.render(<div>PDF tab</div>); });
    await render({ ...block, id: 'third-editor-block' });
    expect(group()?.getAttribute('aria-expanded')).toBe('false');
});

function button(label: string): HTMLButtonElement | undefined {
    return [...document.querySelectorAll<HTMLButtonElement>('button')].find(element => element.textContent.trim() === label || element.getAttribute('aria-label') === label);
}
it('reflects a saved dependency removal and undo while the background reload is pending', async () => {
    fixture.timeline = true;
    context = { ...context, registry: { ...context.registry,
        tables: [{ id: 'books', properties: [{ name: 'Start', type: 'date' }, { name: 'End', type: 'date' }] }],
        views: [{ ...anchor, type: 'timeline', dateField: 'Start', endDateField: 'End' }],
    } };
    const original = { table_id: 'books', Start: '2024-01-02', End: '2024-01-03', predecessor_ids: ['b'] };
    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValue([
        { id: 'a', title: 'Alpha', metadata: original },
        { id: 'b', title: 'Beta', metadata: { table_id: 'books', Start: '2024-01-01', End: '2024-01-02' } },
    ]);
    await render();
    const untouched = fixture.body?.notes?.find(note => note.id === 'b');
    let finishSave: () => void = () => { throw new Error('Save not started'); };
    vi.mocked(api.patchPageMetadata).mockImplementationOnce(() => new Promise(resolve => {
        finishSave = () => { resolve({ predecessor_ids: [] }); };
    }));
    vi.mocked(api.fetchVaultPagesByTable).mockReturnValue(new Promise(() => {}));
    const edge = container.querySelector('[data-timeline-dependency="b->a"]');
    expect(edge).not.toBeNull();
    await click(edge);
    await click(button('Remove dependency'));
    expect(fixture.body?.notes?.find(note => note.id === 'a')?.metadata).toEqual(original);
    await act(async () => { finishSave(); await Promise.resolve(); });
    expect(fixture.body?.notes?.find(note => note.id === 'a')?.metadata).toEqual({ ...original, predecessor_ids: [] });
    expect(container.querySelector('[data-timeline-dependency="b->a"]')).toBeNull();
    expect(fixture.body?.notes?.find(note => note.id === 'b')).toBe(untouched);
    expect(original.predecessor_ids).toEqual(['b']);
    await click(button('Undo timeline change'));
    expect(fixture.body?.notes?.find(note => note.id === 'a')?.metadata).toEqual(original);
    expect(container.querySelector('[data-timeline-dependency="b->a"]')).not.toBeNull();
});
it('retains the displayed dependency when its save fails', async () => {
    const original = { table_id: 'books', predecessor_ids: ['b'] };
    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValue([{ id: 'a', title: 'Alpha', metadata: original }]);
    await render();
    const failure = new Error('Save failed');
    vi.mocked(api.patchPageMetadata).mockRejectedValue(failure);
    await act(async () => {
        await expect(fixture.body?.onUpdateNote?.('a', { metadata: { predecessor_ids: [] } })).rejects.toBe(failure);
    });
    expect(fixture.body?.notes?.find(note => note.id === 'a')?.metadata).toEqual(original);
    expect(api.fetchVaultPagesByTable).toHaveBeenCalledTimes(1);
});

it('publishes only the interacted embedded view with its host page for chat', async () => {
    const contexts: unknown[] = [];
    const unsubscribe = subscribeAppEvent('gnosi:module-context', refs => { contexts.push(refs); });
    try {
        context = { ...context, idToTitle: { page: 'Project dashboard' } };
        await render();
        expect(contexts).toEqual([]);
        const shell = container.querySelector('.gnosi-view-embed-container');
        await act(async () => { await Promise.resolve(); shell?.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })); });
        expect(contexts.at(-1)).toEqual([
            { id: 'vault-page:page', type: 'page', ref: 'page', label: 'Project dashboard' },
            expect.objectContaining({ type: 'table', ref: 'books', scope: { view_id: 'anchor', view_name: 'Main', page_id: 'page' } }),
        ]);
        const tab = container.querySelectorAll('button[aria-label="View options"]')[1]?.parentElement;
        await click(tab);
        expect(contexts.at(-1)).toEqual([
            expect.objectContaining({ ref: 'page' }),
            expect.objectContaining({ scope: { view_id: 'other', view_name: 'Other', page_id: 'page' } }),
        ]);
    } finally {
        unsubscribe();
    }
});
it('settles context publication when the app rerenders its editor after receiving it', async () => {
    const contexts: unknown[] = [];
    function AppContextHost() {
        const [, renderApp] = React.useState(0);
        React.useLayoutEffect(() => subscribeAppEvent('gnosi:module-context', refs => {
            contexts.push(refs);
            // Bound a broken feedback loop so this regression fails without hanging the runner.
            if (contexts.length < 20) renderApp(value => value + 1);
        }), []);
        return <VaultEditorContext.Provider value={{
            ...context, idToTitle: { page: 'Project dashboard' },
            registry: { ...context.registry, tables: structuredClone(context.registry.tables) },
        }}><DbViewEmbed block={block} /></VaultEditorContext.Provider>;
    }
    await act(async () => { await Promise.resolve(); root.render(<AppContextHost />); });
    const shell = container.querySelector('.gnosi-view-embed-container');
    await act(async () => { await Promise.resolve(); shell?.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true })); });
    expect(contexts).toHaveLength(1);
    expect(contexts[0]).toEqual([
        expect.objectContaining({ type: 'page', ref: 'page', label: 'Project dashboard' }),
        expect.objectContaining({ scope: { view_id: 'anchor', view_name: 'Main', page_id: 'page' } }),
    ]);
    await act(async () => {
        await Promise.resolve();
        shell?.dispatchEvent(new FocusEvent('focusin', { bubbles: true }));
        shell?.dispatchEvent(new MouseEvent('pointerdown', { bubbles: true }));
    });
    expect(contexts).toHaveLength(1);
    await click(container.querySelectorAll('button[aria-label="View options"]')[1]?.parentElement);
    expect(contexts).toHaveLength(2);
    expect(contexts[1]).toEqual([
        expect.objectContaining({ ref: 'page' }),
        expect.objectContaining({ scope: { view_id: 'other', view_name: 'Other', page_id: 'page' } }),
    ]);
    await act(async () => {
        await Promise.resolve();
        emitContextEvent('gnosi:module-context', [{ id: 'another-page', type: 'page', ref: 'another', label: 'Another page' }]);
    });
    expect(contexts).toHaveLength(3);
    await act(async () => { await Promise.resolve(); shell?.dispatchEvent(new FocusEvent('focusin', { bubbles: true })); });
    expect(contexts).toHaveLength(4);
    expect(contexts[3]).toEqual(contexts[1]);
});
it('forwards parallel opening from an embedded view to its editor', async () => {
    const parallel = vi.fn();
    context = { ...context, onOpenParallel: parallel };
    await render();
    expect(fixture.body?.onOpenParallel).toBeDefined();
    fixture.body?.onOpenParallel?.('b');
    expect(parallel).toHaveBeenCalledExactlyOnceWith('b');
    expect(openPage).not.toHaveBeenCalled();
});

it('retains saved timeline settings across two record saves and unrelated editor rerenders', async () => {
    const sorted = { ...anchor, type: 'timeline', sorts: [{ field: 'title', direction: 'desc' }] };
    context = { ...context, registry: { ...context.registry, views: [sorted, other] } };
    await render();
    expect(fixture.body?.activeView?.sort).toEqual(sorted.sorts);
    const saved = { ...sorted, sorts: [], sort: null, visibleProperties: ['title', 'Status'] };
    vi.mocked(api.fetchVaultViews).mockResolvedValue([saved, other]);
    context = { ...context, viewSectionNonce: 1 };
    await render();
    expect(fixture.body?.activeView?.sort).toEqual([]);
    expect(fixture.body?.activeView?.visibleProperties).toEqual(saved.visibleProperties);
    // A redundant registry read must not undo the settings just saved.
    vi.mocked(api.fetchVaultViews).mockResolvedValue([sorted, other]);
    for (const id of ['a', 'b']) {
        context = { ...context, idToTitle: { page: `Editor rerender ${id}` } };
        await render();
        await act(async () => { await fixture.body?.onUpdateNote?.(id, { metadata: { timeline_order: 1 } }); });
        expect(fixture.body?.activeView?.sort).toEqual([]);
        expect(fixture.body?.activeView?.visibleProperties).toEqual(saved.visibleProperties);
    }
    expect(api.fetchVaultViews).toHaveBeenCalledTimes(1);
    const next = { ...saved, visibleProperties: ['title', 'Date'] };
    vi.mocked(api.fetchVaultViews).mockResolvedValue([next, other]);
    context = { ...context, viewSectionNonce: 2 };
    await render();
    expect(fixture.body?.activeView?.visibleProperties).toEqual(next.visibleProperties);
    expect(api.fetchVaultViews).toHaveBeenCalledTimes(2);
});

it('retries a failed configuration refresh on a later record reload', async () => {
    await render();
    vi.mocked(api.fetchVaultViews).mockRejectedValueOnce(new Error('temporary registry failure'));
    context = { ...context, viewSectionNonce: 1 };
    await render();
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title']);
    vi.mocked(api.fetchVaultViews).mockResolvedValue([{ ...anchor, visibleProperties: ['title', 'Date'] }, other]);
    await act(async () => { await fixture.body?.onUpdateNote?.('a', { metadata: { timeline_order: 1 } }); });
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Date']);
    await act(async () => { await fixture.body?.onUpdateNote?.('b', { metadata: { timeline_order: 2 } }); });
    expect(api.fetchVaultViews).toHaveBeenCalledTimes(2);
});

it('ignores a cancelled registry response and keeps the newer configuration cached', async () => {
    await render();
    let finish: ((views: EmbedView[]) => void) | undefined;
    vi.mocked(api.fetchVaultViews).mockReturnValueOnce(new Promise(resolve => { finish = resolve; }));
    context = { ...context, viewSectionNonce: 1 };
    await render();
    expect(api.fetchVaultViews).toHaveBeenCalledTimes(1);
    vi.mocked(api.fetchVaultViews).mockResolvedValue([{ ...anchor, visibleProperties: ['title', 'Date'] }, other]);
    context = { ...context, viewSectionNonce: 2 };
    await render();
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Date']);
    await act(async () => { finish?.([{ ...anchor, visibleProperties: ['title', 'Stale'] }, other]); await Promise.resolve(); });
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Date']);
    await act(async () => { await fixture.body?.onUpdateNote?.('a', { metadata: { timeline_order: 1 } }); });
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Date']);
    expect(api.fetchVaultViews).toHaveBeenCalledTimes(2);
});

it('uses a replacement source registry even when the view and nonce are unchanged', async () => {
    await render();
    vi.mocked(api.fetchVaultViews).mockResolvedValue([{ ...anchor, visibleProperties: ['title', 'Saved'] }, other]);
    context = { ...context, viewSectionNonce: 1 };
    await render();
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Saved']);
    context = { ...context,
        registry: { ...context.registry, views: [{ ...anchor, visibleProperties: ['title', 'Replacement'] }, other] } };
    await render();
    expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Replacement']);
    expect(api.fetchVaultViews).toHaveBeenCalledTimes(1);
});

it.each(['page', 'vault'])('scopes saved settings to the %s even when the source registry has identical view ids', async scope => {
    // Restore the browser's active vault even if an assertion fails.
    const vaultKey = defineStorageKey(ACTIVE_VAULT_ID_KEY, stringStorageCodec);
    const originalVaultId = readStorage(vaultKey);
    try {
        await render();
        vi.mocked(api.fetchVaultViews).mockResolvedValue([{ ...anchor, visibleProperties: ['title', 'Old scope'] }, other]);
        context = { ...context, viewSectionNonce: 1 };
        await render();
        expect(fixture.body?.activeView?.visibleProperties).toEqual(['title', 'Old scope']);
        if (scope === 'page') context = { ...context, pageId: 'another-page', viewSectionNonce: 0 };
        else {
            storageSet(ACTIVE_VAULT_ID_KEY, 'another-vault');
            context = { ...context, viewSectionNonce: 0 };
        }
        await render();
        expect(fixture.body?.activeView?.visibleProperties).toEqual(['title']);
        await act(async () => { await fixture.body?.onUpdateNote?.('a', { metadata: { timeline_order: 1 } }); });
        expect(fixture.body?.activeView?.visibleProperties).toEqual(['title']);
        expect(api.fetchVaultViews).toHaveBeenCalledTimes(1);
    } finally {
        if (originalVaultId === undefined) removeStorage(vaultKey);
        else storageSet(ACTIVE_VAULT_ID_KEY, originalVaultId);
    }
});

it('refreshes an open embedded reading-note count after publication', async () => {
    await render();
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['a', 'b']);
    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValueOnce([
        { id: 'published', title: 'Published note', metadata: { table_id: 'table-1' } },
    ]);
    await act(async () => {
        emitContextEvent('resource-annotations-updated');
        await Promise.resolve();
    });
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['published']);
});

it('removes deleted rows immediately and reloads when gnosi:page-deleted or gnosi:records-deleted fires', async () => {
    await render();
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['a', 'b']);

    let resolveReload: ((rows: Awaited<ReturnType<typeof api.fetchVaultPagesByTable>>) => void) | undefined;
    vi.mocked(api.fetchVaultPagesByTable).mockImplementationOnce(
        () => new Promise(resolve => { resolveReload = resolve; }),
    );
    await act(async () => {
        emitContextEvent('gnosi:page-deleted', { pageId: 'a' });
        await Promise.resolve();
    });
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['b']);
    await act(async () => {
        resolveReload?.([{ id: 'b', title: 'B', metadata: { table_id: 'table-1' } }]);
        await Promise.resolve();
    });
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['b']);

    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValueOnce([]);
    await act(async () => {
        emitContextEvent('gnosi:records-deleted', { ids: ['b'] });
        await Promise.resolve();
    });
    expect(fixture.body?.notes?.map(n => n.id)).toEqual([]);
});

it('reloads embedded records when a kept-alive tab becomes visible again', async () => {
    const renderWithVisibility = async (visible: boolean) => {
        await act(async () => {
            root.render(
                <PaneVisibilityContext.Provider value={visible}>
                    <VaultEditorContext.Provider value={context}>
                        <DbViewEmbed block={block} />
                    </VaultEditorContext.Provider>
                </PaneVisibilityContext.Provider>,
            );
            await Promise.resolve();
        });
    };

    await renderWithVisibility(true);
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['a', 'b']);
    const initialCalls = vi.mocked(api.fetchVaultPagesByTable).mock.calls.length;

    await renderWithVisibility(false);
    expect(vi.mocked(api.fetchVaultPagesByTable).mock.calls.length).toBe(initialCalls);

    vi.mocked(api.fetchVaultPagesByTable).mockResolvedValueOnce([
        { id: 'b', title: 'B', metadata: { table_id: 'table-1' } },
    ]);
    await renderWithVisibility(true);
    expect(vi.mocked(api.fetchVaultPagesByTable).mock.calls.length).toBe(initialCalls + 1);
    expect(fixture.body?.notes?.map(n => n.id)).toEqual(['b']);
});

it('keeps the mounted rows through a failed refresh and recovers automatically', async () => {
    await render();
    const body = container.querySelector('[data-testid="body"]');
    expect(body?.textContent).toContain('Alpha');
    vi.useFakeTimers();
    try {
        vi.mocked(api.fetchVaultPagesByTable).mockRejectedValueOnce(new TypeError('Failed to fetch'))
            .mockResolvedValueOnce([{ id: 'b', title: 'Updated', metadata: {} }]);
        await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
        expect(container.querySelector('[data-testid="body"]')).toBe(body);
        await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
        expect(body?.textContent).toBe('Updated');
    } finally { vi.useRealTimers(); }
});

it('bounds connection retries after reopening and lets the user retry in place', async () => {
    const read = vi.mocked(api.fetchPageViews);
    read.mockRejectedValue(new TypeError('Failed to fetch'));
    await render();
    vi.useFakeTimers();
    try {
        await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
        const before = read.mock.calls.length;
        await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
        expect(read).toHaveBeenCalledTimes(before + 2);
        read.mockResolvedValue({ page_id: 'page', sections: [section] });
        await click(container.querySelector('button[aria-label="Retry"]'));
        expect(container.textContent).toContain('Alpha');
    } finally { vi.useRealTimers(); }
});

it('cancels the scheduled read when the editor closes', async () => {
    await render();
    vi.useFakeTimers();
    try {
        const read = vi.mocked(api.fetchPageViews).mockRejectedValueOnce(new TypeError('Failed to fetch'));
        await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
        expect(read).toHaveBeenCalledTimes(2);
        await act(async () => { root.render(null); await Promise.resolve(); });
        await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
        expect(read).toHaveBeenCalledTimes(2);
    } finally { vi.useRealTimers(); }
});

it('does not automatically repeat an HTTP error', async () => {
    await render();
    vi.useFakeTimers();
    try {
        const read = vi.mocked(api.fetchPageViews).mockRejectedValueOnce(Object.assign(new Error('Failed to fetch'), { status: 403 }));
        await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
        await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
        expect(read).toHaveBeenCalledTimes(2);
        expect(container.textContent).toContain('Error loading the view');
    } finally { vi.useRealTimers(); }
});

it('keeps moved records out of an open embed when a stale table refresh arrives, and accepts an explicit restore', async () => {
    await render();
    expect(fixture.body?.notes?.map(row => row.id)).toEqual(['a', 'b']);
    // The test transport deliberately continues returning its pre-delete rows.
    vi.mocked(api.deleteVaultPage).mockImplementation(async id => ({ id, status: 'soft_deleted', retention_days: 90 }));
    await act(async () => { fixture.body?.onDeleteSelected?.(new Set(['a', 'b'])); });
    expect(fixture.body?.notes).toEqual([]);

    await act(async () => { emitContextEvent('gnosi:page-membership', { action: 'restored', pageId: 'b' }); });
    expect(fixture.body?.notes?.map(row => row.id)).toEqual(['b']);

    // The same server push is sent for a deletion made outside the app.
    await act(async () => { emitContextEvent('gnosi:page-membership', { action: 'deleted', pageId: 'b' }); });
    expect(fixture.body?.notes).toEqual([]);
});

it('does not hide a single row or create undo history if the delete failed', async () => {
    const deletePage = vi.fn(async () => false);
    context = { ...context, onDeletePage: deletePage };
    await render();
    const recorded = vi.fn();
    const stop = subscribeAppEvent('gnosi:records-deleted', recorded);
    try {
        await act(async () => { fixture.body?.onDeletePage?.('a', 'Alpha'); });
        expect(deletePage).toHaveBeenCalledWith('a', 'Alpha');
        expect(recorded).not.toHaveBeenCalled();
        expect(fixture.body?.notes?.map(row => row.id)).toEqual(['a', 'b']);
    } finally { stop(); }
});

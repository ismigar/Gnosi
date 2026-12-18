import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { HeaderTitle } from './HeaderTitle';
import { dispatchWindowEvent } from '../../../../shared/platform/browser-events';

const api = vi.hoisted(() => ({ config: vi.fn(), maintenance: vi.fn(), suggestions: vi.fn(), dismiss: vi.fn() }));
vi.mock('../../../../shared/api/plugins', () => ({ fetchPluginLlmWikiConfig: api.config, runPluginLlmWikiMaintenance: api.maintenance }));
vi.mock('../../../../shared/api/brain', () => ({ fetchBrainSuggestions: api.suggestions, dismissBrainSuggestion: api.dismiss }));
vi.mock('../../../../shared/editor/WikilinkInline', () => ({ WikilinkInline: ({ title }: { readonly title: string }) => <span>{title}</span> }));
vi.mock('../../../literature/records/ReferenceImportExport', () => ({ ReferenceImportExport: () => null }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ i18n: { resolvedLanguage: 'ca', language: 'ca' }, t: (key: string, options?: { readonly defaultValue?: string; readonly count?: number }) =>
    options?.defaultValue ?? `${key}${options?.count === undefined ? '' : `:${String(options.count)}`}` }) }));

let root: Root;
let host: HTMLDivElement;
const changed = vi.fn();
const report = { lint: { note_count: 12, counts: { orphans: 3, broken_cites: 2, index_drift: 1, reprocess: 4 } }, suggestions_pending: 1, suggestions_queued: 1 };
const render = async (brainTableId: string | undefined = 'brain'): Promise<void> => {
    await act(async () => { await Promise.resolve();
        root.render(<HeaderTitle brainTableId={brainTableId} noteIds={['visible']} tableName="Notes" recordCount={12} viewRecordCount={12} isFilteredView={false} onReferencesImported={changed} />);
    });
};
const click = async (text: string): Promise<void> => {
    const button = Array.from(document.querySelectorAll('button')).find(item => item.textContent === text);
    if (!button) throw new Error(`Missing button: ${text}`);
    await act(async () => { await Promise.resolve(); button.click(); });
};
const startReview = async (): Promise<void> => {
    await click('llm_wiki.tools.review');
};
const startConnections = async (): Promise<void> => {
    await click('Connections');
    await click('settings.plugins.llm_wiki_semantic_run');
};

beforeEach(() => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
    api.config.mockResolvedValue({ brain: { table_id: 'brain' }, validation: { valid: true } });
    api.maintenance.mockResolvedValue(report);
    api.suggestions.mockResolvedValue({ suggestions: [] });
    host = document.createElement('div');
    document.body.append(host);
    root = createRoot(host);
});
afterEach(() => {
    act(() => { root.unmount(); });
    host.remove();
    vi.resetAllMocks();
    vi.unstubAllGlobals();
});

it('only exposes maintenance in the Brain table header', async () => {
    await render('');
    expect(host.textContent).not.toContain('llm_wiki.tools.review');
    expect(api.config).not.toHaveBeenCalled();
    expect(api.maintenance).not.toHaveBeenCalled();
});

it('runs the deterministic review directly from the header', async () => {
    await render();
    await startReview();
    expect(api.maintenance).toHaveBeenCalledWith(false, expect.any(AbortSignal));
    expect(document.querySelector('[role="dialog"]')?.textContent).toContain('settings.plugins.llm_wiki_lint_summary:12');
    expect(document.body.textContent).toContain('settings.plugins.llm_wiki_lint_cites:2');
    expect(changed).toHaveBeenCalledOnce();
    await act(async () => { await Promise.resolve(); dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    expect(api.maintenance).toHaveBeenCalledOnce();
});

it('runs AI connections from inside the Connections panel and refreshes the list', async () => {
    await render();
    api.suggestions.mockResolvedValue({ suggestions: [{ id: 'new', title: 'New connection', member_ids: ['visible', 'outside'], kind: 'connection' }] });
    await startConnections();
    expect(api.maintenance).toHaveBeenCalledWith(true, expect.any(AbortSignal), ['visible']);
    expect(api.suggestions.mock.calls.length).toBeGreaterThan(1);
    expect(document.querySelector('[role="dialog"]')?.textContent).toContain('New connection');
    expect(changed).toHaveBeenCalledOnce();
});

it.each([
    { brain: { table_id: 'brain' }, validation: { valid: false } },
    { brain: { table_id: 'another-table' }, validation: { valid: true } },
])('prevents maintenance with incomplete or changed Brain configuration', async config => {
    api.config.mockResolvedValue(config);
    await render();
    await startReview();
    expect(api.maintenance).not.toHaveBeenCalled();
    expect(document.querySelector('[role="alert"]')?.textContent).toContain('llm_wiki.tools.unavailable');
});

it('shows an action failure and retries the review operation', async () => {
    api.maintenance.mockRejectedValueOnce(new Error('Offline'));
    await render();
    await startReview();
    expect(document.querySelector('[role="alert"]')).not.toBeNull();
    await click('common.retry');
    expect(api.maintenance).toHaveBeenCalledTimes(2);
    expect(api.maintenance).toHaveBeenLastCalledWith(false, expect.any(AbortSignal));
});

it('blocks duplicate review actions while running', async () => {
    api.maintenance.mockImplementation(() => new Promise<never>(() => {}));
    await render();
    await startReview();
    await act(async () => { await Promise.resolve(); dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'Escape' })); });
    const reviewButton = Array.from(document.querySelectorAll<HTMLButtonElement>('button')).find(item => item.textContent === 'llm_wiki.tools.review');
    expect(reviewButton?.disabled).toBe(true);
    await click('llm_wiki.tools.review');
    expect(api.maintenance).toHaveBeenCalledOnce();
});

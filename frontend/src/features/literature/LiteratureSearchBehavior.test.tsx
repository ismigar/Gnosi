import { MemoryRouter } from 'react-router-dom';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import {
    createLiteratureSearch,
    fetchLiteratureReviews,
    fetchLiteratureSearch,
    fetchLiteratureSearches,
} from '../../shared/api/literature';
import { downloadLiteratureResultPdf } from '../../shared/api/literature-specialized';
import { attachLiteraturePdf } from './workspace/literaturePdf';
import { fetchLiteratureConfiguration } from '../../shared/api/literature-resources';
import { TestApiProvider } from '../../../tests/TestApiProvider';

import LiteraturePage from './LiteraturePage';
import { subscribeAppEvent } from '../../shared/platform/app-events';
import { getActiveVaultId } from '../../shared/api/vault-context';
import { removeStorage } from '../../shared/platform/browser-storage';
import { searchHistoryStorageKey } from './workspace/searchHistoryArchive';
import {
    buttonContaining,
    configurationFixture,
    FakeEventStream,
    requiredForm,
    requiredInput,
    requiredItem,
    search,
    typeInto,
    work,
} from './LiteraturePage.test-helpers';

type OpenEventStream = typeof import('../../shared/api/specialized-transports').openEventStream;
type SupportsEventStreams = typeof import('../../shared/api/specialized-transports').supportsEventStreams;

const streamMocks = vi.hoisted(() => ({
    openEventStream: vi.fn<OpenEventStream>(),
    supportsEventStreams: vi.fn<SupportsEventStreams>(),
}));

vi.mock('../../shared/api/literature', () => ({
    addLiteratureCandidates: vi.fn(),
    cancelLiteratureSearch: vi.fn(),
    captureLiteratureWork: vi.fn(),
    createLiteratureActivity: vi.fn(),
    createLiteratureReview: vi.fn(),
    createLiteratureSearch: vi.fn(),
    discoverLiteratureCitations: vi.fn(),
    fetchLiteratureReview: vi.fn(),
    fetchLiteratureReviews: vi.fn(),
    fetchLiteratureSearch: vi.fn(),
    fetchLiteratureSearches: vi.fn(),
    importLiteratureWorks: vi.fn(),
    resolveLiteratureConflict: vi.fn(),
    runLiteratureAi: vi.fn(),
    submitLiteratureDecision: vi.fn(),
    updateLiteratureFullText: vi.fn(),
    updateLiteratureReviewSchedule: vi.fn(),
}));
vi.mock('../../shared/api/literature-resources', () => ({
    fetchLiteratureConfiguration: vi.fn(),
    updateLiteratureConfiguration: vi.fn(),
}));
vi.mock('../../shared/api/configuration', () => ({
    fetchConfiguration: vi.fn(() => Promise.resolve({ ai: {
        agents: [{ id: 'default-resources', name: 'Bibliographic research', managed_by: 'builtin:resources' }],
        operation_bindings: {},
    } })),
}));
vi.mock('../../shared/api/literature-specialized', () => ({
    downloadLiteratureReview: vi.fn(),
    downloadLiteratureResultPdf: vi.fn(),
}));
vi.mock('./workspace/literaturePdf', async (importOriginal) => ({
    ...await importOriginal<typeof import('./workspace/literaturePdf')>(),
    attachLiteraturePdf: vi.fn(),
}));
vi.mock('../../shared/api/specialized-transports', () => streamMocks);
vi.mock('../../shared/plugins/usePlugins', () => ({
    usePlugins: vi.fn(() => ({ isEnabled: () => true })),
}));
vi.mock('../../shared/notifications/toast', () => ({
    toast: { error: vi.fn(), success: vi.fn() },
}));
const translate = vi.hoisted(() => (key: string) => key);
vi.mock('react-i18next', () => ({
    useTranslation: () => ({ i18n: { language: 'en' }, t: translate }),
}));

const mockedCreateLiteratureSearch = vi.mocked(createLiteratureSearch);
const mockedFetchLiteratureConfiguration = vi.mocked(fetchLiteratureConfiguration);
const mockedFetchLiteratureReviews = vi.mocked(fetchLiteratureReviews);
const mockedFetchLiteratureSearch = vi.mocked(fetchLiteratureSearch);
const mockedFetchLiteratureSearches = vi.mocked(fetchLiteratureSearches);

let container: HTMLDivElement | null = null;
let root: Root | null = null;

beforeAll(() => {
    (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

afterEach(async () => {
    if (root) {
        await act(async () => {
            root?.unmount();
            await Promise.resolve();
        });
    }
    container?.remove();
    root = null;
    container = null;
    vi.clearAllMocks();
});

function requiredContainer(): HTMLDivElement {
    if (!container) throw new Error('Literature page container is missing.');
    return container;
}

async function click(element: HTMLElement): Promise<void> {
    await act(async () => {
        element.click();
        await Promise.resolve();
    });
}

async function submit(form: HTMLFormElement): Promise<void> {
    await act(async () => {
        form.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
        await Promise.resolve();
    });
}

async function renderPage(): Promise<void> {
    streamMocks.supportsEventStreams.mockReturnValue(true);
    mockedFetchLiteratureConfiguration.mockResolvedValue(configurationFixture());
    mockedFetchLiteratureSearches.mockResolvedValue([]);
    mockedFetchLiteratureReviews.mockResolvedValue([]);
    mockedFetchLiteratureSearch.mockResolvedValue(search);
    mockedCreateLiteratureSearch.mockResolvedValue(search);

    const mountedContainer = document.createElement('div');
    document.body.appendChild(mountedContainer);
    const mountedRoot = createRoot(mountedContainer);
    container = mountedContainer;
    root = mountedRoot;
    await act(async () => {
        mountedRoot.render(
            <TestApiProvider>
                <MemoryRouter><LiteraturePage /></MemoryRouter>
            </TestApiProvider>,
        );
        await Promise.resolve();
    });
    await act(async () => {
        await Promise.resolve();
    });
}

describe('LiteraturePage search results, refresh and history behavior', () => {
    it('downloads and attaches the reported PDF when adding a result to Resources', async () => {
        await renderPage();
        const page = requiredContainer();
        await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'evidence');
        await submit(requiredForm(page));
        const pdf = new Blob(['%PDF-1.7'], { type: 'application/pdf' });
        vi.mocked(downloadLiteratureResultPdf).mockResolvedValueOnce(pdf);
        vi.mocked(attachLiteraturePdf).mockImplementationOnce(async (_work, loadFile) => {
            const downloaded = await loadFile();
            expect(downloaded.name).toBe('Federated evidence synthesis.pdf');
            expect(downloaded.type).toBe('application/pdf');
            return { id: 'resource-1', alreadyAttached: false };
        });
        await click(buttonContaining(page, 'literature.result.add'));
        expect(downloadLiteratureResultPdf).toHaveBeenCalledWith(search.id, work.id);
        expect(attachLiteraturePdf).toHaveBeenCalledWith(work, expect.any(Function));
    });

    it('attaches the existing saved-work PDF before opening a notebook', async () => {
        await renderPage();
        const linkedWork = { ...work, in_resources: true, resource_id: 'resource-1' };
        const response = { ...search, results: [linkedWork] };
        mockedCreateLiteratureSearch.mockResolvedValue(response);
        mockedFetchLiteratureSearch.mockResolvedValue(response);
        const page = requiredContainer();
        const listener = vi.fn();
        const stop = subscribeAppEvent('gnosi:create-notebook', listener);
        try {
            await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'notebook evidence');
            await submit(requiredForm(page));
            const pdf = new Blob(['%PDF-1.7'], { type: 'application/pdf' });
            vi.mocked(downloadLiteratureResultPdf).mockResolvedValueOnce(pdf);
            vi.mocked(attachLiteraturePdf).mockImplementationOnce(async (_source, loadFile) => {
                expect(listener).not.toHaveBeenCalled();
                expect((await loadFile()).name).toBe('Federated evidence synthesis.pdf');
                return { id: 'resource-1', alreadyAttached: false };
            });
            await click(requiredInput(page, '.literature-result input[type="checkbox"]'));
            await click(buttonContaining(page, 'literature.bulk.send_notebook'));
            expect(attachLiteraturePdf).toHaveBeenCalledWith(
                expect.objectContaining({ id: work.id, resource_id: 'resource-1' }), expect.any(Function),
            );
            expect(downloadLiteratureResultPdf).toHaveBeenCalledWith(search.id, work.id);
            expect(listener.mock.calls[0]?.[0]).toEqual({ resourceIds: ['resource-1'] });
        } finally {
            stop();
        }
    });

    it('uses the bottom selection actions and clears the result checkbox', async () => {
        await renderPage();
        const page = requiredContainer();
        await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'selected evidence');
        await submit(requiredForm(page));
        const checkbox = requiredInput(page, '.literature-result input[type="checkbox"]');
        expect(page.querySelector('[data-selection-actions]')).toBeNull();

        await click(checkbox);
        const bar = page.querySelector<HTMLElement>('[data-selection-actions]');
        if (!bar) throw new Error('Selection toolbar is missing.');
        expect(bar.textContent).toContain('literature.bulk.add_resources');
        expect(bar.textContent).toContain('literature.bulk.send_notebook');
        expect(bar.textContent).toContain('literature.bulk.add_review');
        expect(checkbox.compareDocumentPosition(bar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();

        const clear = bar.querySelector<HTMLButtonElement>('button[aria-label="bulk_actions.deselect_title"]');
        if (!clear) throw new Error('Clear selection action is missing.');
        await click(clear);
        expect(checkbox.checked).toBe(false);
        expect(page.querySelector('[data-selection-actions]')).toBeNull();
    });

    it('surfaces search refresh errors and stops streaming after repeated failures', async () => {
        const streams: FakeEventStream[] = [];
        streamMocks.openEventStream.mockImplementation((url) => {
            const stream = new FakeEventStream(url);
            streams.push(stream);
            return stream as unknown as EventSource;
        });
        await renderPage();
        mockedCreateLiteratureSearch.mockResolvedValue({
            counts: { unique_works: 0 },
            id: 'search-broken',
            query: 'historia',
            result_count: 0,
            results: [],
            source_ids: ['crossref'],
            source_status: { crossref: { count: 0, state: 'queued' } },
            state: 'queued',
        });
        mockedFetchLiteratureSearch
            .mockResolvedValueOnce({
                counts: { unique_works: 0 },
                id: 'search-broken',
                query: 'historia',
                result_count: 0,
                results: [],
                source_ids: ['crossref'],
                source_status: { crossref: { count: 0, state: 'running' } },
                state: 'running',
            })
            .mockRejectedValue(new Error('Validation error'));

        const page = requiredContainer();
        await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'historia');
        await submit(requiredForm(page));
        const stream = requiredItem(streams, 0, 'Event stream');

        for (const seq of ['1', '2', '3']) {
            await act(async () => {
                stream.emit('source.completed', new MessageEvent('source.completed', { lastEventId: seq }));
                await Promise.resolve();
            });
        }

        expect(page.textContent).toContain('literature.search.refresh_error');
        expect(stream.closed).toBe(true);
    });

    it('renders the result view action with inline btn-gnosi secondary button classes', async () => {
        await renderPage();
        const page = requiredContainer();
        await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'open science');
        await submit(requiredForm(page));
        const viewButton = buttonContaining(page, 'literature.result.view');
        expect(viewButton.classList.contains('btn-gnosi')).toBe(true);
        expect(viewButton.classList.contains('btn-gnosi-secondary')).toBe(true);
    });

    it('coalesces overlapping SSE refreshes and isolates them across search switches', async () => {
        const streams: FakeEventStream[] = [];
        streamMocks.openEventStream.mockImplementation((url) => {
            const stream = new FakeEventStream(url);
            streams.push(stream);
            return stream as unknown as EventSource;
        });
        await renderPage();

        type SearchPayload = Awaited<ReturnType<typeof fetchLiteratureSearch>>;
        let resolveLiveA: ((value: SearchPayload) => void) | null = null;
        let resolveLiveB: ((value: SearchPayload) => void) | null = null;
        mockedCreateLiteratureSearch
            .mockResolvedValueOnce({
                counts: { unique_works: 0 },
                id: 'search-a',
                query: 'query a',
                result_count: 0,
                results: [],
                source_ids: ['crossref'],
                source_status: { crossref: { count: 0, state: 'queued' } },
                state: 'queued',
            })
            .mockResolvedValueOnce({
                counts: { unique_works: 0 },
                id: 'search-b',
                query: 'query b',
                result_count: 0,
                results: [],
                source_ids: ['crossref'],
                source_status: { crossref: { count: 0, state: 'queued' } },
                state: 'queued',
            });

        mockedFetchLiteratureSearch.mockImplementation((searchId) => {
            const callsForId = mockedFetchLiteratureSearch.mock.calls.filter(
                ([id]) => id === searchId,
            ).length;
            if (searchId === 'search-a' && callsForId === 2) {
                return new Promise((resolve) => { resolveLiveA = resolve; });
            }
            if (searchId === 'search-b' && callsForId === 2) {
                return new Promise((resolve) => { resolveLiveB = resolve; });
            }
            return Promise.resolve({
                counts: { unique_works: 0 },
                id: searchId,
                query: searchId,
                result_count: 0,
                results: [],
                source_ids: ['crossref'],
                source_status: { crossref: { count: 0, state: 'running' } },
                state: 'running',
            });
        });

        const page = requiredContainer();
        await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'query a');
        await submit(requiredForm(page));
        const streamA = requiredItem(streams, 0, 'Stream A');

        await act(async () => {
            streamA.emit('source.completed', new MessageEvent('source.completed', { lastEventId: '1' }));
            streamA.emit('source.completed', new MessageEvent('source.completed', { lastEventId: '2' }));
            await Promise.resolve();
        });
        expect(mockedFetchLiteratureSearch.mock.calls.filter(([id]) => id === 'search-a')).toHaveLength(2);

        await typeInto(requiredInput(page, 'input[aria-label="literature.search.query"]'), 'query b');
        await submit(requiredForm(page));
        const streamB = requiredItem(streams, 1, 'Stream B');

        await act(async () => {
            streamB.emit('source.completed', new MessageEvent('source.completed', { lastEventId: '1' }));
            streamB.emit('source.completed', new MessageEvent('source.completed', { lastEventId: '2' }));
            await Promise.resolve();
        });
        await act(async () => {
            resolveLiveA?.({
                counts: { unique_works: 0 },
                id: 'search-a',
                query: 'query a',
                result_count: 0,
                results: [],
                source_ids: ['crossref'],
                source_status: { crossref: { count: 0, state: 'completed' } },
                state: 'completed',
            });
            await Promise.resolve();
        });
        expect(mockedFetchLiteratureSearch.mock.calls.filter(([id]) => id === 'search-a')).toHaveLength(2);
        expect(streamB.closed).toBe(false);

        await act(async () => {
            resolveLiveB?.({
                counts: { unique_works: 0 },
                id: 'search-b',
                query: 'query b',
                result_count: 0,
                results: [],
                source_ids: ['crossref'],
                source_status: { crossref: { count: 0, state: 'running' } },
                state: 'running',
            });
            await Promise.resolve();
        });
        expect(mockedFetchLiteratureSearch.mock.calls.filter(([id]) => id === 'search-b')).toHaveLength(3);
    });

    it('archives one or all finished searches and restores them after reopening the panel', async () => {
        const key = searchHistoryStorageKey(getActiveVaultId(), null);
        removeStorage(key);
        try {
            await renderPage();
            mockedFetchLiteratureSearches.mockResolvedValue([
                { id: 'one', query: 'First finished search', result_count: 2, state: 'completed' },
                { id: 'two', query: 'Second finished search', result_count: 0, state: 'failed' },
                { id: 'active', query: 'Running search', result_count: 2, state: 'running' },
                { id: 'queued', query: 'Queued search', result_count: 0, state: 'queued' },
            ]);
            const page = requiredContainer();
            const historyButton = buttonContaining(page, 'literature.search.history');
            const history = () => {
                const panel = page.querySelector<HTMLElement>('.literature-search-history');
                if (!panel) throw new Error('History panel not found.');
                return panel;
            };
            const historyAction = (key: string) => {
                const action = history().querySelector<HTMLButtonElement>(`[aria-label="literature.search.${key}"]`);
                if (!action) throw new Error(`History action not found: ${key}`);
                return action;
            };

            await click(historyButton);
            await click(historyAction('refresh_history'));
            expect(history().querySelectorAll('[aria-label="literature.search.archive_one"]')).toHaveLength(2);
            await click(historyAction('archive_one'));
            expect(history().textContent).not.toContain('First finished search');
            expect(history().textContent).toContain('Second finished search');
            await click(buttonContaining(history(), 'literature.search.archive_all'));
            expect(history().textContent).not.toContain('Second finished search');
            expect(history().textContent).toContain('Running search');
            expect(history().textContent).toContain('Queued search');

            await click(historyButton);
            await click(historyButton);
            expect(history().textContent).not.toContain('First finished search');
            await click(buttonContaining(history(), 'literature.search.archive_show'));
            expect(history().textContent).toContain('First finished search');
            expect(history().textContent).toContain('Second finished search');
            expect(history().textContent).not.toContain('Running search');
            await click(historyAction('archive_restore_one'));
            expect(history().textContent).not.toContain('First finished search');
            await click(buttonContaining(history(), 'literature.search.archive_restore_all'));
            expect(history().textContent).toContain('literature.search.archive_empty');
            await click(buttonContaining(history(), 'literature.search.archive_back'));
            expect(history().textContent).toContain('First finished search');
            expect(history().textContent).toContain('Second finished search');
            expect(history().textContent).toContain('Running search');
            expect(mockedFetchLiteratureSearch).not.toHaveBeenCalled();
        } finally {
            removeStorage(key);
        }
    });

    it('distinguishes initial loading, a failed request and a confirmed empty history', async () => {
        await renderPage();
        let rejectHistory: (() => void) | undefined;
        mockedFetchLiteratureSearches.mockImplementationOnce(() => new Promise((_resolve, reject) => {
            rejectHistory = () => { reject(new Error('Unavailable')); };
        }));
        const page = requiredContainer();
        expect(mockedFetchLiteratureSearches).not.toHaveBeenCalled();
        await click(buttonContaining(page, 'literature.search.history'));
        const panel = page.querySelector('.literature-search-history');
        if (!panel) throw new Error('Search history panel is missing.');
        expect(panel.textContent).toContain('literature.search.loading_history');
        expect(panel.textContent).not.toContain('literature.search.no_history');
        const refresh = panel.querySelector<HTMLButtonElement>('[aria-label="literature.search.refresh_history"]');
        if (!refresh) throw new Error('Refresh history button is missing.');
        expect(refresh.disabled).toBe(true);
        await act(async () => { rejectHistory?.(); await Promise.resolve(); });
        expect(panel.textContent).toContain('literature.search.history_load_error');
        expect(panel.textContent).not.toContain('literature.search.no_history');
        await click(refresh);
        expect(panel.textContent).toContain('literature.search.no_history');
        expect(panel.textContent).not.toContain('literature.search.loading_history');
        expect(mockedFetchLiteratureSearches).toHaveBeenCalledTimes(2);
    });

    it('shows immediate opening status and loads saved results without repeating the search', async () => {
        await renderPage();
        mockedFetchLiteratureSearches.mockResolvedValue([
            {
                id: 'saved-history-1',
                query: 'historia',
                result_count: 1,
                state: 'completed',
            },
        ]);
        const savedResult = {
            counts: { unique_works: 1 },
            id: 'saved-history-1',
            query: 'historia',
            result_count: 1,
            results: [work],
            source_ids: ['crossref'],
            source_status: { crossref: { count: 1, state: 'completed' } },
            state: 'completed',
        };
        let resolveSaved: ((value: typeof savedResult) => void) | undefined;
        mockedFetchLiteratureSearch.mockImplementationOnce(() => new Promise(resolve => { resolveSaved = resolve; }));
        const page = requiredContainer();
        await click(buttonContaining(page, 'literature.search.history'));
        const refreshHistory = page.querySelector<HTMLButtonElement>(
            'button[aria-label="literature.search.refresh_history"]',
        );
        if (!refreshHistory) throw new Error('Refresh history button is missing.');
        await click(refreshHistory);
        expect(page.querySelector('.literature-search-history')).not.toBeNull();
        const savedButton = buttonContaining(page, 'historia');
        await click(savedButton);
        expect(savedButton.getAttribute('aria-busy')).toBe('true');
        expect(savedButton.textContent).toContain('literature.search.opening_history');
        expect(page.querySelector('.literature-search-history [role="status"]')?.textContent)
            .toBe('literature.search.opening_history');
        await click(savedButton);
        expect(mockedFetchLiteratureSearch).toHaveBeenCalledTimes(1);
        expect(mockedFetchLiteratureSearch).toHaveBeenCalledWith('saved-history-1', 0, 50);
        expect(mockedCreateLiteratureSearch).not.toHaveBeenCalled();
        await act(async () => { resolveSaved?.(savedResult); await Promise.resolve(); });
        expect(page.querySelector('.literature-search-history')).toBeNull();
        expect(page.textContent).toContain('DOI 10.1000/evidence');
    });
});

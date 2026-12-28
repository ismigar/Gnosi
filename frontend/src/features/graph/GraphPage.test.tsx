import React, { act, type ReactNode } from 'react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { fetchGraphConfiguration, updateConfiguration } from '../../shared/api/configuration';
import { fetchVaultGraph } from '../../shared/api/graph';
import { fetchVaultGlobalIndex, fetchVaultTables } from '../../shared/api/vaults';
import { dispatchWindowEvent } from '../../shared/platform/browser-events';
import { emitConfigChanged } from '../../shared/platform/configEvents';
import GraphPage from './GraphPage';
import { useMediaQuery } from '../../shared/hooks/useMediaQuery';


const graphViewerMocks = vi.hoisted(() => ({
  center: vi.fn(),
  fullscreen: vi.fn(),
  panToGraphPoint: vi.fn(),
  panToNode: vi.fn(),
  zoomIn: vi.fn(),
  zoomOut: vi.fn(),
}));


vi.mock('react-i18next', () => ({
  Trans: ({ children }: { children?: ReactNode }) => children,
  useTranslation: () => ({
    t: (key: string, fallback?: string | Readonly<Record<string, unknown>>) => {
      if (typeof fallback === 'string') return fallback;
      if (fallback && typeof fallback.defaultValue === 'string') {
        const count = typeof fallback.count === 'number' ? fallback.count : 0;
        return fallback.defaultValue.replace('{{count}}', String(count));
      }
      return key;
    },
  }),
}));


vi.mock('react-router-dom', () => ({
  useLocation: () => ({ search: '' }),
}));


vi.mock('../../shared/api/configuration', () => ({
  fetchGraphConfiguration: vi.fn(),
  updateConfiguration: vi.fn(),
}));


vi.mock('../../shared/api/graph', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../shared/api/graph')>(),
  fetchVaultGraph: vi.fn(),
}));
vi.mock('../../shared/api/vaults', () => ({
  fetchVaultGlobalIndex: vi.fn(),
  fetchVaultTables: vi.fn(),
}));


vi.mock('../../shared/ui/layout/Layout', () => ({
  Layout: ({
    bottomPanel,
    children,
    controls,
    sidebar,
  }: {
    bottomPanel?: ReactNode;
    children?: ReactNode;
    controls?: ReactNode;
    sidebar?: ReactNode;
  }) => (
    <main>
      <aside>{sidebar}</aside>
      <section>{controls}{children}</section>
      <footer>{bottomPanel}</footer>
    </main>
  ),
}));


vi.mock('./panels/Sidebar', () => ({
  Sidebar: ({
    afterWidgets,
    children,
    colorMode,
    filters,
    onSearchSubmit,
  }: {
    afterWidgets?: ReactNode;
    children?: ReactNode;
    colorMode: string;
    filters?: ReactNode;
    onSearchSubmit?: (term: string) => void;
  }) => (
    <div data-testid="sidebar" data-color-mode={colorMode}>
      <button
        type="button"
        onClick={() => { onSearchSubmit?.('Target'); }}
      >
        Search target
      </button>
      {children}
      {filters}
      {afterWidgets}
    </div>
  ),
}));


vi.mock('../../shared/graph/viewer/GraphViewer', async () => {
  const { forwardRef, useImperativeHandle } = await import('react');
  interface MockGraphViewerProps {
    readonly filters: { readonly selectedNode?: string | null };
  }
  return {
    GraphViewer: forwardRef(function MockGraphViewer(
      { filters }: MockGraphViewerProps,
      ref: React.ForwardedRef<typeof graphViewerMocks>,
    ) {
      useImperativeHandle(ref, () => graphViewerMocks);
      return (
        <div data-testid="graph-viewer" data-selected-node={filters.selectedNode ?? ''} />
      );
    }),
  };
});


vi.mock('../../shared/graph/minimap/Minimap', () => ({ Minimap: () => <div>Minimap</div> }));
vi.mock('./panels/NodeDetailsPanel', () => ({
  NodeDetailsPanel: () => <div>Node details</div>,
}));
vi.mock('./panels/VisualizationSection', () => ({
  VisualizationSection: () => <div>Visualization</div>,
}));
vi.mock('./panels/ForcesSection', () => ({
  ForcesSection: () => <div>Forces</div>,
}));
vi.mock('./panels/ConnectionList', () => ({
  ConnectionList: () => <div>Connections</div>,
}));
vi.mock('../../shared/hooks/useMediaQuery', () => ({ useMediaQuery: vi.fn(() => false) }));
vi.mock('./panels/Legend', () => ({
  Legend: ({
    filteredEdgesCount,
    filteredNodesCount,
  }: {
    filteredEdgesCount?: number;
    filteredNodesCount?: number;
  }) => <div>Counts {filteredNodesCount}/{filteredEdgesCount}</div>,
}));



const reactTestGlobal = globalThis as typeof globalThis & {
  IS_REACT_ACT_ENVIRONMENT: boolean;
};
reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;


const mockedFetchConfiguration = vi.mocked(fetchGraphConfiguration);
const mockedFetchGraph = vi.mocked(fetchVaultGraph);
const mockedFetchGlobalIndex = vi.mocked(fetchVaultGlobalIndex);
const mockedFetchTables = vi.mocked(fetchVaultTables);
const mockedUpdateConfiguration = vi.mocked(updateConfiguration);


let container: HTMLDivElement;
let queryClient: QueryClient;
let root: Root;


beforeEach(() => {
  vi.useFakeTimers();
  vi.mocked(useMediaQuery).mockReturnValue(false);
  queryClient = new QueryClient({
    defaultOptions: {
      mutations: { retry: false },
      queries: { retry: false },
    },
  });
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
  mockedFetchConfiguration.mockResolvedValue({
    graph: {
      graph_table_filters: [],
      sources_initialized: true,
      visible_databases: ['wiki'],
      visible_fields: ['wiki:Status'],
      visible_tables: [],
    },
  });
  mockedFetchGraph.mockResolvedValue({
    edges: [],
    legend: { clusters: [], kinds: [] },
    nodes: [{
      cluster: 'cluster-a',
      color: '#334155',
      created_time: '2026-08-30T00:00:00Z',
      database_id: null,
      id: 'target-id',
      key: 'target-id',
      kind: 'Wiki',
      label: 'Target',
      metadata: { Status: 'Done' },
      path: 'Target.md',
      size: 8,
      table_id: null,
    }],
  });
  mockedFetchGlobalIndex.mockResolvedValue({});
  mockedFetchTables.mockResolvedValue([]);
  mockedUpdateConfiguration.mockResolvedValue({ message: '', status: 'success' });
});


afterEach(() => {
  act(() => { root.unmount(); });
  container.remove();
  vi.useRealTimers();
  vi.clearAllMocks();
});


async function renderLoadedPage(): Promise<void> {
  await act(async () => {
    root.render(
      <QueryClientProvider client={queryClient}>
        <GraphPage />
      </QueryClientProvider>,
    );
    await Promise.resolve();
    await Promise.resolve();
  });
  await act(async () => {
    await vi.advanceTimersByTimeAsync(1);
  });
}


function button(label: string): HTMLButtonElement {
  const found = [...container.querySelectorAll('button')].find(
    (item) => item.textContent.trim() === label,
  );
  if (!(found instanceof HTMLButtonElement)) {
    throw new Error(`Button not found: ${label}`);
  }
  return found;
}


describe('GraphPage', () => {
  it('keeps the minimap optional on compact screens', async () => {
    vi.mocked(useMediaQuery).mockReturnValue(true);
    await renderLoadedPage();
    const toggle = container.querySelector<HTMLButtonElement>('[aria-label="Minimap"]');
    expect(toggle?.getAttribute('aria-expanded')).toBe('false');
    expect(container.textContent).not.toContain('Minimap');
    act(() => { toggle?.click(); });
    expect(toggle?.getAttribute('aria-expanded')).toBe('true');
    expect(container.textContent).toContain('Minimap');
    act(() => { toggle?.click(); });
    expect(container.textContent).not.toContain('Minimap');
  });
  it('uses the shared ring, not an estimated percentage, during graph load', async () => {
    mockedFetchGraph.mockReturnValue(new Promise(() => {}));
    await renderLoadedPage();
    expect(container.querySelector('.gnosi-busy-spinner')).not.toBeNull();
    expect(container.querySelector('[role="progressbar"]')).toBeNull();
  });
  it('explains partial metadata without reporting zero unreadable folders', async () => {
    mockedFetchGraph.mockResolvedValue({ edges: [], legend: { clusters: [], kinds: [] }, nodes: [], partial: true, skipped_dirs: [] });
    await renderLoadedPage();
    expect(container.textContent).toContain('Some graph metadata could not be read');
    expect(container.textContent).not.toContain('vault folders could not be read');
  });
  it('shows available graph data without an artificial loading delay', async () => {
    await renderLoadedPage();
    expect(container.querySelector('[data-testid="graph-viewer"]')).not.toBeNull();
    expect(container.textContent).not.toContain('Loading');
    expect(container.textContent).toContain('Minimap');
  });
  it('does not seed graph sources before graph configuration exists', async () => {
    mockedFetchConfiguration.mockResolvedValue({});
    await renderLoadedPage();

    expect(mockedUpdateConfiguration).not.toHaveBeenCalled();
  });

  it('seeds classified sources once when graph configuration is uninitialized', async () => {
    mockedFetchConfiguration.mockResolvedValue({ graph: {} });
    await renderLoadedPage();

    expect(mockedUpdateConfiguration).toHaveBeenCalledTimes(1);
    expect(mockedUpdateConfiguration).toHaveBeenCalledWith({
      graph: {
        sources_initialized: true,
        visible_databases: ['wiki'],
        visible_tables: ['wiki'],
      },
    });
  });

  it('loads graph data and renders safe system-field filters', async () => {
    await renderLoadedPage();

    expect(container.textContent).toContain('Wiki: Status');
    expect(container.textContent).toContain('Done (1)');
    expect(container.textContent).toContain('Counts 1/0');
    expect(mockedUpdateConfiguration).not.toHaveBeenCalled();
    expect(mockedFetchGraph).toHaveBeenCalledTimes(1);
    expect(mockedFetchConfiguration).toHaveBeenCalledTimes(1);
    expect(mockedFetchTables).toHaveBeenCalledTimes(1);
    expect(mockedFetchGlobalIndex).toHaveBeenCalledTimes(1);
    expect(mockedFetchGraph).toHaveBeenCalledWith(expect.any(AbortSignal));
    expect(mockedFetchConfiguration).toHaveBeenCalledWith(expect.any(AbortSignal));
    expect(mockedFetchTables).toHaveBeenCalledWith(
      undefined,
      expect.any(AbortSignal),
    );
    expect(mockedFetchGlobalIndex).toHaveBeenCalledWith(expect.any(AbortSignal));
  });

  it('refreshes only the cached configuration after a configuration event', async () => {
    await renderLoadedPage();

    await act(async () => {
      emitConfigChanged();
      await Promise.resolve();
    });

    expect(mockedFetchConfiguration).toHaveBeenCalledTimes(2);
    expect(mockedFetchGraph).toHaveBeenCalledTimes(1);
    expect(mockedFetchTables).toHaveBeenCalledTimes(1);
    expect(mockedFetchGlobalIndex).toHaveBeenCalledTimes(1);
  });

  it('navigates searches through GraphViewer and cycles cluster color mode', async () => {
    await renderLoadedPage();

    act(() => { button('Search target').click(); });
    expect(graphViewerMocks.panToNode).toHaveBeenCalledWith('target-id', 2.5);
    expect(container.querySelector('[data-testid="graph-viewer"]')
      ?.getAttribute('data-selected-node')).toBe('target-id');

    act(() => {
      dispatchWindowEvent(new KeyboardEvent('keydown', {
        key: 'c',
        metaKey: true,
        shiftKey: true,
      }));
    });
    expect(container.querySelector('[data-testid="sidebar"]')
      ?.getAttribute('data-color-mode')).toBe('cluster');
  });
});

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { useLocation } from 'react-router-dom';
import i18n from '../../../shared/i18n/i18n';
import { useQueryClient } from '@tanstack/react-query';
import type { ConfigurationDocument } from '../../../shared/api/configuration';

import type { ViewerRenderer } from '../../../shared/graph/viewer/types';
import { useConfigChanged } from '../../../shared/platform/configEvents';
import { logError, notifyError } from '../../../shared/notifications/notifyError';
import type { VaultGlobalIndex, VaultRegistryRecord } from '../../../shared/api/vaults';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { isSmallGraph } from '../../../shared/graph/model/smallGraph';
import { applyFilters } from '../../../shared/graph/filtering/graphFilters';
import { getConnectionTypeCounts } from '../model/graphLegend';
import {
  getVisibleSemanticEdges,
  hasSemanticSuggestions,
} from '../../../shared/graph/model/semanticOverlay';
import {
  buildFilterGraph,
  deriveFieldValues,
  deriveFolderNames,
  deriveGraphSources,
  deriveIdLabels,
  deriveMediaTags,
  deriveTimelineRange,
  displayGraphFieldValue,
  findShortestPath,
  graphSettingsFromDocument,
  seedGraphConfigurationDocument,
  type FieldFilters,
  type GraphData,
  type GraphPageGraph,
} from './graphPageModel';
import { graphServerQueryKeys, useGraphServerData } from './useGraphServerData';
import { getActiveVaultId } from '../../../shared/api/vault-context';
import { createGraphTogglePersistence } from './graphTogglePersistence';


const EMPTY_GRAPH: GraphData = {
  edges: [],
  legend: { clusters: [], kinds: [] },
  nodes: [],
};
const EMPTY_GLOBAL_INDEX: VaultGlobalIndex = {};
const EMPTY_TABLES: VaultRegistryRecord[] = [];


export interface GraphViewerHandle {
  center(): void;
  fullscreen(): void;
  panToGraphPoint(x: number, y: number, ratio: number): void;
  panToNode(nodeId: string, ratio?: number | null): void;
  zoomIn(): void;
  zoomOut(): void;
}


function tableId(record: VaultRegistryRecord): string | null {
  const value = record.id;
  return typeof value === 'string' ? value : null;
}


function tableName(record: VaultRegistryRecord): string | null {
  const value = record.name;
  return typeof value === 'string' ? value : null;
}


export function useGraphPageController() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const vaultId = getActiveVaultId();
  const initialSearch = useRef(location.search);
  const graphViewerRef = useRef<GraphViewerHandle>(null);
  const server = useGraphServerData();
  const configurationQuery = server.configuration;
  const graphQuery = server.graph;
  const globalIndexQuery = server.globalIndex;
  const tablesQuery = server.tables;
  const replaceConfiguration = server.replaceConfiguration;
  const mutateConfiguration = server.updateConfiguration;
  const refetchConfiguration = configurationQuery.refetch;
  const refetchGraph = graphQuery.refetch;
  const [graphInstance, setGraphInstance] = useState<GraphPageGraph | null>(null);
  const [rendererInstance, setRendererInstance] = useState<ViewerRenderer | null>(null);
  const [isDarkMode, setIsDarkMode] = useState(
    () => document.documentElement.classList.contains('dark'),
  );
  const [searchTerm, setSearchTerm] = useState('');
  const [showSemanticSuggestions, setShowSemanticSuggestions] = useState(true);
  const [hideIsolated, setHideIsolatedState] = useState(false);
  const [onlyIsolated, setOnlyIsolatedState] = useState(false);
  const [activeClusters] = useState<ReadonlySet<string>>(() => new Set());
  const [activeKinds] = useState<ReadonlySet<string>>(() => new Set());
  const [activeProjects] = useState<ReadonlySet<string>>(() => new Set());
  const [colorMode, setColorMode] = useState('kind');
  const [visibleDatabases, setVisibleDatabases] = useState<string[]>([]);
  const [visibleTables, setVisibleTables] = useState<string[]>([]);
  const [sourcesInitialized, setSourcesInitialized] = useState(false);
  const [visibleFields, setVisibleFields] = useState<string[]>([]);
  const [graphTableFiltersSettings, setGraphTableFiltersSettings] = useState<string[]>([]);
  const [activeTableFilters, setActiveTableFilters] = useState<Set<string>>(() => new Set());
  const [activeMediaTags, setActiveMediaTags] = useState<Set<string>>(() => new Set());
  const [fieldFilters, setFieldFilters] = useState<FieldFilters>({});
  const [showArrows, setShowArrowsState] = useState(true);
  const [gravityUI, setGravityUI] = useState(0.1);
  const [repulsionUI, setRepulsionUI] = useState(1000);
  const [frictionUI, setFrictionUI] = useState(10);
  const [edgeInfluenceUI, setEdgeInfluenceUI] = useState(0);
  const [linLogMode, setLinLogModeState] = useState(false);
  const [strongGravityMode, setStrongGravityModeState] = useState(true);
  const [outboundAttractionDistribution, setOutboundAttractionDistributionState] = useState(false);
  const [gravity, setGravity] = useState(0.1);
  const [repulsion, setRepulsion] = useState(1000);
  const [friction, setFriction] = useState(10);
  const [edgeInfluence, setEdgeInfluence] = useState(0);
  const [selectedNode, setSelectedNode] = useState<string | null>(null);
  const [depth, setDepth] = useState(1);
  const [isPathfindingMode, setPathfindingModeState] = useState(false);
  const [pathSource, setPathSource] = useState<string | null>(null);
  const [pathTarget, setPathTarget] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);
  const [timelineDate, setTimelineDate] = useState<number | null>(null);
  const [timelineRange, setTimelineRange] = useState<readonly [number, number] | null>(null);

  const togglePersistence = useMemo(() => createGraphTogglePersistence({
    scope: queryClient,
    vaultId,
    save: mutateConfiguration,
    acknowledge: (key, value) => {
      queryClient.setQueryData<ConfigurationDocument>(
        graphServerQueryKeys.configuration(vaultId),
        (document) => {
          if (!document) return document;
          const graph: Readonly<Record<string, unknown>> = typeof document.graph === 'object' && document.graph !== null
            && !Array.isArray(document.graph) ? document.graph as Readonly<Record<string, unknown>> : {};
          const physics: Readonly<Record<string, unknown>> = typeof graph.physics === 'object' && graph.physics !== null
            && !Array.isArray(graph.physics) ? graph.physics as Readonly<Record<string, unknown>> : {};
          return { ...document, graph: { ...graph, ...(key === 'show_arrows'
            ? { show_arrows: value } : { physics: { ...physics, [key]: value } }) } };
        },
      );
    },
    change: (key, value) => {
      switch (key) {
        case 'show_arrows': setShowArrowsState(value); break;
        case 'lin_log_mode': setLinLogModeState(value); break;
        case 'strong_gravity_mode': setStrongGravityModeState(value); break;
        case 'outbound_attraction_distribution': setOutboundAttractionDistributionState(value); break;
      }
    },
    onError: (error) => { notifyError('graph-config-save', error, i18n.t('settings.save_error')); },
  }), [mutateConfiguration, queryClient, vaultId]);
  useEffect(() => togglePersistence.subscribe(), [togglePersistence]);
  const setShowArrows = useCallback((value: boolean) => {
    togglePersistence.set('show_arrows', value);
  }, [togglePersistence]);
  const setLinLogMode = useCallback((value: boolean) => {
    togglePersistence.set('lin_log_mode', value);
  }, [togglePersistence]);
  const setStrongGravityMode = useCallback((value: boolean) => {
    togglePersistence.set('strong_gravity_mode', value);
  }, [togglePersistence]);
  const setOutboundAttractionDistribution = useCallback((value: boolean) => {
    togglePersistence.set('outbound_attraction_distribution', value);
  }, [togglePersistence]);

  useEffect(() => {
    const timer = setTimeout(() => { setGravity(gravityUI); }, 300);
    return () => { clearTimeout(timer); };
  }, [gravityUI]);
  useEffect(() => {
    const timer = setTimeout(() => { setRepulsion(repulsionUI); }, 300);
    return () => { clearTimeout(timer); };
  }, [repulsionUI]);
  useEffect(() => {
    const timer = setTimeout(() => { setFriction(frictionUI); }, 300);
    return () => { clearTimeout(timer); };
  }, [frictionUI]);
  useEffect(() => {
    const timer = setTimeout(() => { setEdgeInfluence(edgeInfluenceUI); }, 300);
    return () => { clearTimeout(timer); };
  }, [edgeInfluenceUI]);

  const graphData = graphQuery.data ?? (graphQuery.isError ? EMPTY_GRAPH : null);
  const small = isSmallGraph(graphData?.nodes.length ?? 0);
  const [labelThreshold = small ? 1 : 14, setLabelThreshold] = useState<number>();
  const [nodeSize = small ? 3 : 0.4, setNodeSize] = useState<number>();
  const [edgeThickness = small ? 3 : 0.05, setEdgeThickness] = useState<number>();
  const config = configurationQuery.data ?? null;
  const availableTables = tablesQuery.data ?? EMPTY_TABLES;
  const idTitleMap = globalIndexQuery.data ?? EMPTY_GLOBAL_INDEX;
  const loading = graphQuery.isPending || refreshing;

  const fetchGraphData = useCallback(async (isBackground = false): Promise<void> => {
    if (!isBackground) setRefreshing(true);
    try {
      await refetchGraph();
    } finally {
      if (!isBackground) setRefreshing(false);
    }
  }, [refetchGraph]);

  useConfigChanged(() => { void refetchConfiguration(); });

  useEffect(() => {
    if (graphQuery.error) logError('graph-load', graphQuery.error);
  }, [graphQuery.error]);
  useEffect(() => {
    if (configurationQuery.error) {
      logError('graph-config-load', configurationQuery.error);
    }
  }, [configurationQuery.error]);
  useEffect(() => {
    if (tablesQuery.error) logError('graph-filter-tables', tablesQuery.error);
  }, [tablesQuery.error]);
  useEffect(() => {
    if (globalIndexQuery.error) {
      logError('graph-global-index', globalIndexQuery.error);
    }
  }, [globalIndexQuery.error]);

  useEffect(() => {
    const root = document.documentElement;
    const observer = new MutationObserver(() => {
      setIsDarkMode(root.classList.contains('dark'));
    });
    observer.observe(root, { attributes: true, attributeFilter: ['class'] });
    const node = new URLSearchParams(initialSearch.current).get('node');
    if (node) {
      setTimeout(() => {
        setSelectedNode(node);
        graphViewerRef.current?.panToNode(node, 2.5);
      }, 1500);
    }
    return () => { observer.disconnect(); };
  }, []);

  const settings = useMemo(() => graphSettingsFromDocument(config), [config]);
  useEffect(() => {
    if (!settings) return undefined;
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      const seeded = Boolean(settings.sources_initialized);
      setSourcesInitialized(seeded);
      if (settings.visible_databases) setVisibleDatabases([...settings.visible_databases]);
      if (settings.visible_tables) setVisibleTables([...settings.visible_tables]);
      if (settings.visible_fields) setVisibleFields([...settings.visible_fields]);
      if (settings.field_defaults) {
        setFieldFilters(Object.fromEntries(
          Object.entries(settings.field_defaults)
            .filter(([, value]) => Boolean(value))
            .map(([key, value]) => [key, new Set([value])]),
        ));
      }
      const tableFilters = settings.graph_table_filters?.length
        ? [...settings.graph_table_filters]
        : [...(settings.visible_tables ?? [])];
      setGraphTableFiltersSettings(tableFilters);
      const wikiVisible = seeded
        ? Boolean(settings.visible_databases?.includes('wiki'))
        : (!settings.visible_databases?.length
          || settings.visible_databases.includes('wiki'));
      setActiveTableFilters(new Set([
        ...(wikiVisible ? ['__wiki__'] : []),
        ...tableFilters,
      ]));
      togglePersistence.hydrate(settings);
      if (settings.label_threshold) setLabelThreshold(settings.label_threshold);
      if (settings.node_size) setNodeSize(settings.node_size);
      if (settings.edge_thickness) setEdgeThickness(settings.edge_thickness);
      const physics = settings.physics;
      if (physics?.gravity !== undefined) {
        setGravityUI(physics.gravity); setGravity(physics.gravity);
      }
      if (physics?.repulsion !== undefined) {
        setRepulsionUI(physics.repulsion); setRepulsion(physics.repulsion);
      }
      if (physics?.friction !== undefined) {
        setFrictionUI(physics.friction); setFriction(physics.friction);
      }
      if (physics?.edge_influence !== undefined) {
        setEdgeInfluenceUI(physics.edge_influence); setEdgeInfluence(physics.edge_influence);
      }
    });
    return () => { active = false; };
  }, [settings, togglePersistence]);

  useEffect(() => {
    if (!config || !settings || settings.sources_initialized || !graphData?.nodes.length) {
      return;
    }
    const currentConfig = config;
    const selection = deriveGraphSources(graphData.nodes);
    if (selection.databases.length === 0 && selection.tables.length === 0) return;
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      setVisibleDatabases(selection.databases);
      setVisibleTables(selection.tables);
      setSourcesInitialized(true);
      void mutateConfiguration({
        graph: {
          sources_initialized: true,
          visible_databases: selection.databases,
          visible_tables: selection.tables,
        },
      })
        .then(() => {
          if (getActiveVaultId() !== vaultId) return;
          const latest = queryClient.getQueryData<ConfigurationDocument>(
            graphServerQueryKeys.configuration(vaultId),
          ) ?? currentConfig;
          replaceConfiguration(seedGraphConfigurationDocument(latest, selection));
        })
        .catch((caught: unknown) => { logError('graph-source-seed', caught); });
    });
    return () => { active = false; };
  }, [
    config,
    graphData,
    mutateConfiguration,
    replaceConfiguration,
    queryClient,
    settings,
    vaultId,
  ]);

  const hasClusterData = useMemo(
    () => graphData?.nodes.some((node) => Boolean(node.cluster)) ?? false,
    [graphData],
  );
  useEffect(() => subscribeWindowEvent('keydown', (event) => {
    if (!(event.metaKey || event.ctrlKey)
      || !event.shiftKey
      || event.key.toLowerCase() !== 'c') return;
    event.preventDefault();
    setColorMode((current) => {
      const modes = hasClusterData ? ['kind', 'cluster'] : ['kind'];
      return modes[(modes.indexOf(current) + 1) % modes.length] ?? 'kind';
    });
  }), [hasClusterData]);

  const incomingTimelineRange = useMemo(() => deriveTimelineRange(graphData), [graphData]);
  // Use the eventual initial cutoff immediately. Committing it below must not
  // change filters and restart a simulation that just began with the same data.
  const effectiveTimelineDate = timelineDate ?? incomingTimelineRange?.[1] ?? null;
  useEffect(() => {
    if (!incomingTimelineRange) return;
    const maximum = incomingTimelineRange[1];
    queueMicrotask(() => {
      setTimelineRange(incomingTimelineRange);
      setTimelineDate((current) => current || maximum);
    });
  }, [incomingTimelineRange]);

  const memoizedGraph = useMemo(() => buildFilterGraph(graphData), [graphData]);
  const pathResult = useMemo(
    () => findShortestPath(graphInstance, pathSource, pathTarget),
    [graphInstance, pathSource, pathTarget],
  );
  const filters = useMemo(() => ({
    activeClusters,
    activeKinds,
    activeMediaTags,
    activeProjects,
    activeTableFilters,
    depth,
    fieldFilters,
    graphTableFiltersSettings,
    hideIsolated,
    onlyIsolated,
    pathResult,
    searchTerm,
    selectedNode,
    showSemanticSuggestions,
    sourcesInitialized,
    timelineDate: effectiveTimelineDate,
    visibleDatabases,
    visibleTables,
  }), [activeClusters, activeKinds, activeMediaTags, activeProjects,
    activeTableFilters, depth, fieldFilters, graphTableFiltersSettings,
    hideIsolated, onlyIsolated, pathResult, searchTerm, selectedNode,
    showSemanticSuggestions, sourcesInitialized, effectiveTimelineDate,
    visibleDatabases, visibleTables]);
  const graphCounts = useMemo(() => {
    if (!memoizedGraph) return { edges: 0, nodes: 0, types: {} };
    const { visibleEdges, visibleNodes } = applyFilters(memoizedGraph, filters);
    const suggestions = getVisibleSemanticEdges(
      graphData?.edges,
      visibleNodes,
      showSemanticSuggestions,
    );
    return {
      edges: visibleEdges.size,
      nodes: visibleNodes.size,
      types: getConnectionTypeCounts([
        ...[...visibleEdges].map((edge) => memoizedGraph.getEdgeAttributes(edge)),
        ...suggestions,
      ]),
    };
  }, [filters, graphData?.edges, memoizedGraph, showSemanticSuggestions]);

  const fieldValuesByKey = useMemo(
    () => deriveFieldValues(memoizedGraph, visibleFields),
    [memoizedGraph, visibleFields],
  );
  const idLabelResolver = useMemo(
    () => deriveIdLabels(graphData, idTitleMap),
    [graphData, idTitleMap],
  );
  const folderNameByTableId = useMemo(() => deriveFolderNames(graphData), [graphData]);
  const mediaTagsList = useMemo(() => deriveMediaTags(graphData), [graphData]);

  const handleSearchSubmit = useCallback((term: string): void => {
    if (!graphData || !term) return;
    const normalized = term.toLowerCase();
    const nodes = graphData.nodes;
    const match = nodes.find((node) => node.label.toLowerCase() === normalized)
      ?? nodes.find((node) => node.label.toLowerCase().startsWith(normalized))
      ?? nodes.find((node) => node.label.toLowerCase().includes(normalized));
    if (!match) return;
    const key = String(match.key);
    setSelectedNode(key);
    graphViewerRef.current?.panToNode(key, 2.5);
  }, [graphData]);

  const setHideIsolated = useCallback((checked: boolean): void => {
    setHideIsolatedState(checked);
    if (checked) setOnlyIsolatedState(false);
  }, []);
  const setOnlyIsolated = useCallback((checked: boolean): void => {
    setOnlyIsolatedState(checked);
    if (checked) setHideIsolatedState(false);
  }, []);
  const setIsPathfindingMode = useCallback((enabled: boolean): void => {
    setPathfindingModeState(enabled);
    if (!enabled) { setPathSource(null); setPathTarget(null); }
  }, []);
  const selectPathNode = useCallback((nodeId: string): void => {
    if (!pathSource) setPathSource(nodeId);
    else if (!pathTarget) setPathTarget(nodeId);
    else { setPathSource(nodeId); setPathTarget(null); }
  }, [pathSource, pathTarget]);
  const toggleSetValue = useCallback((
    setter: React.Dispatch<React.SetStateAction<Set<string>>>,
    value: string,
  ): void => {
    setter((current) => {
      const next = new Set(current);
      if (next.has(value)) next.delete(value); else next.add(value);
      return next;
    });
  }, []);

  return {
    controller: {
      activeMediaTags, activeTableFilters, availableTables, colorMode, depth,
      displayFieldValue: (value: string) => displayGraphFieldValue(value, idLabelResolver),
      edgeInfluence, edgeInfluenceUI, edgeThickness, fetchGraphData,
      fieldFilters, fieldValuesByKey, filters, folderNameByTableId, friction,
      frictionUI, graphCounts, graphData, graphInstance, graphTableFiltersSettings,
      gravity, gravityUI, handleSearchSubmit, hasClusterData,
      hasSemanticData: hasSemanticSuggestions(graphData?.edges), hideIsolated,
      isDarkMode, isPathfindingMode, labelThreshold, linLogMode, loading,
      mediaTagsList, nodeSize, onlyIsolated,
      outboundAttractionDistribution, pathResult, pathSource, pathTarget,
      rendererInstance, repulsion, repulsionUI, searchTerm, selectedNode,
      setActiveMediaTags, setActiveTableFilters, setColorMode, setDepth,
      setEdgeInfluenceUI, setEdgeThickness, setFieldFilters, setFrictionUI,
      setGraphInstance, setGravityUI, setHideIsolated, setIsPathfindingMode,
      setLabelThreshold, setLinLogMode, setNodeSize, setOnlyIsolated,
      setOutboundAttractionDistribution, setPathSource, setPathTarget,
      setRendererInstance, setRepulsionUI, setSearchTerm, setSelectedNode,
      setShowArrows, setShowSemanticSuggestions, setStrongGravityMode,
      setTimelineDate, showArrows, showSemanticSuggestions, sourcesInitialized,
      strongGravityMode, tableId, tableName, timelineDate: effectiveTimelineDate, timelineRange,
      toggleSetValue, visibleDatabases, visibleFields, visibleTables,
      selectPathNode,
    },
    graphViewerRef,
  };
}


export type GraphPageController = ReturnType<
  typeof useGraphPageController
>['controller'];

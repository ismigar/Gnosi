import { useVisitState } from '../../../shared/routing/visits';
import { useCallback, useEffect, useMemo, useRef, useState, type SyntheticEvent } from 'react';
import { toast } from '../../../shared/notifications/toast';
import { apiErrorDetail } from '../../../shared/api/errors';
import {
  cancelLiteratureSearch,
  captureLiteratureWork,
  createLiteratureSearch,
  importLiteratureWorks,
  runLiteratureAi,
  type LiteratureJson,
} from '../../../shared/api/literature';
import {
  fetchLiteratureConfiguration,
  updateLiteratureConfiguration,
  type LiteratureConfiguration,
} from '../../../shared/api/literature-resources';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { defineStorageKey, stringStorageCodec, writeStorage } from '../../../shared/platform/browser-storage';
import { localizeIsbnLookupError } from '../isbnLookupError';
import {
  EMPTY_FILTERS,
  filtersFromSearch,
  rankWorks,
  searchWorks,
  TERMINAL_SEARCH_STATES,
} from './literatureModel';
import { LiteraturePdfError, reportedPdfUrl } from './literaturePdf';
import { attachSavedLiteraturePdf } from './savedLiteraturePdf';
import { useLiveSearchProgress } from './useLiveSearchProgress';
import { useSearchHistory } from './useSearchHistory';
import { notebookResourceIds } from './notebookSearchHandoff';
import type {
  LiteratureAiResultView,
  LiteratureFilters,
  LiteratureSearchView,
  LiteratureWorkView,
  ManualKind,
  Translate,
} from './literatureTypes';
import {
  asAiResult,
  asSearch,
  asWork,
} from './literatureTypes';

const CONFIGURE_PLUGIN_KEY = defineStorageKey(
  'gnosi:configure-plugin',
  stringStorageCodec,
  'session',
);

const EMPTY_CONFIGURATION: LiteratureConfiguration = {
  ai_agent_id: '',
  ai_agents: [],
  contact_email: '',
  hidden_sources: [],
  source_defaults: {},
  sources: [],
};

interface UseLiteratureSearchOptions {
  readonly t: Translate;
}

export function useLiteratureSearch({ t }: UseLiteratureSearchOptions) {
  const [tab, setTab] = useVisitState<'reviews' | 'search' | 'bookshop'>('references.tab', 'search');
  const [configuration, setConfiguration] = useState(EMPTY_CONFIGURATION);
  const [aiAgentId, setAiAgentId] = useState('');
  const [query, setQuery] = useVisitState('references.query', '');
  const [sourceQueries, setSourceQueries] = useState<Record<string, string>>({});
  const [filters, setFilters] = useVisitState<LiteratureFilters>('references.filters', EMPTY_FILTERS);
  const [selectedSources, setSelectedSources] = useState<ReadonlySet<string>>(new Set());
  const [searchResult, setSearchResult] = useState<LiteratureSearchView | null>(null);
  const [showHistory, setShowHistory] = useState(false);
  const { searchHistory, historyStatus, loadSearchHistory } = useSearchHistory(showHistory);
  const [resultOffset, setResultOffset] = useState(0);
  const [selectedIds, setSelectedIds] = useState<ReadonlySet<string>>(new Set());
  const [selectedWorkMap, setSelectedWorkMap] = useState<ReadonlyMap<string, LiteratureWorkView>>(
    new Map(),
  );
  const [preview, setPreview] = useState<LiteratureWorkView | null>(null);
  const [busy, setBusy] = useState('');
  const [attachingPdfId, setAttachingPdfId] = useState<string>();
  const attachingPdf = useRef(false);
  const [error, setError] = useState('');
  const [showFilters, setShowFilters] = useVisitState('references.showFilters', false);
  const [aiProposal, setAiProposal] = useState<LiteratureAiResultView | null>(null);
  const [aiAudits, setAiAudits] = useState<readonly LiteratureJson[]>([]);
  const [rerankAudit, setRerankAudit] = useState<LiteratureJson | null>(null);
  const [manualValue, setManualValue] = useState('');
  const [manualKind, setManualKind] = useState<ManualKind>('auto');
  const [manualWork, setManualWork] = useState<LiteratureWorkView | null>(null);
  const resultOffsetRef = useRef(0);

  const loadConfiguration = useCallback(async () => {
    try {
      const next = await fetchLiteratureConfiguration();
      setConfiguration(next);
      const firstAgent = next.ai_agents.find((agent) => typeof agent.id === 'string');
      setAiAgentId((current) => (
        current || next.ai_agent_id || (typeof firstAgent?.id === 'string' ? firstAgent.id : '')
      ));
      setSelectedSources((current) => current.size ? current : new Set(
        next.sources
          .filter((source) => (
            source.enabled && source.available && source.automated && !source.hidden
          ))
          .map((source) => source.id),
      ));
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.search.load_error')));
    }
  }, [t]);

  useEffect(() => {
    void Promise.resolve().then(loadConfiguration);
  }, [loadConfiguration]);

  const {
    followSearch,
    refreshSearch,
    resetProgressState,
  } = useLiveSearchProgress({
    loadSearchHistory,
    resultOffsetRef,
    setError,
    setSearchResult,
    t,
  });

  const openSearch = useCallback(async (searchId: string, offset = 0) => {
    resetProgressState();
    setError('');
    resultOffsetRef.current = offset;
    setResultOffset(offset);
    setSelectedIds(new Set());
    setSelectedWorkMap(new Map());
    setRerankAudit(null);
    const loaded = await refreshSearch(searchId, offset, { reportError: true });
    if (!loaded) return;
    setShowHistory(false);
    setQuery(loaded.query ?? '');
    setFilters(filtersFromSearch(loaded.filters));
    setSelectedSources(new Set(loaded.source_ids ?? []));
    setSourceQueries({ ...(loaded.source_queries ?? {}) });
    setAiAudits(loaded.ai_audits ?? []);
    if (!TERMINAL_SEARCH_STATES.has(loaded.state)) followSearch(searchId);
  }, [followSearch, refreshSearch, resetProgressState, setFilters, setQuery]);

  const executeSearch = async (searchQuery: string): Promise<void> => {
    const normalizedQuery = searchQuery.trim();
    if (!normalizedQuery || !selectedSources.size) return;
    setBusy('search');
    setError('');
    setSelectedIds(new Set());
    setSelectedWorkMap(new Map());
    setAiProposal(null);
    setRerankAudit(null);
    resetProgressState();
    resultOffsetRef.current = 0;
    setResultOffset(0);
    try {
      const created = asSearch(await createLiteratureSearch({
        ai_audits: [...aiAudits],
        filters,
        limit_per_source: 25,
        query: normalizedQuery,
        source_ids: [...selectedSources],
        source_queries: sourceQueries,
      }));
      setSearchResult(created);
      const refreshed = await refreshSearch(created.id, 0, { reportError: true });
      if (refreshed && !TERMINAL_SEARCH_STATES.has(refreshed.state)) {
        followSearch(created.id);
      }
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.search.start_error')));
    } finally {
      setBusy('');
    }
  };

  const startSearch = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    await executeSearch(query);
  };

  const cancelSearch = async (): Promise<void> => {
    if (!searchResult?.id || TERMINAL_SEARCH_STATES.has(searchResult.state)) return;
    setBusy('cancel');
    try {
      await cancelLiteratureSearch(searchResult.id);
      await refreshSearch(searchResult.id);
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.search.cancel_error')));
    } finally {
      setBusy('');
    }
  };

  const changePage = async (nextOffset: number): Promise<void> => {
    if (!searchResult?.id) return;
    const bounded = Math.max(0, nextOffset);
    resultOffsetRef.current = bounded;
    setResultOffset(bounded);
    await refreshSearch(searchResult.id, bounded, { reportError: true });
  };

  const rememberAi = (result: LiteratureAiResultView): void => {
    setAiProposal(result);
    setAiAudits((current) => [
      ...current,
      { operation: result.operation, ...result.audit },
    ].slice(-50));
  };

  const runAiQuery = async (): Promise<void> => {
    if (!query.trim()) {
      toast.error(t('literature.ai.enter_question'));
      return;
    }
    setBusy('ai');
    try {
      rememberAi(asAiResult(await runLiteratureAi({
        agent_id: aiAgentId,
        operation: 'query_strategy',
        payload: { framework: 'AUTO', languages: ['ca', 'es', 'en', 'fr'], question: query },
      })));
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.ai.error')));
    } finally {
      setBusy('');
    }
  };

  const runAiTranslation = async (sourceId: string): Promise<void> => {
    if (!query.trim()) return;
    setBusy(`translate:${sourceId}`);
    try {
      rememberAi(asAiResult(await runLiteratureAi({
        agent_id: aiAgentId,
        operation: 'translate_query',
        payload: { query, source_id: sourceId },
      })));
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.ai.error')));
    } finally {
      setBusy('');
    }
  };

  const changeAiAgent = async (agentId: string): Promise<void> => {
    setAiAgentId(agentId);
    try {
      await updateLiteratureConfiguration({ ai_agent_id: agentId });
      setConfiguration((current) => ({ ...current, ai_agent_id: agentId }));
    } catch {
      toast.error(t('literature.ai.agent_save_error'));
    }
  };

  const results = searchWorks(searchResult);

  const rerankResults = async (mode: "local" | "agent" = "local"): Promise<void> => {
    if (!results.length || !searchResult?.query) return;
    setBusy('rerank');
    try {
      const aiResult = asAiResult(await runLiteratureAi({
        operation: 'rerank',
        payload: { mode, query: searchResult.query, works: results },
        search_id: searchResult.id,
      }));
      const ranks = new Map(aiResult.result.ranking?.map((item) => [item.id, item]) ?? []);
      const auditEntry = { operation: aiResult.operation, ...aiResult.audit };
      setAiAudits((current) => [...current, auditEntry].slice(-50));
      setSearchResult((current) => current ? {
        ...current,
        ai_audits: [...(current.ai_audits ?? []), auditEntry].slice(-50),
        results: rankWorks(current.results ?? [], ranks),
      } : current);
      setRerankAudit(aiResult.audit);
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.ai.rerank_error')));
    } finally {
      setBusy('');
    }
  };

  const captureManualWork = async (event: SyntheticEvent<HTMLFormElement>): Promise<void> => {
    event.preventDefault();
    if (!manualValue.trim()) return;
    setBusy('manual');
    setError('');
    try {
      setManualWork(asWork(await captureLiteratureWork(manualValue.trim(), manualKind)));
    } catch (requestError) {
      setError(localizeIsbnLookupError(apiErrorDetail(requestError, t('literature.manual.error')), t));
    } finally {
      setBusy('');
    }
  };

  const importWorks = async (
    works: readonly LiteratureWorkView[],
    sendToNotebook = false,
    withoutPdf = false,
  ): Promise<void> => {
    if (!works.length) return;
    setBusy(sendToNotebook ? 'notebook' : 'import');
    try {
      if (sendToNotebook) {
        setError('');
        const { resourceIds, ranImport, preparePdfs } = await notebookResourceIds(works, searchResult?.id);
        let reportedFailure = false;
        const prepareSources = preparePdfs ? async () => {
          const failedPdfs = await preparePdfs();
          if (!reportedFailure && failedPdfs) {
            reportedFailure = true;
            toast.error(t('literature.result.notebook_pdf_partial', { count: failedPdfs }));
          }
        } : undefined;
        if (resourceIds.length) emitAppEvent('gnosi:create-notebook', { resourceIds, prepareSources });
        else setError(t('literature.import.error'));
        if (ranImport && searchResult?.id) void refreshSearch(searchResult.id);
        return;
      }
      const result = await importLiteratureWorks([...works]);
      toast.success(withoutPdf ? t('literature.result.pdf_reference_only') : t('literature.import.success', {
        existing: result.existing_count,
        imported: result.imported_count,
      }));
      const membership = [...result.imported, ...result.existing]
        .find((item) => item.work_id === manualWork?.id);
      if (membership) {
        setManualWork((current) => current ? {
          ...current,
          in_resources: true,
          resource_id: membership.resource_id,
        } : current);
        setPreview((current) => current?.id === membership.work_id ? {
          ...current,
          in_resources: true,
          resource_id: membership.resource_id,
        } : current);
      }
      if (searchResult?.id) await refreshSearch(searchResult.id);
    } catch (requestError) {
      setError(apiErrorDetail(requestError, t('literature.import.error')));
    } finally {
      setBusy('');
    }
  };

  const addSearchResult = async (work: LiteratureWorkView): Promise<void> => {
    const searchId = searchResult?.id;
    if (!searchId || !reportedPdfUrl(work)) {
      if (!work.in_resources) await importWorks([work], false, Boolean(searchId));
      return;
    }
    if (attachingPdf.current) return;
    attachingPdf.current = true;
    setAttachingPdfId(work.id);
    try {
      const result = await attachSavedLiteraturePdf(searchId, work);
      const membership = { in_resources: true, resource_id: result.id };
      setPreview((current) => current?.id === work.id ? { ...current, ...membership } : current);
      setSearchResult((current) => current?.results ? {
        ...current,
        results: current.results.map((item) => item.id === work.id ? { ...item, ...membership } : item),
      } : current);
      toast.success(t(result.alreadyAttached ? 'literature.result.pdf_already_attached' : 'literature.result.pdf_attached'));
    } catch (error) {
      if (error instanceof LiteraturePdfError && error.code === 'unavailable' && !work.in_resources) {
        await importWorks([work], false, true);
      } else {
        toast.error(error instanceof LiteraturePdfError
          ? t(`literature.result.pdf_error_${error.code}`)
          : t('literature.result.pdf_error'));
      }
    } finally {
      attachingPdf.current = false;
      setAttachingPdfId(undefined);
    }
  };

  const selectedWorks = useMemo(
    () => Array.from(selectedWorkMap.values()),
    [selectedWorkMap],
  );

  const clearSelection = (): void => {
    setSelectedIds(new Set());
    setSelectedWorkMap(new Map());
  };

  const toggleWork = useCallback((work: LiteratureWorkView, checked: boolean) => {
    setSelectedIds((current) => {
      const next = new Set(current);
      if (checked) next.add(work.id);
      else next.delete(work.id);
      return next;
    });
    setSelectedWorkMap((current) => {
      const next = new Map(current);
      if (checked) next.set(work.id, work);
      else next.delete(work.id);
      return next;
    });
  }, []);

  const openResourcesSettings = (): void => {
    writeStorage(CONFIGURE_PLUGIN_KEY, 'resources');
    emitAppEvent('open-settings', { pluginId: 'resources', tab: 'plugins' });
  };

  const selectBiomedicalSources = (): void => {
    const eligible = new Set(['pubmed', 'europe-pmc']);
    setSelectedSources(new Set(configuration.sources
      .filter((source) => eligible.has(source.id) && source.available && source.automated)
      .map((source) => source.id)));
  };

  const toggleSource = (sourceId: string, checked: boolean): void => {
    setSelectedSources((current) => {
      const next = new Set(current);
      if (checked) next.add(sourceId);
      else next.delete(sourceId);
      return next;
    });
  };

  return {
    actions: {
      addSearchResult,
      cancelSearch,
      clearSelection,
      captureManualWork,
      changeAiAgent,
      changePage,
      executeSearch,
      importWorks,
      loadSearchHistory,
      openResourcesSettings,
      openSearch,
      rerankResults,
      runAiQuery,
      runAiTranslation,
      startSearch,
      toggleSource,
      selectBiomedicalSources,
      toggleWork,
    },
    state: {
      aiAgentId,
      aiProposal,
      attachingPdfId,
      busy,
      configuration,
      error,
      filters,
      manualKind,
      manualValue,
      manualWork,
      preview,
      query,
      rerankAudit,
      resultOffset,
      results,
      searchHistory, historyStatus,
      searchResult,
      selectedIds,
      selectedSources,
      selectedWorks,
      showFilters,
      showHistory,
      sourceQueries,
      tab,
    },
    setters: {
      setAiAudits,
      setAiProposal,
      setFilters,
      setManualKind,
      setManualValue,
      setPreview,
      setQuery,
      setShowFilters,
      setShowHistory,
      setSourceQueries,
      setTab,
    },
  };
}

export type LiteratureSearchController = ReturnType<typeof useLiteratureSearch>;

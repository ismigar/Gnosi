import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { useTableRows } from './useTableRows';
import { usePaneVisibility } from '../../../shared/ui/PaneVisibility';
import { TableFormsButton } from '../../forms';
import { resolveSubitemsEnabled } from '../../../shared/records/model/subitems';
import { RecordSubitemProvider } from '../views/RecordSubitemProvider';
import { ExposedFilters } from '../views/ExposedFilters';
import { useExposedFilters } from '../../../shared/filtering/useExposedFilters';
import { VaultViewsHeader } from '../views/VaultViewsHeader';
import { VaultViewBody } from '../views/VaultViewBody';
import { VaultGraph } from '../views/VaultGraph';
import { readPage, readView, readViewDraft } from './readers';
import { prepareDashboardViewContext, VIEW_WRAPPERS } from './view-context';
import { applyDashboardJoins } from './joins';
import type { DashboardController } from './useDashboardController';
import { tableBodyCallbacks } from './table-callbacks';
import { searchesWholeTable } from '../../../shared/records/hooks/useViewSearch';
import { activeViewRecords } from '../views/vault-views-header/viewModel';
import { ViewSearchEmptyState } from '../views/ViewSearchScope';
interface Props {
  dashboard: DashboardController;
  tableId: string;
  mode: 'inline' | 'tab' | 'split';
}
export function TablePane({ dashboard: d, tableId, mode }: Props) {
  const table = d.registry.tables.find(candidate => candidate.id === tableId);
  const inline = mode === 'inline';
  const visible = usePaneVisibility();
  const split = mode === 'split';
  const views = d.getTableViews(tableId);
  // The catalog always supplies a virtual main view for an empty table.
  const first = views[0];
  const currentViewId = inline ? (d.activeViewId || 'default')
    : d.activeTableId === tableId ? (d.activeViewId || first?.id) : first?.id;
  const view = views.find(candidate => candidate.id === currentViewId) || first;
  const exposedFilters = useExposedFilters(view || {}, `${tableId}:${view?.id || ''}`);
  const wholeTable = searchesWholeTable(d.searchTerm, d.searchScope);
  const { current, pending, failed, displayTree, displayWhole } = useTableRows(d, tableId, view, exposedFilters.filterTree, wholeTable, visible);
  if (!view) return null;
  const notes = current?.rows ?? [];
  const templates = current?.templates ?? [];
  const createRecord = (templateId?: string | null) => d.handleAddNewNote(tableId, templateId ?? null, templates);
  const { mergedView, mergedSchema } = prepareDashboardViewContext(view, table, d.registry.tables);
  const searchView = { ...mergedView, enableSubitems: resolveSubitemsEnabled(view, views, tableId), filters: displayWhole ? [] : [displayTree], filterTree: displayWhole ? undefined : displayTree };
  const bodyNotes = displayWhole ? notes : applyDashboardJoins(notes, view.joins, current?.joined ?? [], d.resolvePageTableId);
  const results = activeViewRecords(bodyNotes, [searchView], view.id, d.searchTerm, d.searchScope);
  const noSearchResults = Boolean(d.searchTerm.trim()) && view.type !== 'graph' && view.type !== 'genogram'
    && results.length === 0;
  const selectTable = () => {
    if (!inline)
      d.setActiveTableId(tableId);
  };
  const editBodySchema = (section?: string) => {
    selectTable();
    if (section === 'filters' || section === 'sorts') {
      d.setViewToConfigure(view);
      d.setViewConfigTab(section);
      d.setIsViewConfigOpen(true);
    }
    else
      d.setIsSchemaModalOpen(true);
  };
  const createTemplate = () => {
    d.setPromptModal({
      isOpen: true, defaultTitle: d.t('common.new_template'), parentId: null,
      isDatabase: false, isDrawing: false, isView: false, isTemplate: true,
      inputValue: d.t('common.new_template'), isLoading: false
    });
  };
  const headerExtra = {
    onSetViewHidden: (target: unknown, hidden: boolean) => d.handleSetViewHidden(readViewDraft(target), hidden),
    ...(!inline && !split ? {} : { onConfigureFields: () => { selectTable(); d.setIsSchemaModalOpen(true); } }),
  };
  const bodyExtra = inline ? {
    onCreateTemplate: createTemplate,
    onDuplicateTemplate: d.handleDuplicateTemplate,
    onSetDefaultTemplate: (template: Parameters<typeof d.handleSetDefaultTemplate>[0]) => d.handleSetDefaultTemplate(template, templates),
  } : {};
  const body = noSearchResults ? <ViewSearchEmptyState scope={d.searchScope} onScopeChange={d.setSearchScope} />
  : view.type === 'graph' ? (<RecordSubitemProvider key={`subitems:${view.id}`}
    enabled={searchView.enableSubitems} records={bodyNotes} tableId={tableId}
    schema={mergedSchema} onSaved={() => d.fetchPagesByTable(tableId)}><VaultGraph
    tableId={tableId}
    view={searchView}
    searchTerm={d.searchTerm}
    isDarkMode={document.documentElement.classList.contains('dark')}
    onNodeClick={nodeId => { void d.loadPage(nodeId); }}
  /></RecordSubitemProvider>) : (<VaultViewBody
    {...bodyExtra}
    {...tableBodyCallbacks(d, tableId, view.id, split)}
    onCreateRecord={() => { void createRecord(); }}
    onUpdateView={value => d.handleUpdateView({ ...readViewDraft(value), filters: view.filters, filterTree: view.filterTree })}
    type={mergedView.type}
    functionalities={table?.functionalities}
    notes={bodyNotes}
    templates={templates}
    schema={mergedSchema}
    idToTitle={d.globalIndex}
    allNotes={d.pages}
    activeView={searchView}
    viewStateScope={JSON.stringify(['table', tableId, mode])}
    searchTerm={d.searchTerm}
    isEmbedded={split}
    actionRules={table?.action_rules}
    restoreRecordFocus={d.recordReturnFocus?.isArmed === true && d.recordReturnFocus.tableId === tableId
      && d.consumedRecordReturnFocus !== d.recordReturnFocus.requestId
      && (!d.recordReturnFocus.viewId || d.recordReturnFocus.viewId === (inline ? view.id : currentViewId)) ? d.recordReturnFocus : null}
    onEditSchema={editBodySchema}
  />);
  const wrapper = VIEW_WRAPPERS[view.type];
  const tableName = table?.title || table?.name || d.t('common.table');
  return <div className={inline ? 'flex-1 flex flex-col overflow-hidden min-w-0 bg-[var(--bg-primary)]'
    : split ? 'h-full flex flex-col bg-white border-l border-slate-200 shadow-xl overflow-hidden min-w-[350px]'
      : 'h-full flex flex-col bg-white'}>
    <VaultViewsHeader
      {...headerExtra}
      tableName={tableName}
      titleActions={<TableFormsButton tableId={tableId} tableName={tableName} />}
      recordCount={current?.total ?? 0}
      filteredRecords={results}
      notes={bodyNotes}
      referenceTableId={d.refTableId === tableId ? tableId : undefined}
      brainTableId={!pending && !failed && d.brainTableId === tableId ? tableId : undefined}
      onReferencesImported={() => Promise.all([d.fetchPages(), d.fetchGlobalIndex(), d.fetchPagesByTable(tableId)])}
      onCreateFromSource={() => { d.setCreateSourceTableId(tableId); }}
      views={views}
      activeViewId={currentViewId}
      onViewSelect={id => { selectTable(); d.setActiveViewId(id); }}
      onAddView={d.handleAddView}
      onEditView={target => { d.handleConfigureView(readViewDraft(target)); }}
      onDuplicateView={target => d.handleDuplicateView(readViewDraft(target))}
      onDeleteView={target => { d.handleDeleteView(readViewDraft(target)); }}
      onReorderViews={reordered => d.handleReorderViews(reordered.map(readView))}
      onRenameView={target => { d.handleRenameView(readViewDraft(target)); }}
      onEditSchema={section => {
        selectTable();
        if (section === 'schema')
          d.setIsSchemaModalOpen(true);
        else {
          d.setViewToConfigure(view);
          d.setIsViewConfigOpen(true);
          d.setViewConfigTab(section === 'filters' ? 'filters' : 'sort');
        }
      }}
      onCreateRecord={createRecord}
      onCreateTemplate={mode === 'tab' ? createTemplate : () => { d.handleAddView('template'); }}
      onEditTemplate={template => d.loadPage(template.id)}
      onDuplicateTemplate={template => d.handleDuplicateTemplate(readPage(template))}
      onSetDefaultTemplate={template => d.handleSetDefaultTemplate(readPage(template), templates)}
      onDeleteTemplate={template => { d.setTemplateToDelete(readPage(template)); }}
      searchTerm={d.searchTerm}
      searchScope={d.searchScope}
      setSearchScope={d.setSearchScope}
      setSearchTerm={d.setSearchTerm}
      templates={templates}
      {...(split ? { onClose: () => { d.setSplitTableIds(previous => previous.filter(id => id !== tableId)); } } : {})}
    />
    <ExposedFilters controls={exposedFilters} schema={mergedSchema} disabled={wholeTable} />
    {failed ? <div role="alert">{d.t('errors.load_view', 'Error loading the view')}
      <RefreshButton label={d.t('common.retry', 'Retry')} onClick={() => { void d.fetchPagesByTable(tableId); }} />
    </div> : pending && <LoadingIndicator>{d.t('views_header.loading_view', 'Loading view…')}</LoadingIndicator>}
    <div aria-busy={pending} inert={pending || failed} className={inline ? 'flex-1 overflow-hidden' : 'flex-1 overflow-hidden flex flex-col'}>
      {!current ? null : view.type === 'graph' ? inline ? <div className="h-full flex flex-col">{body}</div> : body
        : wrapper ? <div className={wrapper}>{body}</div> : body}
    </div>
  </div>;
}

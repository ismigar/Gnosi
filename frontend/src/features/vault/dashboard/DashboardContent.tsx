import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { Suspense, lazy, useRef } from 'react';
import { useCloseActiveSurface } from '../../../shared/platform/close-active-surface';
import { DocumentPanes } from './DocumentPanes';
import { InlineTablePane } from './InlineTablePane';
import { VaultDocumentTabs } from '../navigation/VaultDocumentTabs';
import { NewPageFocus } from '../editor/block-editor/NewPageFocus';
import { useApi } from '../../../shared/api/use-api';
import { getTableIdFromTab, reorderTabs } from './tab-model';
import { DashboardWelcome } from './DashboardWelcome';
import type { DashboardController } from './useDashboardController';

const VaultDrawings = lazy(() => import('../drawings/VaultDrawings'));
const VaultTrashView = lazy(() => import('../navigation/VaultTrashView').then(module => ({ default: module.VaultTrashView })));
const VaultTagsView = lazy(() => import('../navigation/VaultTagsView').then(module => ({ default: module.VaultTagsView })));
const TldrawEditor = lazy(() => import('../drawings/TldrawEditor'));

function ContentFallback({ label }: { readonly label: string }) {
  return <div className="flex-1 flex items-center justify-center text-sm text-[var(--text-secondary)]"><LoadingIndicator>{label}</LoadingIndicator></div>;
}
export function DashboardContent(dashboard: DashboardController) {
  const context = dashboard;
  const {
    activeTabId,
    activeTableId,
    fetchPages,
    fetchPagesByTable,
    handleOpenCreateDatabaseGroup,
    handleOpenCreatePrompt,
    handleOpenParallel,
    handleOpenTableAsTab,
    handleOpenTableParallel,
    handleTabClose,
    handleTabSelect,
    handleToggleSplit,
    loadPage,
    pages,
    paneContainerRef,
    quickOpenItems,
    registry,
    setActiveTabId,
    setTabs,
    setViewMode,
    splitTabIds,
    t,
    tabs,
    viewMode,
  } = context;
  const { role } = useApi();
  const canCreate = ['admin', 'owner', 'editor'].includes(role);
  const focusPage = useRef<string | null>(null);
  const creating = useRef(false);
  const active = tabs.find(tab => tab.id === activeTabId);
  const activePage = active && !active.isTable && !active.isDrawing && !active.isPdf && !active.kind
    ? active : undefined;
  const catalogPage = activePage && pages.find(page => page.id === activePage.id);
  const creationTable = activePage
    ? context.resolvePageTableId(activePage) ?? context.resolvePageTableId(catalogPage)
    : getTableIdFromTab(active) ?? activeTableId;
  useCloseActiveSurface(() => {
    if ((viewMode !== 'editor' && viewMode !== 'drawing') || !activeTabId) return false;
    handleTabClose(activeTabId);
    return true;
  }, (viewMode === 'editor' || viewMode === 'drawing') && Boolean(activeTabId));
  return (<div className="h-full bg-[var(--bg-primary)] flex flex-col min-w-0">
    {(viewMode === 'editor' || viewMode === 'drawing') && (<VaultDocumentTabs
      tabs={tabs}
      activeTabId={activeTabId}
      splitTabIds={splitTabIds}
      onTabSelect={handleTabSelect}
      onTabClose={handleTabClose}
      onCloseOthers={context.handleCloseOthers}
      onToggleSplit={handleToggleSplit}
      quickOpenItems={quickOpenItems}
      creation={canCreate ? {
        pages: activePage && !catalogPage && !creationTable ? [...pages, activePage] : pages,
        registry, currentId: activePage?.id ?? null, tableId: creationTable,
        create: async (title, destination) => {
          if (creating.current) throw new Error('Creation in progress');
          creating.current = true;
          try {
            const created = await context.createTabPage(title, destination);
            focusPage.current = created.id;
            await loadPage(created.id);
          } finally {
            creating.current = false;
          }
        },
      } : undefined}
      onQuickOpenItem={(item) => {
        if (item.type === 'table') {
          void handleOpenTableAsTab(item.id);
          return;
        }
        void loadPage(item.id);
      }}
      onQuickOpenParallel={(item) => {
        if (item.type === 'table') {
          handleOpenTableParallel(item.id);
          return;
        }
        if (item.type === 'page') {
          void handleOpenParallel(item.id);
        }
      }}
      onReorderTabs={(reordered) => { setTabs(reorderTabs(tabs, reordered)); }}
    />)}

    <div
      className="flex-1 flex overflow-hidden min-w-0"
      ref={paneContainerRef}
    >
      <NewPageFocus.Provider value={focusPage}><DocumentPanes dashboard={dashboard} /></NewPageFocus.Provider>
      <InlineTablePane dashboard={dashboard} />
      {viewMode === 'editor' && activeTabId ? null : viewMode === 'drawing' ? (<div className="flex-1 flex flex-col overflow-hidden min-w-0 bg-[var(--bg-primary)]">
        {activeTabId ? (<Suspense fallback={<div className="flex-1 flex items-center justify-center text-sm text-[var(--text-secondary)]"><LoadingIndicator>{t('editor.loading_drawing_editor')}</LoadingIndicator></div>}>
          <TldrawEditor
            key={activeTabId}
            drawingId={activeTabId}
            allNotes={pages}
            tables={registry.tables}
            title={tabs.find(t => t.id === activeTabId)?.title}
            onClose={() => {
              handleTabClose(activeTabId);
              setViewMode('editor');
            }}
            onSaveSuccess={() => { }}
            onOpenPage={(pageId) => { setViewMode('editor'); void loadPage(pageId); }}
          />
        </Suspense>) : (<Suspense fallback={<ContentFallback label={t('common.loading')} />}><VaultDrawings onDrawingSelect={(id, title) => {
          if (!tabs.find(t => t.id === id)) {
            setTabs(prev => [...prev, { id, title: title, isDrawing: true }]);
          }
          setActiveTabId(id);
        }} /></Suspense>)}
      </div>) : viewMode === 'trash' ? (<div className="flex-1 flex flex-col overflow-hidden min-w-0 bg-[var(--bg-primary)]">
        <Suspense fallback={<ContentFallback label={t('common.loading')} />}><VaultTrashView onAfterChange={() => {
          if (activeTableId)
            void fetchPagesByTable(activeTableId);
          else
            void fetchPages();
        }} /></Suspense>
      </div>) : viewMode === 'tags' ? (<Suspense fallback={<ContentFallback label={t('common.loading')} />}><VaultTagsView onPageSelect={(...args: Parameters<typeof loadPage>) => { void loadPage(...args); }} /></Suspense>) : viewMode === 'table' && activeTableId ? null : <DashboardWelcome
        t={t}
        onCreatePage={() => { handleOpenCreatePrompt(null, false); }}
        onCreateDatabase={handleOpenCreateDatabaseGroup}
      />}
    </div>
  </div>);
}

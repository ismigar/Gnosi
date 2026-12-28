import { useEffect, useEffectEvent, useMemo, useState } from 'react';
import { useVisits } from '../../../shared/routing/visits';
import { useApi } from '../../../shared/api/use-api';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { ConfirmModal } from '../../../shared/ui/dialogs/ConfirmModal';
import { createVaultDatabase } from '../../../shared/api/vaults';
import { deleteVaultDatabase } from '../../../shared/api/vaults';
import { deleteVaultTable } from '../../../shared/api/vaults';
import { renameVaultTable } from '../../../shared/api/vaults';
import { toast } from '../../../shared/notifications/toast';
import { VaultSidebar } from '../navigation/VaultSidebar';
import { getTableIdFromTab } from './tab-model';
import type { DashboardController } from './useDashboardController';
export function DashboardSidebar(dashboard: DashboardController) {
  const context = dashboard;
  const {
    activeTabId,
    activeTableId,
    favoritePages,
    fetchRegistry,
    handleCreateRecordForTable,
    handleDeletePage,
    handleDuplicatePage,
    handleMovePage,
    handleOpenCreateDatabaseGroup,
    handleOpenCreatePrompt,
    handleOpenDailyNote,
    handleOpenParallel,
    handleOpenTableAsTab,
    handleOpenTableParallel,
    handleRenamePage,
    handleTabClose,
    handleTableSelect,
    handleToggleFavorite,
    isPluginEnabled,
    isRegistryLoading,
    loadPage,
    pages,
    registry,
    setActiveTabId,
    setActiveTableId,
    setIsGlobalSearchOpen,
    setIsRecentOpen,
    setPromptModal,
    setSplitTableIds,
    setViewMode,
    sidebarViews,
    t,
    tabs,
    viewMode,
  } = context;
  const sidebarPages = useMemo(() => pages.map(page => ({ ...page,
    metadata: { ...page.metadata, favorite: context.bookmarkedPageIds.has(page.id) },
  })), [pages, context.bookmarkedPageIds]);
  const visits = useVisits();
  const { role } = useApi();
  const [tableDatabase, chooseDatabase] = useState<string | null>(null);
  const createTable = (databaseId: string) => {
    setPromptModal({
      isOpen: true, parentId: null, databaseId, defaultTitle: t('common.new_table'),
      isDatabase: true, isDrawing: false, isView: false, inputValue: t('common.new_table'), isLoading: false,
    });
  };
  const dispatch = useEffectEvent((id: string) => {
    const admin = role === 'admin' || role === 'owner';
    const editor = admin || role === 'editor';
    switch (id) {
      case 'nav-bookmarks': case 'nav-pages': case 'nav-boards': case 'nav-tables':
        emitAppEvent('gnosi:knowledge-sidebar', id); break;
      case 'view-sidebar': emitAppEvent('gnosi:knowledge-sidebar', 'toggle'); break;
      case 'act-search': setIsGlobalSearchOpen(true); break;
      case 'act-tags': if (isPluginEnabled('tags-page')) context.setIsTagsOpen(true); break;
      case 'act-workspaces': context.setIsWorkspacesOpen(true); break;
      case 'nav-recent': setIsRecentOpen(true); break;
      case 'nav-daily': if (isPluginEnabled('daily-notes')) void handleOpenDailyNote(); break;
      case 'nav-trash': if (admin) { setViewMode('trash'); setActiveTabId(null); } break;
      case 'nav-drawings': setViewMode('drawing'); setActiveTabId(null); break;
      case 'new-drawing': if (editor) handleOpenCreatePrompt(null, false, true); break;
      case 'new-board': if (editor) handleOpenCreatePrompt(null, false, false, true); break;
      case 'new-database': if (editor) handleOpenCreateDatabaseGroup(); break;
      case 'new-table': if (editor) chooseDatabase(''); break;
      case 'new-page': if (editor) handleOpenCreatePrompt(); break;
      case 'open-document': emitAppEvent('gnosi:quick-open-document'); break;
    }
  });
  const commands = visits?.commands;
  const ticket = visits?.ticket;
  useEffect(() => commands?.bindKnowledge(id => { dispatch(id); }, ticket), [commands, ticket]);
  const selected = registry.databases.find(database => database.id === tableDatabase) ?? registry.databases[0];
  return (<>
  {tableDatabase !== null && <ConfirmModal isOpen title={t('sidebar.new_table')} isDestructive={false}
    message={t('navigation.choose_database')} onClose={() => { chooseDatabase(null); }}
    confirmText={selected ? t('common.confirm') : t('sidebar.add_database')}
    onConfirm={() => {
      if (isRegistryLoading) return;
      chooseDatabase(null);
      if (selected) createTable(selected.id);
      else handleOpenCreateDatabaseGroup();
    }}>
    {isRegistryLoading ? t('common.loading') : selected && <select className="gnosi-input" value={selected.id}
      aria-label={t('navigation.choose_database')} onChange={event => { chooseDatabase(event.target.value); }}>
      {registry.databases.map(database => <option key={database.id} value={database.id}>{database.name}</option>)}
    </select>}
  </ConfirmModal>}
  <VaultSidebar
    pages={sidebarPages}
    activePageId={activeTabId}
    favoritePages={favoritePages}
    isRegistryLoading={isRegistryLoading}
    onPageSelect={loadPage}
    onOpenParallel={handleOpenParallel}
    onCreatePage={(parentId) => { handleOpenCreatePrompt(parentId, false); }}
    onCreateDashboardPage={(parentId) => { handleOpenCreatePrompt(parentId, false, false, true); }}
    onSearch={() => { setIsGlobalSearchOpen(true); }}
    onOpenRecent={() => { setIsRecentOpen(true); }}
    onOpenDaily={isPluginEnabled('daily-notes') ? handleOpenDailyNote : undefined}
    showTagsView={isPluginEnabled('tags-page')}
    onNavigate={(view: 'editor' | 'drawing' | 'tags' | 'trash') => {
      setViewMode(view);
      if (view !== 'editor')
        setActiveTabId(null);
    }}
    onDeletePage={handleDeletePage}
    onDuplicatePage={handleDuplicatePage}
    onRenamePage={handleRenamePage}
    onToggleFavorite={context.bookmarksReady ? handleToggleFavorite : undefined}
    onMovePage={handleMovePage}
    currentView={viewMode}
    databases={registry.databases}
    tables={registry.tables}
    views={sidebarViews}
    onTableSelect={(tableId, viewId?: string | null, fromHistory = false) => {
      return handleTableSelect(tableId, viewId || null, fromHistory);
    }}
    onOpenTable={handleOpenTableAsTab}
    onOpenTableParallel={handleOpenTableParallel}
    onRenameDatabase={async (dbId, newName) => {
      try {
        const db = registry.databases.find(d => d.id === dbId);
        if (db) {
          await createVaultDatabase({ ...db, name: newName });
          void fetchRegistry();
          toast.success(t('success.db_updated'));
        }
      }
      catch {
        toast.error(t('errors.rename_db'));
      }
    }}
    onDeleteDatabase={async (dbId) => {
      try {
        await deleteVaultDatabase(dbId);
        void fetchRegistry();
        if (activeTabId === dbId || activeTableId === dbId) {
          setActiveTabId(null);
          setActiveTableId(null);
          setViewMode('editor');
        }
        handleTabClose(dbId);
        toast.success(t('success.db_deleted'));
      }
      catch {
        toast.error(t('errors.delete_db'));
      }
    }}
    onRenameTable={async (tableId, newName) => {
      try {
        await renameVaultTable(tableId, { name: newName });
        void fetchRegistry();
        toast.success(t('success.table_updated'));
      }
      catch {
        toast.error(t('errors.rename_table'));
      }
    }}
    onDeleteTable={async (tableId) => {
      try {
        await deleteVaultTable(tableId);
        setSplitTableIds(prev => prev.filter(id => id !== tableId));
        void fetchRegistry();
        if (activeTableId === tableId) {
          setActiveTableId(null);
          setViewMode('editor');
        }
        const tableTab = tabs.find(tab => tab.isTable && getTableIdFromTab(tab) === tableId);
        if (tableTab) {
          handleTabClose(tableTab.id);
        }
        toast.success(t('success.table_deleted'));
      }
      catch {
        toast.error(t('errors.delete_table'));
      }
    }}
    onCreateDatabaseGroup={handleOpenCreateDatabaseGroup}
    onCreateTable={createTable}
    onCreateTableRecord={(tableId) => handleCreateRecordForTable(tableId)}
    onCreateDrawing={() => { handleOpenCreatePrompt(null, false, true); }}
  /></>);
}

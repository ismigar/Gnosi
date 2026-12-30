import { emitAppEvent } from '../../../shared/platform/app-events';
import { useCallback, useRef, useState } from 'react';
import { deleteVaultPage, refreshAfterPageDeletes, restoreVaultPage } from '../../../shared/api/vaults';
import { recordScope, runRecordBatch } from './recordBatch';
import { toast } from '../../../shared/notifications/toast';
import { knowledgeDocumentType } from '../../../shared/routing/vaultRouting';
import { vaultPath } from '../../../shared/routing/vaultRouting';
import { errorStatus } from './readers';
import { getTableIdFromTab } from './tab-model';
import type { Page } from './types';
import type { VaultViewPage } from '../../../shared/records/hooks/useVaultViewData';
import type { DashboardState } from './useDashboardState';
import type { useDataLoading } from './useDataLoading';
import type { useDocumentTabs } from './useDocumentTabs';
import type { useNavigationHistory } from './useNavigationHistory';
import type { useGlobalIndex } from './useGlobalIndex';
type Context = Pick<ReturnType<typeof useGlobalIndex>, 'fetchGlobalIndex'> & Pick<DashboardState, 'navigate' | 'nestedPath' | 'setPages' | 'setRedoStack' | 'setTableNotes' | 'setUndoStack' | 'setVisibleTableRecordsById' | 't' | 'tabs'> & Pick<ReturnType<typeof useDataLoading>, 'fetchPages' | 'fetchPagesByTable'> & Pick<ReturnType<typeof useDocumentTabs>, 'handleTabClose'> & Pick<ReturnType<typeof useNavigationHistory>, 'pushToHistory'>;
export function usePageDeletion(context: Context) {
    const { fetchGlobalIndex, fetchPages, fetchPagesByTable, handleTabClose, navigate, nestedPath, pushToHistory, setPages, setRedoStack, setTableNotes, setUndoStack, setVisibleTableRecordsById, t, tabs } = context;
    const handleDeletePage = useCallback(async (pageId: string, pageTitle?: VaultViewPage['title']) => {
        if (!pageId)
            return false;
        const id = pageId;
        const title = pageTitle || t('common.untitled', "Untitled");
        const removeFromState = () => {
            emitAppEvent('gnosi:page-deleted', { pageId: id });
            setPages(prev => prev.filter(page => page.id !== id));
            setTableNotes(prev => prev.filter(note => note.id !== id));
            setVisibleTableRecordsById(prev => {
                const next: Record<string, Page[]> = {};
                for (const [tableId, notes] of Object.entries(prev)) {
                    next[tableId] = notes.filter(n => n.id !== id);
                }
                return next;
            });
            handleTabClose(id);
            if (nestedPath && nestedPath.includes(id)) {
                // We return to the tab that `handleTabClose` has promoted (typically
                // the dashboard or parent table it had been opened from
                // the entry), instead of falling back to `/vault` (the "Hola" screen
                // empty) and leave the user without context.
                const remaining = tabs.filter(tab => tab.id !== id);
                const fallback = remaining[remaining.length - 1];
                if (fallback?.isDrawing) {
                    pushToHistory({ type: 'drawing', id: fallback.id });
                }
                else if (fallback?.isTable) {
                    const tableId = getTableIdFromTab(fallback);
                    if (tableId)
                        pushToHistory({ type: 'table', id: tableId });
                    else
                        void navigate(vaultPath('knowledge'));
                }
                else if (fallback) {
                    pushToHistory({
                        type: 'editor',
                        id: fallback.id,
                        resourceType: knowledgeDocumentType(fallback),
                    });
                }
                else {
                    void navigate(vaultPath('knowledge'));
                }
            }
        };
        const refreshAfterDelete = () => {
            void fetchGlobalIndex();
            void fetchPagesByTable(null);
            void fetchPages();
        };
        const restorePage = async () => {
            try {
                await restoreVaultPage(id);
                refreshAfterDelete();
                toast.success(t('success.page_restored'));
            }
            catch (err) {
                console.error('Error restoring the page:', err);
                toast.error(t('errors.restore_page'));
            }
        };
        try {
            await deleteVaultPage(id);
            removeFromState();
            refreshAfterDelete();
            toast((tObj) => (<span className="flex items-center gap-3">
                    <span className="truncate max-w-[16rem]">
                        "{title}" {t('vault.moved_to_trash')}
                    </span>
                    <button type="button" onClick={() => {
                    toast.dismiss(tObj.id);
                    void restorePage();
                }} className="px-2 py-0.5 rounded text-xs font-semibold bg-[var(--gnosi-action-bg)] text-white hover:opacity-90">
                        {t('common.undo', "Undo")}
                    </button>
                </span>), { duration: 8000 });
            return true;
        }
        catch (err) {
            // 404: it's no longer on disk; local cleanup and a ghost warning.
            if (errorStatus(err) === 404) {
                removeFromState();
                refreshAfterDelete();
                toast.success(t('success.page_deleted_ghost', "Page deleted (ghost cache entry)"));
            }
            else {
                console.error('Error moving the page to trash:', err);
                toast.error(t('errors.delete_page', "Error deleting page"));
            }
            return false;
        }
    }, [t, setPages, setTableNotes, setVisibleTableRecordsById, handleTabClose, nestedPath, tabs, pushToHistory, navigate, fetchGlobalIndex, fetchPagesByTable, fetchPages]);
    const scope = recordScope();
    const busy = useRef(false);
    const [pending, setPending] = useState<{ scope: string; ids: ReadonlySet<string> }>();
    const handleDeleteSelected = useCallback(async (selectedIds: ReadonlySet<string>) => {
        const ids = [...selectedIds].filter(Boolean);
        if (!ids.length || busy.current || scope !== recordScope()) return;
        busy.current = true;
        setPending({ scope, ids: new Set(ids) });
        const loading = toast.loading(`${t('vault.trashing_records')} (${String(ids.length)})`);
        const refreshAfter = (removed?: ReadonlySet<string>) => {
            void refreshAfterPageDeletes();
            void fetchGlobalIndex();
            void fetchPagesByTable(null, removed);
            void fetchPages();
        };
        try {
            const result = await runRecordBatch(ids, 'delete', scope);
            if (!result) return;
            const { succeeded, failed } = result;
            if (failed.length) {
                const reasons = failed.map(f => f.status || '?').join(', ');
                toast.error(t('vault.records_delete_failed', { count: failed.length, reasons }));
            }
            if (!succeeded.length) return;
            const deleted = new Set(succeeded);
            setPages(prev => prev.filter(p => !deleted.has(p.id)));
            setTableNotes(prev => prev.filter(p => !deleted.has(p.id)));
            setVisibleTableRecordsById(prev => Object.fromEntries(
                Object.entries(prev).map(([id, notes]) => [id, notes.filter(n => !deleted.has(n.id))]),
            ));
            for (const id of succeeded) handleTabClose(id);
            const operation = { type: 'delete' as const, ids: succeeded, scope };
            setUndoStack(prev => [...prev, operation]);
            setRedoStack([]);
            refreshAfter(deleted);
            const restore = async () => {
                const restored = await runRecordBatch(succeeded, 'restore', scope);
                if (!restored) return;
                if (restored.succeeded.length) {
                    setUndoStack(prev => prev.flatMap(entry => {
                        if (entry !== operation) return [entry];
                        return restored.failed.length ? [{ ...operation, ids: restored.failed.map(f => f.id) }] : [];
                    }));
                    refreshAfter();
                    toast.success(t('vault.records_restored', { count: restored.succeeded.length }));
                }
                if (restored.failed.length) {
                    const reasons = restored.failed.map(f => f.status || '?').join(', ');
                    toast.error(t('vault.records_restore_failed', { count: restored.failed.length, reasons }));
                }
            };
            toast((tObj) => (<span className="flex items-center gap-3">
                    <span>{t('vault.records_trashed', { count: succeeded.length })}</span>
                    <button type="button" onClick={() => {
                        toast.dismiss(tObj.id);
                        void restore();
                    }} className="px-2 py-0.5 rounded text-xs font-semibold bg-[var(--gnosi-action-bg)] text-white hover:opacity-90">
                        {t('common.undo')}
                    </button>
                </span>), { duration: 8000 });
        } finally {
            toast.dismiss(loading);
            setPending(undefined);
            busy.current = false;
        }
    }, [scope, setPages, setTableNotes, setVisibleTableRecordsById, fetchGlobalIndex, fetchPagesByTable, fetchPages, t, handleTabClose, setUndoStack, setRedoStack]);
    return { handleDeletePage, handleDeleteSelected, pendingDeleteIds: pending?.scope === scope ? pending.ids : undefined };
}

import { applyVaultTemplate, deleteVaultPage, apiErrorStatus, patchSectionConfig, patchPageMetadata, updateVaultView } from './api';
import { emitAppEvent } from './events';
import { toast } from '../../../../shared/notifications/toast';
import { decodeView, isRecord, metadata } from './decode';
import { reportEmbedError } from './diagnostics';
import type { EmbedInputs } from './inputs';
import type { EmbedDerived } from './useEmbedDerived';
import type { EmbedRecordActions } from './useEmbedRecordActions';
import type { EmbedTabActions } from './useEmbedTabActions';
import type { Column, EmbedRow } from './types';
import type { VaultViewPage } from '../../../../shared/records/hooks/useVaultViewData';
function decodeViewUpdate(value: unknown) {
    const source = isRecord(value) ? value : {};
    const view = decodeView(source);
    const sort = Array.isArray(source.sort) ? decodeView({ sorts: source.sort }).sorts : view.sort;
    return { ...view, sort, visibleProperties: Array.isArray(source.visibleProperties) ? source.visibleProperties.filter((key: unknown): key is string => typeof key === 'string') : undefined };
}
export function createBodyAdapters({ ctx, table, handleOpenConfig, templates, handleCreate, reload, pageId, view, activeViewId, columns, columnSpec, tableId, t, setView, setTableViews, setRawRecords, setTableRecords, tableViews, refetchTableViews }: EmbedInputs & EmbedDerived & EmbedRecordActions & EmbedTabActions & { reload: () => void ;}) {
    const onEditSchemaAdapter = (type?: string) => {
        if (type === 'filters' || type === 'sorts') handleOpenConfig();
        else if (ctx.onEditSchema && table) ctx.onEditSchema(table);
    };
    const onCreateRecordAdapter = (templateId?: string) => {
        const tpl = templates.find(t => t.id === templateId) || null;
        void handleCreate({}, tpl);
    };
    // We notify VaultDashboard of the deleted ids so it records them in the
    // its undo stack (the global Cmd+Z lives there). The soft-delete of the view
    // embedded one goes through the shared client and, without this signal, it wasn't undoable.
    const announceDeleted = (ids: readonly string[]) => {
        const clean = [...ids].filter(Boolean);
        if (!clean.length) return;
        emitAppEvent('gnosi:records-deleted', { ids: clean });
    };
    const onDeletePageAdapter = (id: string, title?: VaultViewPage['title']) => {
        if (!id) return;
        // The dashboard sends its notification only after a confirmed delete.
        // Never put a failed or already-absent single row into the undo stack.
        void Promise.resolve(ctx.onDeletePage?.(id, title))
            .then(moved => { if (moved === true) announceDeleted([id]); })
            .catch((error: unknown) => { reportEmbedError('deletePage failed', error); });
    };
    const onDeleteSelectedAdapter = (ids: Set<string>) => {
        const selected = [...ids];
        void Promise.allSettled(selected.map(id => deleteVaultPage(id)))
            .then((results) => {
                const moved: string[] = [];
                const failed: string[] = [];
                results.forEach((result, index) => {
                    const id = selected[index];
                    if (!id) return;
                    if (result.status === 'fulfilled') moved.push(id);
                    else if (apiErrorStatus(result.reason) === 404) {
                        // Already gone. Clear the stale row without registering
                        // an undo action for a deletion this request did not do.
                        emitAppEvent('gnosi:page-deleted', { pageId: id });
                    } else {
                        const status = apiErrorStatus(result.reason);
                        failed.push(typeof status === 'number' || typeof status === 'string' ? String(status) : '?');
                    }
                });
                announceDeleted(moved);
                if (failed.length) toast.error(t('vault.records_delete_failed', { count: failed.length, reasons: failed.join(', ') }));
                reload();
            });
    };
    const onApplyTemplateAdapter = async (ids: Set<string>, templateId: string) => {
        await applyVaultTemplate([...ids], templateId);
        reload();
    };
    const onUpdateViewAdapter = async (input: unknown) => {
        const nextView = decodeViewUpdate(input);
        const registryGroupBy = isRecord(input) ? input.group_by : undefined;
        if (!pageId) return;
        const sorts = Array.isArray(nextView.sort) ? nextView.sort : (nextView.sort ? [nextView.sort] : []);
        // Map updated string columns back to composite objects if the original view used them
        let newVisible: Column[] | undefined = nextView.visibleProperties;
        if (newVisible && Array.isArray(columns) && columns.some(c => typeof c === 'object')) {
            newVisible = nextView.visibleProperties?.map(k => columnSpec.find(c => c.fieldKey === k) || { tableId, fieldKey: k });
        } else if (!newVisible) {
            newVisible = columns;
        }

        // `columnWidths` is sent by VaultTable when resizing a column: without
        // persist it, the widths would revert on every reload (the
        // main view does save them via VaultDashboard).
        const isSection = !view ? false : (activeViewId === view.view_id);
        const registered = ctx.registry.views.some(v => v.id === activeViewId);
        if ((isSection && !registered) || !activeViewId) {
            // The active tab is the block's section → patch to the section.
            const next = await patchSectionConfig(pageId, view, {
                visible_properties: newVisible,
                ...(nextView.genogram ? { genogram: nextView.genogram } : {}),
                sorts,
                sort: sorts[0] || null,
                group_by: nextView.group_by ?? view?.group_by,
                ...(nextView.columnWidths ? { columnWidths: nextView.columnWidths } : {}),
            });
            setView(next);
            // Legacy sections are also represented by a synthetic tab. Update
            // that tab because it takes precedence over `view` when rendering.
            setTableViews(prev => prev.map(tab => tab.id === next.view_id ? {
                ...tab,
                visibleProperties: newVisible,
                sorts,
                sort: sorts[0] || null,
                ...(nextView.columnWidths ? { columnWidths: nextView.columnWidths } : {}),
                ...(nextView.genogram ? { genogram: nextView.genogram } : {}),
                group_by: next.group_by,
                groupBy: next.group_by,
            } : tab));
        } else {
            // Tab of a registry view → direct PUT to /api/vault/views.
            const current = tableViews.find(v => v.id === activeViewId) || {};
            try {
                await updateVaultView(activeViewId, {
                    ...current,
                    ...(nextView.genogram ? { genogram: nextView.genogram } : {}),
                    visibleProperties: newVisible,
                    sorts,
                    sort: sorts[0] || null,
                    ...(registryGroupBy !== undefined ? { group_by: registryGroupBy } : {}),
                    ...(nextView.columnWidths ? { columnWidths: nextView.columnWidths } : {}),
                });
                await refetchTableViews();
            } catch (e) { reportEmbedError('update view failed', e); if (nextView.genogram) throw e; }
        }
    };
    const onUpdateNoteAdapter = async (id: unknown, patch: unknown) => {
        if (typeof id !== 'string') return;
        const savedMetadata = metadata(isRecord(patch) && patch.metadata ? patch.metadata : patch);
        await patchPageMetadata(id, savedMetadata);
        // Show the committed change immediately; the background reload can be
        // delayed by section, table and join reads. Keep both search sources in sync.
        const applySaved = (records: EmbedRow[]) => records.map(record => record.id === id
            ? { ...record, metadata: { ...record.metadata, ...savedMetadata } } : record);
        setRawRecords(applySaved);
        setTableRecords(applySaved);
        reload();
    };
    return { onEditSchemaAdapter, onCreateRecordAdapter, onDeletePageAdapter, onDeleteSelectedAdapter, onApplyTemplateAdapter, onUpdateViewAdapter, onUpdateNoteAdapter };
}

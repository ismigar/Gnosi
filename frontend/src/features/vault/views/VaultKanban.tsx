import type { DragEvent } from 'react';
import { useCallback, useMemo, useState } from 'react';
import { Columns, Plus } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useLocaleSettings } from '../../../shared/i18n/useLocaleSettings';
import { useVaultSelection } from '../../../shared/records/hooks/useVaultSelection';
import { useVaultSelectionShortcuts } from '../../../shared/records/hooks/useVaultSelectionShortcuts';
import {
    useVaultViewData,
    type VaultViewConfig,
} from '../../../shared/records/hooks/useVaultViewData';
import { requireFilterNodes } from '../../../shared/filtering/filterContracts';
import { VaultBulkActionsBar, type BulkActionTemplate } from '../../../shared/record-views/VaultBulkActionsBar';
import { VaultViewToolbar } from '../../../shared/record-views/VaultViewToolbar';
import { getFieldType, getSchemaFieldNames, resolveViewFilters, resolveViewSorts } from '../../../shared/records/model/schemaUtils';
import { useTitlePreview } from '../../../shared/editor/useTitlePreview';
import { isMainView } from './viewConstants';
import { VaultKanbanCard } from './vault-kanban/VaultKanbanCard';
import { VaultKanbanColumn } from './vault-kanban/VaultKanbanColumn';
import {
    buildKanbanColumns,
    findKanbanMetadataKey,
    readKanbanCardValue,
    readKanbanGroupBy,
    readKanbanVisibleProperties,
    resolveKanbanDropValue,
    type KanbanCardField,
    type KanbanNote,
    type KanbanSchema,
    type KanbanView,
} from './vault-kanban/vaultKanbanModel';


const DRAGGABLE_GROUP_TYPES = new Set(['select', 'status', 'multi_select', 'relation', 'text', 'rich_text']);


interface KanbanUpdatePatch {
    readonly metadata: Record<string, string | string[]>;
}


export interface VaultKanbanProps {
    readonly allNotes?: readonly KanbanNote[];
    readonly activeView?: KanbanView;
    readonly idToTitle?: Readonly<Record<string, string>>;
    readonly isEmbedded?: boolean;
    readonly notes?: readonly KanbanNote[];
    readonly maxHeight?: number | string | null;
    readonly onApplyTemplate?: (selectedIds: Set<string>, templateId: string) => void;
    readonly onCreateRecord?: () => void;
    readonly onDeletePage?: (pageId: string, title: KanbanNote['title']) => void;
    readonly onDeleteSelected?: (selectedIds: Set<string>) => void;
    readonly onEditSchema?: (section: string) => void;
    readonly onNoteSelect?: (noteId: string) => void;
    readonly onOpenParallel?: (noteId: string) => void;
    readonly onUpdateNote?: (pageId: string, patch: KanbanUpdatePatch) => unknown;
    readonly schema?: KanbanSchema;
    readonly searchTerm?: string;
    readonly templates?: readonly BulkActionTemplate[];
}


interface DragPayload {
    readonly from: string;
    readonly id: string;
}


function parseDragPayload(value: string): DragPayload | null {
    try {
        const parsed: unknown = JSON.parse(value || 'null');
        if (!parsed || typeof parsed !== 'object') return null;
        return 'id' in parsed && typeof parsed.id === 'string'
            && 'from' in parsed && typeof parsed.from === 'string'
            ? { from: parsed.from, id: parsed.id }
            : null;
    } catch {
        return null;
    }
}


export function VaultKanban({
    activeView = {},
    allNotes = [],
    idToTitle = {},
    isEmbedded = false,
    notes = [],
    maxHeight = null,
    onApplyTemplate,
    onCreateRecord,
    onDeletePage,
    onDeleteSelected,
    onEditSchema,
    onNoteSelect,
    onOpenParallel,
    onUpdateNote,
    schema = {},
    searchTerm: externalSearchTerm,
    templates = [],
}: VaultKanbanProps) {
    const { t } = useTranslation();
    const localeSettings = useLocaleSettings();
    const titlePreview = useTitlePreview({ onOpenPage: onNoteSelect });
    const [internalSearchTerm, setInternalSearchTerm] = useState('');
    const [showSearch, setShowSearch] = useState(false);
    const [pendingMoves, setPendingMoves] = useState<ReadonlyMap<string, unknown>>(
        () => new Map(),
    );
    const [dragOverStatus, setDragOverStatus] = useState<string | null>(null);
    const searchTerm = externalSearchTerm ?? internalSearchTerm;
    const view = useMemo<VaultViewConfig>(() => ({
        filters: requireFilterNodes(resolveViewFilters(activeView)),
        search: searchTerm,
        sorts: resolveViewSorts(activeView, { direction: 'desc', field: 'last_modified' }),
    }), [activeView, searchTerm]);
    const { sortedPages } = useVaultViewData({ pages: notes, schema, searchTerm, view });
    const visibleNotes = sortedPages;
    const selection = useVaultSelection(visibleNotes);
    const groupBy = readKanbanGroupBy(activeView);
    const groupByType = getFieldType(schema, groupBy);
    const canDrag = Boolean(onUpdateNote) && DRAGGABLE_GROUP_TYPES.has(groupByType);
    const configuredProperties = readKanbanVisibleProperties(activeView.visibleProperties)
        ?? (isMainView(activeView) ? getSchemaFieldNames(schema) : getSchemaFieldNames(schema).slice(0, 3));
    const fields = configuredProperties
        .map((field): KanbanCardField => ({ field, type: getFieldType(schema, field) }))
        .filter(({ type }) => Boolean(type) && type !== 'title');
    const columns = useMemo(() => buildKanbanColumns(
        visibleNotes,
        schema,
        activeView,
        pendingMoves,
        groupByType === 'checkbox'
            ? { ...idToTitle, true: t('common.yes', 'Yes'), false: t('common.no', 'No') }
            : idToTitle,
        allNotes,
    ), [allNotes, activeView, idToTitle, pendingMoves, schema, visibleNotes, groupByType, t]);

    const handleBulkDelete = useCallback((): void => {
        if (selection.selectedIds.size === 0) return;
        if (onDeleteSelected) onDeleteSelected(new Set(selection.selectedIds));
        else if (onDeletePage) selection.selectedIds.forEach((id) => {
            const note = notes.find((candidate) => candidate.id === id);
            if (note) onDeletePage(id, note.title);
        });
        selection.clearSelection();
    }, [notes, onDeletePage, onDeleteSelected, selection]);

    useVaultSelectionShortcuts({
        clearSelection: selection.clearSelection,
        onDeleteSelected: handleBulkDelete,
        selectAll: () => { selection.selectAll(visibleNotes.map(({ id }) => id)); },
    });

    const handleDrop = useCallback(async (
        event: DragEvent<HTMLDivElement>,
        targetStatus: string,
    ): Promise<void> => {
        event.preventDefault();
        setDragOverStatus(null);
        if (!onUpdateNote || !canDrag) return;
        const payload = parseDragPayload(event.dataTransfer.getData('text/plain'));
        if (!payload || payload.from === targetStatus) return;
        const note = visibleNotes.find(({ id }) => id === payload.id);
        if (!note) return;
        const currentValue = pendingMoves.get(note.id)
            ?? readKanbanCardValue(note, groupBy).value;
        const nextValue = resolveKanbanDropValue(
            currentValue,
            payload.from,
            targetStatus,
        );
        const metadataKey = findKanbanMetadataKey(note, groupBy);
        setPendingMoves((previous) => new Map(previous).set(note.id, nextValue));
        try {
            await onUpdateNote(note.id, { metadata: { [metadataKey]: nextValue } });
        } catch {
            setPendingMoves((previous) => {
                const next = new Map(previous);
                next.delete(note.id);
                return next;
            });
        }
    }, [canDrag, groupBy, onUpdateNote, pendingMoves, setDragOverStatus, setPendingMoves, visibleNotes]);

    return <div className={`flex min-h-0 w-full flex-col overflow-hidden bg-[var(--bg-primary)] ${isEmbedded ? '' : 'h-full'}`}
        style={isEmbedded && maxHeight != null ? { maxHeight } : undefined}>
        {externalSearchTerm === undefined ? <div className="flex items-center justify-between gap-2">
            <VaultViewToolbar
                activeFiltersCount={resolveViewFilters(activeView).length}
                activeSortsCount={resolveViewSorts(activeView).length}
                onOpenFilters={() => { onEditSchema?.('filters'); }}
                onOpenSort={() => { onEditSchema?.('sorts'); }}
                searchTerm={searchTerm}
                setSearchTerm={setInternalSearchTerm}
                setShowSearch={setShowSearch}
                showSearch={showSearch}
            />
            {onCreateRecord ? <button
                className="btn-gnosi inline-flex items-center gap-1.5"
                onClick={onCreateRecord}
                type="button"
            >
                <Plus size={14} />
                {t('view.add_record', { defaultValue: 'Add record' })}
            </button> : null}
        </div> : null}
        {selection.selectedIds.size > 0 ? <VaultBulkActionsBar
            onApplyTemplate={onApplyTemplate ? (templateId) => {
                onApplyTemplate(new Set(selection.selectedIds), templateId);
                selection.clearSelection();
            } : null}
            onClearSelection={selection.clearSelection}
            onDeleteSelected={onDeleteSelected || onDeletePage ? handleBulkDelete : null}
            onSelectAll={() => { selection.selectAll(visibleNotes.map(({ id }) => id)); }}
            selectedIds={selection.selectedIds}
            templates={templates}
            totalCount={visibleNotes.length}
        /> : null}
        <div className={`custom-scrollbar min-h-0 min-w-0 flex-1 overflow-x-auto overflow-y-auto ${isEmbedded ? '' : 'px-4 pb-4 pt-vault-header-top md:px-6 md:pb-6'}`}>
            {!isEmbedded && externalSearchTerm === undefined ? <h1 className="sticky left-0 mb-6 flex items-center gap-3 text-2xl font-bold text-[var(--text-primary)]">
                <Columns className="text-[var(--gnosi-primary)]" size={24} />
                {typeof activeView.name === 'string'
                    ? activeView.name
                    : t('kanban.default_title', 'Kanban board')}
                <span className="ml-2 rounded-full bg-[var(--bg-tertiary)] px-2 py-0.5 text-sm font-normal text-[var(--text-tertiary)]">
                    {t('kanban.records_count', {
                        count: visibleNotes.length,
                        defaultValue: '{{count}} records',
                    })}
                </span>
            </h1> : null}
            <div className="flex min-w-max items-start gap-4 pb-8">
                {columns.map((column) => <VaultKanbanColumn
                    canDrag={canDrag}
                    column={column}
                    dragOverStatus={dragOverStatus}
                    emptyGroupLabel={t('kanban.no_status', 'No status')}
                    key={column.status}
                    noRecordsLabel={t('kanban.no_records', 'No records')}
                    onDragOverStatus={setDragOverStatus}
                    onDrop={(event, status) => { void handleDrop(event, status); }}
                    renderCards={() => column.notes.map((note) => <VaultKanbanCard
                        canDrag={canDrag}
                        fields={fields}
                        fromStatus={column.status}
                        idToTitle={idToTitle}
                        isSelected={selection.isSelected(note.id)}
                        key={note.id}
                        localeSettings={localeSettings}
                        note={note}
                        onDeletePage={onDeletePage}
                        onDragEnd={() => { setDragOverStatus(null); }}
                        onNoteSelect={onNoteSelect}
                        onOpenParallel={onOpenParallel}
                        onToggleSelect={selection.toggleSelect}
                        onUpdateNote={onUpdateNote}
                        schema={schema}
                        selectedCount={selection.selectedIds.size}
                        titlePreviewProps={titlePreview.getTitleProps(note.id)}
                        untitledLabel={t('common.untitled', 'Untitled')}
                    />)}
                />)}
            </div>
        </div>
        {titlePreview.preview}
    </div>;
}

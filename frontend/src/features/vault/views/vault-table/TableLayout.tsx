import './tableSelection.css';
import { useLayoutEffect } from 'react';
import { useTablePointerSelection } from './useTablePointerSelection';
import { TableFormulaBar } from './TableFormulaBar';
import { DndContext, closestCenter } from '@dnd-kit/core';
import { SortableContext, horizontalListSortingStrategy } from '@dnd-kit/sortable';
import { NotebookTabs } from 'lucide-react';
import { VaultBulkActionsBar } from '../../../../shared/record-views/VaultBulkActionsBar';
import { SelectionActionButton } from '../../../../shared/ui/actions/SelectionActionsBar';
import { FileDeleteDialog } from './FileDeleteDialog';
import { InfiniteLoadSentinel } from './InfiniteLoadSentinel';
import { TableActionDialogs } from './TableActionDialogs';
import { TableBody } from './TableBody';
import { TableFooter } from './TableFooter';
import { TableHeader } from './TableHeader';
import { TableMediaDialog } from './TableMediaDialog';
import type { TableController } from './useTableController';

export function TableLayout({ model }: { model: TableController; }) {
  const pointerSelection = useTablePointerSelection(model);
  // A lone title absorbs spare width instead of stretching the row controls.
  // Keep the saved title width as a minimum, including in narrow embeds.
  const titleOnly = !model.isListView && model.gridColumns.length === 1;
  const tableMinWidth = titleOnly
    ? `max(100%, calc(var(--vault-table-row-gutter-width) + ${String(model.columnWidths.title || 250)}px))`
    : '100%';
  const {
    maxHeight,
    isEmbedded,
    selectedIds,
    sortedNotes,
    selectAll,
    clearSelection,
    onDeleteSelected,
    onDeletePage,
    handleBulkDelete,
    templates,
    onApplyTemplate,
    handleApplyTemplate,
    onCreateNotebook,
    t,
    tableContainerRef,
    claimKeyboard,
    activeCell,
    isListView,
    columnDndSensors,
    handleColumnDragEnd,
    suppressNextHeaderClick,
    columnSortableIds,
    groupByField,
    visibleRowsCount,
    ROWS_BATCH_SIZE,
    handleLoadMoreRows,
    titlePreview,
  } = model;

  // A saved title width can consume the whole pane even on a large screen.
  // Measure the rendered header, so resizing a panel or any column can release
  // the title without changing the saved widths or the sticky row actions.
  useLayoutEffect(() => {
    const pane = tableContainerRef.current;
    const heading = pane?.querySelector<HTMLTableRowElement>('thead > tr');
    if (!pane || !heading || isListView) return;
    const cells = Array.from(heading.cells);
    const measure = () => {
      const [gutter, title, ...fields] = cells.map(cell => cell.getBoundingClientRect().width);
      if (gutter === undefined || title === undefined) return;
      pane.toggleAttribute('data-scroll-title', gutter + title + Math.max(0, ...fields) > pane.clientWidth + 1);
    };
    measure();
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(measure);
    observer.observe(pane);
    for (const cell of cells) observer.observe(cell);
    return () => {
      observer.disconnect();
      pane.removeAttribute('data-scroll-title');
    };
  }, [columnSortableIds, isListView, tableContainerRef]);

  return (
    <div contentEditable={false} className={`w-full ${maxHeight ? '' : 'h-full overflow-hidden'} ${isEmbedded ? '' : 'bg-[var(--bg-primary)]'}`}>
      <div className={`w-full ${maxHeight ? '' : 'h-full'} flex flex-col`}>
        {selectedIds.size > 0 && (
          <VaultBulkActionsBar
            selectedIds={selectedIds}
            totalCount={sortedNotes.length}
            onSelectAll={() => { selectAll(sortedNotes.map(n => n.id)); }}
            onClearSelection={clearSelection}
            onDeleteSelected={(onDeleteSelected || onDeletePage) ? handleBulkDelete : null}
            templates={templates}
            onApplyTemplate={onApplyTemplate ? handleApplyTemplate : null}
            extraActions={onCreateNotebook ? (
              <SelectionActionButton
                type="button"
                onClick={() => { onCreateNotebook(new Set(selectedIds)); }}
                title={t('notebooks.create_from_selection', 'Create notebook from selection')}
              >
                <NotebookTabs size={13} />
                {t('notebooks.create_action', 'Create notebook')}
              </SelectionActionButton>
            ) : null}
          />
        )}

        {!isListView && !isEmbedded && <TableFormulaBar model={model} />}

        {/* `maxHeight`: adaptive mode (embed). The scroller takes the height
                    of the content and only scrolls once it exceeds the maximum —
                    virtualization keeps working because max-height is a real
                    bound. Without `maxHeight` (full-screen table)
                    `flex-1` is used to fill the parent's height. */}
        <div
          ref={tableContainerRef}
          data-vault-table-scroll
          data-list-view={isListView}
          tabIndex={-1}
          onFocus={claimKeyboard}
          onKeyDown={event => {
            if (event.target !== event.currentTarget || model.activeCell || event.key !== 'Enter') return;
            const first = model.navRows[0];
            if (first) { event.preventDefault(); model.setActiveCell({ rowId: first.id, field: 'title' }); }
          }}
          {...pointerSelection}
          style={maxHeight ? { maxHeight } : undefined}
          className={`bg-[var(--bg-primary)] overflow-auto custom-scrollbar ${maxHeight ? '' : 'flex-1'} ${isEmbedded ? `${activeCell ? 'ring-1 ring-[var(--gnosi-primary)]/30' : ''} transition-all` : 'border-none shadow-none'} ${isListView ? 'border-none shadow-none' : ''}`}>

          {/* DndContext/SortableContext render no DOM: the table markup
                        stays valid. Only the header cells register as sortables;
                        the native HTML5 drag of the rows (application/gnosi-note)
                        is untouched because dnd-kit sensors only listen on the
                        header handles. */}
          <DndContext
            sensors={columnDndSensors}
            collisionDetection={closestCenter}
            onDragEnd={handleColumnDragEnd}
            onDragCancel={suppressNextHeaderClick}
          >
            <SortableContext items={columnSortableIds} strategy={horizontalListSortingStrategy}>
              <table className="text-left text-sm text-[var(--text-secondary)] whitespace-nowrap" style={{ tableLayout: 'fixed', width: isEmbedded || titleOnly ? '100%' : 'max-content', minWidth: tableMinWidth }}>
                {!isListView && (
                  <TableHeader model={model} />
                )}
                <TableBody model={model} />
                {!isListView && (
                  <TableFooter model={model} />
                )}
              </table>
            </SortableContext>
          </DndContext>

          {sortedNotes.length === 0 && (
            <div className="p-8 text-center text-[var(--text-tertiary)] bg-[var(--bg-primary)]">
              {t('table.no_notes')}
            </div>
          )}

          {!groupByField && sortedNotes.length > visibleRowsCount && (
            <InfiniteLoadSentinel
              visibleCount={visibleRowsCount}
              total={sortedNotes.length}
              batchSize={ROWS_BATCH_SIZE}
              onLoadMore={handleLoadMoreRows}
              label={t('table.showing_records', { count: visibleRowsCount, total: sortedNotes.length })}
            />
          )}
        </div>
      </div>

      <TableActionDialogs model={model} />            <TableMediaDialog model={model} />

      <FileDeleteDialog model={model} />

      {titlePreview.preview}
    </div>
  );
}

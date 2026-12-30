import { useCallback } from 'react';
import { clampIndex, isComputedType } from '../../properties/cellGridUtils';
import { getFieldType } from '../../../../shared/records/model/schemaUtils';
import { getMetaKey } from './metadata';
import type { TableInputs } from './tableInputs';
import type { useTableData } from './useTableData';
import type { useTableEntry } from './useTableEntry';
import type { useTableMedia } from './useTableMedia';
import type { useTableNavigation } from './useTableNavigation';
import type { useTableOptimistic } from './useTableOptimistic';
import type { useTableSelection } from './useTableSelection';
import type { useTableRows } from './useTableRows';
import type { useTableSave } from './useTableSave';
import type { useTableState } from './useTableState';

type Inputs = Pick<ReturnType<typeof useTableState>,
  'activeCellRef'
  | 'anchorCellRef'
  | 'visibleRowsCount'
  | 'setAnchorCell'
  | 'setActiveCell'
  | 'setSelectedColumn'
  | 'setVisibleRowsCount'
  | 'titlePreviewRef'
  | 'setEditInitial'
  | 'setEditingCell'
>
  & Pick<ReturnType<typeof useTableNavigation>,
    'navRowsRef'
    | 'gridColumnsRef'
    | 'navRowIndexByIdRef'
    | 'colIndexByKeyRef'
    | 'navRowIndexById'
    | 'colIndexByKey'
    | 'navRows'
  >
  & Pick<ReturnType<typeof useTableData>, 'sortedNotes'>
  & Pick<ReturnType<typeof useTableSelection>, 'clearSelection'>
  & Pick<ReturnType<typeof useTableEntry>, 'handleLoadMoreRows'>
  & Pick<ReturnType<typeof useTableRows>, 'rowVirtualizer' | 'tableContainerRef'>
  & Pick<ReturnType<typeof useTableOptimistic>, 'safeNotes'>
  & Pick<TableInputs, 'schema'>
  & Pick<ReturnType<typeof useTableMedia>, 'isImageField' | 'openMediaPicker'>
  & Pick<ReturnType<typeof useTableSave>, 'handleCellSave'>;

// Any mounted data row has the same column geometry, even when the target row
// is still virtualized. Measure the rendered widths, including the row actions.
function revealColumn(container: HTMLElement, index: number) {
  const title = container.querySelector<HTMLTableCellElement>('td[data-title-cell]');
  const gutter = title?.previousElementSibling;
  const target = title?.parentElement?.children[index + 1];
  if (!title || !gutter || !target) return;
  const pinned = getComputedStyle(title).position === 'sticky';
  if (pinned && index === 0) return;
  const left = (pinned ? title : gutter).getBoundingClientRect().right;
  const right = container.getBoundingClientRect().left + container.clientWidth;
  const bounds = target.getBoundingClientRect();
  if (bounds.left < left || bounds.width > right - left) container.scrollLeft += bounds.left - left;
  else if (bounds.right > right) container.scrollLeft += bounds.right - right;
}

export function useTableCursor({
  activeCellRef,
  anchorCellRef,
  navRowsRef,
  gridColumnsRef,
  navRowIndexByIdRef,
  colIndexByKeyRef,
  sortedNotes,
  visibleRowsCount,
  handleLoadMoreRows,
  rowVirtualizer,
  tableContainerRef,
  setAnchorCell,
  setActiveCell,
  setSelectedColumn,
  setVisibleRowsCount,
  clearSelection,
  safeNotes,
  titlePreviewRef,
  setEditInitial,
  setEditingCell,
  schema,
  isImageField,
  openMediaPicker,
  handleCellSave,
  navRowIndexById,
  colIndexByKey,
  navRows,
}: Inputs) {
  const selectColumn = useCallback((field: string) => {
    const first = sortedNotes[0];
    if (!first || !gridColumnsRef.current.some(column => column.key === field)) return;
    clearSelection(); setEditingCell(null); setEditInitial(null);
    setVisibleRowsCount(count => Math.max(count, sortedNotes.length));
    setActiveCell({ rowId: first.id, field }); setAnchorCell(null); setSelectedColumn(field);
    tableContainerRef.current?.focus({ preventScroll: true });
  }, [sortedNotes, gridColumnsRef, clearSelection, setEditingCell, setEditInitial, setVisibleRowsCount, setActiveCell, setAnchorCell, setSelectedColumn, tableContainerRef]);
  const moveCursor = useCallback((dRow: number, dCol: number, extend: boolean) => {
    const prev = activeCellRef.current;
    const currentAnchor = anchorCellRef.current;
    const rows = navRowsRef.current;
    const cols = gridColumnsRef.current;
    const rowIndex = navRowIndexByIdRef.current;
    const colIndex = colIndexByKeyRef.current;
    let rIdx = 0, cIdx = 0;
    if (prev && rowIndex.has(prev.rowId) && colIndex.has(prev.field)) {
      rIdx = rowIndex.get(prev.rowId) ?? 0;
      cIdx = colIndex.get(prev.field) ?? 0;
    }
    let nr = rIdx + dRow;
    if (nr > rows.length - 1 && sortedNotes.length > visibleRowsCount) handleLoadMoreRows();
    nr = clampIndex(nr, rows.length);
    const nc = clampIndex(cIdx + dCol, cols.length);
    const target = rows[nr];
    const col = cols[nc];
    if (!target || !col) return;
    if (nr !== rIdx) {
      rowVirtualizer.scrollToIndex(target.descriptorIndex, { align: 'auto' });
    }
    const container = tableContainerRef.current;
    if (container) revealColumn(container, nc);
    if (extend) { if (!currentAnchor && prev) setAnchorCell(prev); }
    else setAnchorCell(null);
    setActiveCell({ rowId: target.id, field: col.key });
    tableContainerRef.current?.focus({ preventScroll: true });
  }, [activeCellRef, anchorCellRef, navRowsRef, gridColumnsRef, navRowIndexByIdRef, colIndexByKeyRef, sortedNotes.length, visibleRowsCount, handleLoadMoreRows, tableContainerRef, setAnchorCell, setActiveCell, rowVirtualizer]);
  const beginEditActive = useCallback((initialChar: string | null = null) => {
    const cell = activeCellRef.current;
    if (!cell) return;
    const note = safeNotes.find(n => n.id === cell.rowId);
    if (!note) return;
    if (cell.field === 'title') {
      if (initialChar !== null) return; // a printable key must never replace a record title
      titlePreviewRef.current?.close(); // don't cover the input with the pop-up
      setEditInitial(null);
      setEditingCell({ rowId: note.id, field: 'title', originalMetaKey: 'title' });
      return;
    }
    const type = gridColumnsRef.current.find(column => column.key === cell.field)?.type ?? getFieldType(schema, cell.field);
    if (isComputedType(type)) return;
    const metaKey = getMetaKey(note, cell.field);
    if (type !== 'url' && isImageField(cell.field, type)) { openMediaPicker(note, cell.field, type); return; }
    if (type === 'checkbox') {
      const cur = note.metadata?.[metaKey];
      const checked = !!cur && cur !== 'false';
      void handleCellSave(note.id, cell.field, !checked, metaKey);
      return;
    }
    setEditInitial(initialChar);
    setEditingCell({ rowId: note.id, field: cell.field, originalMetaKey: metaKey });
  }, [gridColumnsRef, activeCellRef, safeNotes, schema, isImageField, setEditInitial, setEditingCell, titlePreviewRef, openMediaPicker, handleCellSave]);
  const advanceCursorAfterEdit = useCallback((rowId: string, field: string) => {
    const r = navRowIndexById.get(rowId);
    const c = colIndexByKey.get(field);
    if (r == null || c == null) return;
    const nr = clampIndex(r + 1, navRows.length);
    const target = navRows[nr];
    if (!target) return;
    setAnchorCell(null);
    setActiveCell({ rowId: target.id, field });
    tableContainerRef.current?.focus({ preventScroll: true });
    {
      rowVirtualizer.scrollToIndex(target.descriptorIndex, { align: 'auto' });
    }
  }, [tableContainerRef, navRowIndexById, colIndexByKey, navRows, setAnchorCell, setActiveCell, rowVirtualizer]);
  return { selectColumn, moveCursor, beginEditActive, advanceCursorAfterEdit };
}

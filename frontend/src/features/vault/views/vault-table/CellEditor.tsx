import { useLayoutEffect, useRef, type ReactNode } from 'react';
import { useCellEditorFocus } from './useCellEditorFocus';
import { AutoriaEditor, type AutoriaEditorHandle } from '../../properties/AutoriaField';
import { displayString, getTableFieldConfig } from './fieldConfig';
import { InlinePillsPicker } from './InlinePillsPicker';
import { InlineSelectPicker } from './InlineSelectPicker';
import { UrlFieldEditor } from '../../properties/UrlField';
import { VaultDateProperty as TableDateProperty } from '../../properties/VaultDateProperty';
import { normalizeRelationValues as normalizeTableRelations } from '../../properties/relationItemUtils';
import { tableText } from './cellValues';
import type { TableController } from './useTableController';

function CompositeCellEditor({ children, onExit }: { children: ReactNode; onExit: () => void }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const focusProps = useCellEditorFocus(containerRef, onExit);

  useLayoutEffect(() => {
    containerRef.current?.focus({ preventScroll: true });
  }, []);

  return <div ref={containerRef} tabIndex={-1} className="w-full outline-none" {...focusProps}
    onClick={(event) => { event.stopPropagation(); }}
    onDoubleClick={(event) => { event.stopPropagation(); }}>
    {children}
  </div>;
}

export function CellEditor({ model, value, type, noteId, field, originalMetaKey }: { model: TableController, value: unknown; type: string; noteId: string; field: string; originalMetaKey: string; }) {
  const {
    schema,
    handleCellSave,
    setEditingCell,
    getAvailableOptions,
    idToTitle,
    getOptionColorMap,
    onUpdateFieldOptions,
    updateFieldOptions,
    removeOptionEverywhere,
    getRelationContext,
    onNoteSelect,
    handleRelationUnlink,
    getAutoriaSuggestions,
    allNotes,
    safeNotes,
    projectPlanningSettings,
    projectPlanningEnabled,
    editInitial,
    advanceCursorAfterEdit,
    setEditInitial,
    handleKeyDown,
  } = model;
  const note = model.noteById.get(noteId);
  const finished = useRef(false);
  const authorEditorRef = useRef<AutoriaEditorHandle>(null);

  if (type === 'status' || type === 'select') {
    const options = getAvailableOptions(field, type);
    const isStrict = type === 'status' || Boolean(getTableFieldConfig(schema, field).catalog_ref);
    return (
      <InlineSelectPicker
        value={tableText(value || '')}
        options={options}
        idToTitle={idToTitle}
        optionColors={getOptionColorMap(field)}
        onSave={(val) => { void handleCellSave(noteId, field, val, originalMetaKey); }}
        onCreate={(!isStrict && onUpdateFieldOptions) ? (val) => {
          updateFieldOptions(field, [...options, val]);
          void handleCellSave(noteId, field, val, originalMetaKey);
        } : undefined}
        onDeleteOption={(!isStrict && onUpdateFieldOptions) ? (val) => { void removeOptionEverywhere(field, type, val); } : undefined}
      />
    );
  }

  if (type === 'multi_select' || type === 'relation') {
    let options;
    let displayMap = idToTitle;
    if (type === 'relation') {
      const { relatedNotes, displayMap: enriched } = getRelationContext(field, note);
      options = relatedNotes.map(n => n.id);
      displayMap = enriched;
    } else {
      options = getAvailableOptions(field, type);
    }
    const currentValues = normalizeTableRelations(value);
    const canManageOptions = type === 'multi_select' && Boolean(onUpdateFieldOptions)
      && !getTableFieldConfig(schema, field).catalog_ref;
    return (
      <InlinePillsPicker
        single={type === 'relation' && getTableFieldConfig(schema, field).source_sections === true}
        value={currentValues}
        options={options}
        idToTitle={displayMap}
        optionColors={type === 'multi_select' ? getOptionColorMap(field) : {}}
        onSave={(vals) => { void handleCellSave(noteId, field, vals, originalMetaKey); }}
        onCreate={canManageOptions ? (val) => { updateFieldOptions(field, [...options, val]); } : undefined}
        onDeleteOption={canManageOptions ? (val) => { void removeOptionEverywhere(field, 'multi_select', val); } : undefined}
        relationItems={type === 'relation'}
        onOpenRelation={type === 'relation' ? onNoteSelect : undefined}
        onRemoveRelation={type === 'relation'
          ? (relationId) => handleRelationUnlink(noteId, field, originalMetaKey, relationId, displayMap)
          : undefined}
      />
    );
  }

  const closeComposite = () => {
    setEditingCell(current => current?.rowId === noteId && current.field === field ? null : current);
  };

  if (type === 'url') return (
    <CompositeCellEditor onExit={closeComposite}>
      <UrlFieldEditor value={value} field={field} initialDraft={editInitial ?? ''} autoFocus onExit={closeComposite}
        onChange={urls => handleCellSave(noteId, field, urls, originalMetaKey, false, {}, true)} />
    </CompositeCellEditor>
  );

  if (type === 'autoria') {
    const current = Array.isArray(value) ? value : [];
    return (
      <CompositeCellEditor onExit={() => { authorEditorRef.current?.commit(); closeComposite(); }}>
        <AutoriaEditor
          ref={authorEditorRef}
          value={current}
          suggestions={getAutoriaSuggestions(field)}
          onSave={(authors) => { void handleCellSave(noteId, field, authors, originalMetaKey, false, {}, true); }}
        />
      </CompositeCellEditor>
    );
  }

  if (type === 'date' || type === 'datetime' || type === 'period') {
    return (
      <CompositeCellEditor onExit={closeComposite}>
        <TableDateProperty
          value={value || ''}
          rruleValue={tableText(note?.metadata?.[`${originalMetaKey}_rrule`] || '')}
          type={type}
          fieldConfig={getTableFieldConfig(schema, field)}
          fieldName={field}
          noteId={noteId}
          notes={(allNotes.length > 0) ? allNotes : safeNotes}
          idToTitle={idToTitle}
          planningSettings={projectPlanningSettings}
          planningEnabled={projectPlanningEnabled}
          onChange={(newVal) => { void handleCellSave(noteId, field, newVal, originalMetaKey, false, {}, true); }}
          onRruleChange={(newRrule) => { void handleCellSave(noteId, field, value || '', originalMetaKey, false, { [`${originalMetaKey}_rrule`]: newRrule }, true); }}
        />
      </CompositeCellEditor>
    );
  }

  if (type === 'number') {
    const saveNumber = (raw: string) => {
      if (finished.current) return;
      finished.current = true;
      const s = displayString(raw).trim();
      const n = s === '' ? '' : (Number.isFinite(Number(s)) ? Number(s) : s);
      void handleCellSave(noteId, field, n, originalMetaKey);
    };
    return (
      <input
        autoFocus
        type="text"
        inputMode="decimal"
        className="w-full px-1 py-0.5 text-sm border border-[var(--border-primary)] rounded focus:outline-none focus:ring-1 focus:ring-[var(--gnosi-primary)] bg-[var(--bg-primary)] text-[var(--text-primary)]"
        defaultValue={editInitial != null ? editInitial : tableText(value ?? '')}
        onBlur={(e) => { saveNumber(e.currentTarget.value); }}
        onKeyDown={(e) => {
          if (e.key === 'Enter') { e.preventDefault(); saveNumber(e.currentTarget.value); advanceCursorAfterEdit(noteId, field); return; }
          if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finished.current = true; setEditingCell(null); setEditInitial(null); return; }
          if (e.key === 'Tab') finished.current = true;
          handleKeyDown(e, noteId, field, originalMetaKey);
        }}
      />
    );
  }

  return (
    <input
      autoFocus
      className="w-full px-1 py-0.5 text-sm border border-[var(--border-primary)] rounded focus:outline-none focus:ring-1 focus:ring-[var(--gnosi-primary)] bg-[var(--bg-primary)] text-[var(--text-primary)]"
      defaultValue={editInitial != null ? editInitial : tableText(value || '')}
      onBlur={(e) => { if (!finished.current) { finished.current = true; void handleCellSave(noteId, field, e.currentTarget.value, originalMetaKey); } }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') { e.preventDefault(); finished.current = true; void handleCellSave(noteId, field, e.currentTarget.value, originalMetaKey); advanceCursorAfterEdit(noteId, field); return; }
        if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); finished.current = true; setEditingCell(null); setEditInitial(null); return; }
        if (e.key === 'Tab') finished.current = true;
        handleKeyDown(e, noteId, field, originalMetaKey);
      }}
    />
  );

}

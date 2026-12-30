import type { DragEvent, ReactNode } from 'react';

import { EMPTY_KANBAN_BUCKET, type KanbanColumnModel } from './vaultKanbanModel';


export interface VaultKanbanColumnProps {
    readonly canDrag: boolean;
    readonly column: KanbanColumnModel;
    readonly dragOverStatus: string | null;
    readonly emptyGroupLabel: string;
    readonly noRecordsLabel: string;
    readonly onDragOverStatus: (status: string | null) => void;
    readonly onDrop: (event: DragEvent<HTMLDivElement>, status: string) => void;
    readonly renderCards: () => ReactNode;
}


export function VaultKanbanColumn({
    canDrag,
    column,
    dragOverStatus,
    emptyGroupLabel,
    noRecordsLabel,
    onDragOverStatus,
    onDrop,
    renderCards,
}: VaultKanbanColumnProps) {
    const { color, label, notes, status } = column;
    return <div
        className={`flex w-80 flex-col rounded-xl p-2 transition-colors ${dragOverStatus === status ? 'bg-[var(--gnosi-primary)]/5 ring-2 ring-[var(--gnosi-primary)]/40' : 'bg-[var(--bg-secondary)]'}`}
        onDragLeave={canDrag ? (event) => {
            if (!event.currentTarget.contains(event.relatedTarget as Node)) {
                onDragOverStatus(dragOverStatus === status ? null : dragOverStatus);
            }
        } : undefined}
        onDragOver={canDrag ? (event) => {
            event.preventDefault();
            event.dataTransfer.dropEffect = 'move';
            if (dragOverStatus !== status) onDragOverStatus(status);
        } : undefined}
        onDrop={canDrag ? (event) => { onDrop(event, status); } : undefined}
    >
        <div className="mb-3 flex items-center justify-between gap-2 px-2 pt-1">
            <h3 className="inline-flex min-w-0 items-center gap-2 text-sm font-semibold text-[var(--text-primary)] [overflow-wrap:anywhere]">
                {color ? <span
                    className="h-2 w-2 shrink-0 rounded-full"
                    style={{ backgroundColor: color }}
                /> : null}
                {status === EMPTY_KANBAN_BUCKET ? emptyGroupLabel : label}
            </h3>
            <span className="text-xs tabular-nums text-[var(--text-secondary)]">
                {String(notes.length)}
            </span>
        </div>
        <div className="flex flex-col gap-3">
            {renderCards()}
            {notes.length === 0 ? <div className="py-8 text-center text-xs text-[var(--text-secondary)]">
                {noRecordsLabel}
            </div> : null}
        </div>
    </div>;
}

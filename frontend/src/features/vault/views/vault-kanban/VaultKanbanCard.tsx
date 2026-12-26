import { UrlFieldValue } from '../../properties/UrlField';
import { RecordSubitemAction } from '../../../../shared/record-views/RecordSubitemAction';
import { pageReferenceTitle } from '../../../../shared/records/pageReferenceTitle';
import { NumberValue } from '../../../../shared/records/NumberValue';
import type { ComponentProps, ReactNode } from 'react';
import { GalleryOpenButton } from '../GalleryCardPreview';
import { Calendar, CheckSquare, Clock, FileText } from 'lucide-react';

import type { LocaleFormatSettings } from '../../../../shared/i18n/useLocaleSettings';
import { formatDate, resolveFieldFormat } from '../../../../shared/records/model/formatUtils';
import { RelationItem } from '../../properties/RelationItem';
import { unlinkRelationFromRecord } from '../../properties/relationItemUtils';
import { getFieldConfig } from '../../../../shared/records/model/schemaUtils';
import type {
    KanbanCardField,
    KanbanMetadataValue,
    KanbanNote,
    KanbanSchema,
} from './vaultKanbanModel';
import { readKanbanCardValue } from './vaultKanbanModel';


interface KanbanUpdatePatch {
    readonly metadata: Record<string, string | string[]>;
}


function normalizeCardRelations(value: KanbanMetadataValue): string[] {
    if (Array.isArray(value)) return value.flatMap((item) => (
        typeof item === 'string'
        || typeof item === 'number'
        || typeof item === 'bigint'
        || typeof item === 'boolean'
            ? [String(item).trim()]
            : []
    )).filter(Boolean);
    if (
        typeof value === 'string'
        || typeof value === 'number'
        || typeof value === 'bigint'
        || typeof value === 'boolean'
    ) return String(value).split(',').map((item) => item.trim()).filter(Boolean);
    return [];
}


function stringifyCardValue(value: KanbanMetadataValue): string {
    if (value === undefined || value === null) return '';
    if (
        typeof value === 'string'
        || typeof value === 'number'
        || typeof value === 'bigint'
        || typeof value === 'boolean'
    ) return String(value);
    if (Array.isArray(value)) return value.map(stringifyCardValue).join(',');
    return Object.prototype.toString.call(value);
}


export interface VaultKanbanCardProps {
    readonly canDrag: boolean;
    readonly fields: readonly KanbanCardField[];
    readonly fromStatus: string;
    readonly idToTitle: Readonly<Record<string, string>>;
    readonly isSelected: boolean;
    readonly localeSettings: LocaleFormatSettings;
    readonly note: KanbanNote;
    readonly onDeletePage?: (pageId: string, title: KanbanNote['title']) => void;
    readonly onDragEnd: () => void;
    readonly onNoteSelect?: (noteId: string) => void;
    readonly onOpenParallel?: (noteId: string) => void;
    readonly onToggleSelect: (noteId: string, isShift?: boolean) => void;
    readonly onUpdateNote?: (pageId: string, patch: KanbanUpdatePatch) => unknown;
    readonly schema: KanbanSchema;
    readonly selectedCount: number;
    readonly titlePreviewProps: ComponentProps<'span'>;
    readonly untitledLabel: string;
}


function renderCardValue(
    value: KanbanMetadataValue,
    type: string,
    field: string,
    note: KanbanNote,
    metadataKey: string,
    props: Pick<
        VaultKanbanCardProps,
        'idToTitle' | 'localeSettings' | 'onNoteSelect' | 'onUpdateNote' | 'schema'
    >,
): ReactNode {
    const { idToTitle, localeSettings, onNoteSelect, onUpdateNote, schema } = props;
    if (type === 'checkbox') {
        return <CheckSquare
            className={value ? 'text-[var(--gnosi-primary)]' : 'text-[var(--text-tertiary)]'}
            size={13}
        />;
    }
    if (type === 'date') {
        const format = resolveFieldFormat(getFieldConfig(schema, field), localeSettings);
        return <span className="inline-flex items-center gap-1">
            <Calendar size={11} />
            {formatDate(stringifyCardValue(value), {
                dateFormat: format.dateFormat,
                locale: format.dateLocale,
                type: 'date',
            })}
        </span>;
    }
    if (['number', 'formula', 'rollup', 'virtual'].includes(type)) {
        const format = resolveFieldFormat(getFieldConfig(schema, field), localeSettings);
        return <span className="tabular-nums"><NumberValue value={value} format={format} /></span>;
    }
    if (type === 'status' || type === 'select') {
        return <span className="rounded border border-[var(--border-primary)] bg-[var(--bg-tertiary)] px-1.5 py-0.5 text-[var(--text-secondary)]">
            {stringifyCardValue(value)}
        </span>;
    }
    if (type === 'multi_select') {
        const items = normalizeCardRelations(value);
        return <span className="inline-flex flex-wrap gap-1">
            {items.slice(0, 4).map((item) => <span
                className="rounded bg-[var(--gnosi-primary)]/10 px-1.5 py-0.5 text-[var(--gnosi-primary)]"
                key={item}
            >
                {pageReferenceTitle(item, idToTitle)}
            </span>)}
            {items.length > 4 ? <span className="text-[var(--text-tertiary)]">
                +{String(items.length - 4)}
            </span> : null}
        </span>;
    }
    if (type === 'relation') {
        const relationValues = normalizeCardRelations(value);
        return <span className="inline-flex flex-wrap gap-1">
            {relationValues.map((relationId) => <RelationItem
                key={relationId}
                onOpen={onNoteSelect}
                onRemove={onUpdateNote ? async () => {
                    await unlinkRelationFromRecord({
                        field,
                        metadataKey,
                        onUpdate: (pageId, patch) => onUpdateNote(pageId, patch),
                        pageId: note.id,
                        relationId,
                        relationTitle: pageReferenceTitle(relationId, idToTitle),
                        value: relationValues,
                    });
                } : undefined}
                relationId={relationId}
                title={pageReferenceTitle(relationId, idToTitle)}
            />)}
        </span>;
    }
    if (type === 'url') return <UrlFieldValue value={value} field={field} />;
    return <span>{stringifyCardValue(value)}</span>;
}


export function VaultKanbanCard(props: VaultKanbanCardProps) {
    const {
        canDrag,
        fields,
        fromStatus,
        isSelected,
        note,
        onDeletePage,
        onDragEnd,
        onNoteSelect,
        onOpenParallel,
        onToggleSelect,
        selectedCount,
        titlePreviewProps,
        untitledLabel,
    } = props;
    return <div
        data-record-id={note.id}
        tabIndex={-1}
        className={`focus:outline-2 focus:outline-[var(--gnosi-primary)] group relative cursor-pointer rounded-xl border bg-[var(--bg-primary)] p-4 shadow-sm transition-all hover:shadow-md ${canDrag ? 'active:cursor-grabbing' : ''} ${isSelected ? 'border-[var(--gnosi-primary)] shadow-indigo-500/5 ring-2 ring-[var(--gnosi-primary)]/20' : 'border-[var(--border-primary)] hover:border-[var(--gnosi-primary)]/50'}`}
        draggable={canDrag}
        onClick={() => {
            if (selectedCount > 0) onToggleSelect(note.id, false);
        }}
        onDragEnd={canDrag ? onDragEnd : undefined}
        onDragStart={canDrag ? (event) => {
            event.dataTransfer.effectAllowed = 'move';
            event.dataTransfer.setData('text/plain', JSON.stringify({
                from: fromStatus,
                id: note.id,
            }));
        } : undefined}
    >
        <label
            className={`absolute left-2 top-2 z-10 cursor-pointer ${isSelected || selectedCount > 0 ? 'opacity-100' : 'opacity-0 group-hover:opacity-100'}`}
            onClick={(event) => { event.stopPropagation(); }}
        >
            <input
                checked={isSelected}
                className="h-4 w-4 cursor-pointer rounded border-[var(--border-primary)] bg-[var(--bg-primary)]/90 text-[var(--gnosi-primary)] shadow-sm focus:ring-[var(--gnosi-primary)]"
                onChange={() => { onToggleSelect(note.id, false); }}
                type="checkbox"
            />
        </label>
        <GalleryOpenButton
            pageId={note.id}
            onOpen={onNoteSelect}
            onOpenParallel={onOpenParallel}
            onDelete={onDeletePage ? () => { onDeletePage(note.id, note.title); } : undefined}
        />
        <h4 className="mb-2 flex items-start gap-2 pr-8 text-sm font-semibold leading-snug text-[var(--text-primary)] transition-colors group-hover:text-[var(--gnosi-primary)]">
            <FileText className="mt-0.5 shrink-0 text-[var(--text-tertiary)] group-hover:text-[var(--gnosi-primary)]/70" size={16} />
            <span className="min-w-0 flex-1" {...titlePreviewProps}>{note.title || untitledLabel}</span>
            <RecordSubitemAction recordId={note.id} />
        </h4>
        {fields.length > 0 ? <div className="mt-2 flex flex-col gap-1 text-[10px]">
            {fields.map(({ field, type }) => {
                const { metadataKey, value } = readKanbanCardValue(note, field);
                if (value === undefined || value === null || value === '') return null;
                return <div className="flex min-h-[16px] items-center gap-1.5 overflow-hidden" key={field}>
                    <span className="max-w-[45%] shrink-0 truncate font-medium uppercase tracking-wider text-[var(--text-tertiary)]">
                        {field}
                    </span>
                    <div className="min-w-0 flex-1 text-[var(--text-secondary)]">
                        {renderCardValue(value, type, field, note, metadataKey, props)}
                    </div>
                </div>;
            })}
        </div> : null}
        <div className="mt-2 flex items-center gap-1 border-t border-[var(--border-primary)]/50 pt-2 text-[10px] text-[var(--text-tertiary)]">
            <Clock size={12} />
            <span>{kanbanModifiedDate(note.last_modified)}</span>
        </div>
    </div>;
}


function kanbanModifiedDate(value: unknown): string {
    if (!value) return '';
    const date: unknown = Reflect.construct(Date, [value]);
    if (!(date instanceof Date)) throw new TypeError('Invalid Kanban date constructor result.');
    return date.toLocaleDateString();
}

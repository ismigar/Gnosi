import { Columns2, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useSortable } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';

import type { TabMenuTarget } from './TabMenu';
import type { DocumentTab } from './vaultDocumentTabsModel';


export interface SortableDocumentTabProps {
    readonly openMenu: (target: TabMenuTarget) => void;
    readonly canSplit: boolean;
    readonly compact?: boolean;
    readonly isActive: boolean;
    readonly isSplit: boolean;
    readonly onTabClose: (tabId: string) => void;
    readonly onTabSelect: (tabId: string) => void;
    readonly onToggleSplit: (tabId: string) => void;
    readonly tab: DocumentTab;
}


function tabClassName(isActive: boolean, isSplit: boolean, compact: boolean): string {
    const sizing = compact
        ? 'min-w-[104px] max-w-[188px] flex-1 basis-[156px] px-2.5 py-1 text-xs'
        : 'min-w-[108px] max-w-[192px] flex-1 basis-[168px] px-3 py-1.5 text-sm';
    const base = `group flex ${sizing} cursor-pointer select-none items-center gap-1.5 rounded-t-md border-b-2 font-medium transition-colors `;
    if (isActive) {
        return `${base}border-[var(--gnosi-blue)] bg-[var(--bg-primary)] text-[var(--sidebar-item-active-text)] shadow-sm`;
    }
    if (isSplit) return `${base}border-purple-400 bg-purple-50/10 text-purple-700 dark:text-purple-300`;
    return `${base}border-transparent text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)] hover:text-[var(--text-primary)]`;
}


export function SortableDocumentTab({
    openMenu,
    canSplit,
    compact = false,
    isActive,
    isSplit,
    onTabClose,
    onTabSelect,
    onToggleSplit,
    tab,
}: SortableDocumentTabProps) {
    const { t } = useTranslation();
    const {
        attributes,
        isDragging,
        listeners,
        setNodeRef,
        setActivatorNodeRef,
        transform,
        transition,
    } = useSortable({ id: tab.id });
    const title = tab.title || t('common.untitled', 'Untitled');
    return <div
        className={tabClassName(isActive, isSplit, compact)}
        onContextMenu={event => {
            event.preventDefault();
            event.stopPropagation();
            openMenu({ id: tab.id, x: event.clientX, y: event.clientY });
        }}
        ref={setNodeRef}
        style={{
            opacity: isDragging ? 0.5 : 1,
            transform: CSS.Transform.toString(transform),
            transition,
            zIndex: isDragging ? 100 : 1,
        }}
    >
        <button
            {...attributes}
            {...listeners}
            type="button"
            ref={setActivatorNodeRef}
            aria-current={isActive ? 'page' : undefined}
            className="min-h-6 min-w-6 flex-1 text-left"
            onClick={() => { onTabSelect(tab.id); }}
            title={title}
        >
            <span className="block truncate">{title}</span>
        </button>
        <div className="flex shrink-0 items-center">
            {!isActive && canSplit ? <button
                className={`inline-flex size-6 items-center justify-center rounded opacity-0 transition-opacity group-hover:opacity-100 group-focus-within:opacity-100 ${isSplit ? 'bg-purple-100/20 text-purple-600' : 'text-[var(--text-tertiary)] hover:bg-indigo-50/20 hover:text-indigo-600'}`}
                onClick={(event) => {
                    event.stopPropagation();
                    onToggleSplit(tab.id);
                }}
                title={isSplit
                    ? t('doc_tabs.remove_parallel', 'Remove from parallel view')
                    : t('sidebar.open_parallel', 'Open in parallel')}
                type="button"
            >
                <Columns2 size={14} />
            </button> : null}
            <button
                className="inline-flex size-6 items-center justify-center rounded text-[var(--text-tertiary)] transition-colors hover:bg-red-50/10 hover:text-red-500"
                onClick={(event) => {
                    event.stopPropagation();
                    onTabClose(tab.id);
                }}
                title={t('doc_tabs.close_tab', 'Close tab')}
                type="button"
            >
                <X size={14} />
            </button>
        </div>
    </div>;
}

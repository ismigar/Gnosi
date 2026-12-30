import {
    createElement,
    useCallback,
    useRef,
    useState,
    type CSSProperties,
} from 'react';
import { Lock, MoreHorizontal } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useSortable } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';

import { useModalKeyboard } from '../../../../shared/hooks/useModalKeyboard';
import { getViewIcon, isMainView } from '../viewConstants';
import type { HeaderView, ViewActionHandler } from './types';
import { useOutsidePointer } from './useOutsidePointer';
import { ViewActionMenu } from './ViewActionMenu';

interface SortableTabProps {
    readonly isActive: boolean;
    readonly single: boolean;
    readonly onAction: ViewActionHandler;
    readonly onSelect?: ((viewId: string) => unknown) | null;
    readonly tableViews: readonly HeaderView[];
    readonly view: HeaderView;
}

export function SortableTab({
    isActive,
    single,
    onAction,
    onSelect,
    tableViews,
    view,
}: SortableTabProps) {
    const { t } = useTranslation();
    const {
        attributes,
        isDragging,
        listeners,
        setNodeRef,
        transform,
        transition,
    } = useSortable({ id: view.id });
    const [showMenu, setShowMenu] = useState(false);
    const menuRef = useRef<HTMLDivElement>(null);
    const closeMenu = useCallback(() => {
        setShowMenu(false);
    }, []);
    useOutsidePointer(showMenu, menuRef, closeMenu);
    useModalKeyboard({ isOpen: showMenu, onClose: closeMenu });

    const style: CSSProperties = {
        opacity: isDragging ? 0.5 : 1,
        transform: CSS.Transform.toString(transform),
        transition,
        zIndex: isDragging ? 100 : 1,
    };
    const isPrimaryView = isMainView(view, tableViews);
    const title = view.displayTitle?.trim() || view.name || t('views_header.default_view_name', 'View');

    return (
        <div
            ref={setNodeRef}
            style={style}
            className={`relative flex min-w-0 items-center gap-1 border-b-2 px-1 text-[13px] transition-colors ${single ? 'flex-1 max-w-64' : 'w-[144px]'} ${isActive
                ? 'text-[var(--gnosi-link)] border-current font-semibold'
                : 'text-[var(--text-secondary)] border-transparent font-medium hover:text-[var(--text-primary)] hover:bg-[var(--bg-secondary)]'}`}
        >
            <button
                type="button"
                {...attributes}
                {...listeners}
                className="inline-flex size-[var(--control-height-touch)] touch-none shrink-0 cursor-grab items-center justify-center rounded hover:bg-[var(--bg-tertiary)] active:cursor-grabbing md:size-6"
                aria-label={`${t('views_header.drag_to_reorder', 'Drag to reorder')} · ${title}`}
                title={t('views_header.drag_to_reorder', 'Drag to reorder')}
            >
                {createElement(getViewIcon(view.type), { size: 13 })}
            </button>
            <button
                type="button"
                className="flex min-h-[var(--control-height-touch)] min-w-0 flex-1 items-center gap-1 text-left md:min-h-[var(--control-height-sm)]"
                aria-current={isActive ? 'page' : undefined}
                onClick={() => { onSelect?.(view.id); }}
            >
                <span className="truncate" title={title}>{title}</span>
                {isPrimaryView && (
                    <span
                        className="inline-flex shrink-0 items-center text-[var(--text-secondary)]"
                        title={t('views_header.main_view')}
                        aria-label={t('views_header.main_view')}
                    >
                        <Lock size={10} />
                    </span>
                )}
            </button>
            <button
                type="button"
                onClick={() => { setShowMenu((visible) => !visible); }}
                aria-label={`${t('views_header.more_actions', 'More actions')} · ${title}`}
                aria-haspopup="menu"
                aria-expanded={showMenu}
                className={`inline-flex size-[var(--control-height-touch)] shrink-0 items-center justify-center rounded hover:bg-[var(--bg-tertiary)] md:size-6 ${showMenu ? 'bg-[var(--bg-tertiary)]' : ''}`}
            >
                <MoreHorizontal size={13} />
            </button>
            {showMenu && (
                <ViewActionMenu
                    className="absolute top-full left-0 mt-1 w-44 bg-[var(--bg-primary)] border border-[var(--border-primary)] rounded-lg shadow-xl z-[var(--z-popover)] py-1 animate-in fade-in zoom-in-95 duration-100 font-normal"
                    role="menu"
                    isPrimaryView={isPrimaryView}
                    menuRef={menuRef}
                    onAction={onAction}
                    onClose={closeMenu}
                    view={view}
                />
            )}
        </div>
    );
}

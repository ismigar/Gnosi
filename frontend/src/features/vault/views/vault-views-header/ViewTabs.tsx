import {
    useCallback,
    useEffect,
    useRef,
    useState,
    type CSSProperties,
    type ReactNode,
} from 'react';
import { ChevronDown, LayoutGrid, Plus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import {
    closestCenter,
    DndContext,
    KeyboardSensor,
    PointerSensor,
    useSensor,
    useSensors,
    type DragEndEvent,
} from '@dnd-kit/core';
import {
    arrayMove,
    horizontalListSortingStrategy,
    SortableContext,
    sortableKeyboardCoordinates,
} from '@dnd-kit/sortable';

import { useModalKeyboard } from '../../../../shared/hooks/useModalKeyboard';
import {
    browserViewportSize,
    observeElementResize,
    subscribeWindowEvent,
} from '../../../../shared/platform/browser-events';
import { getViewPopoverLayout } from '../../../../shared/ui/previews/viewPopoverLayout';
import { isViewHidden } from '../viewConstants';
import { displayedTabViews } from './viewModel';
import { OverflowViewRow } from './OverflowViewRow';
import { SortableTab } from './SortableTab';
import type { HeaderView, ViewActionHandler } from './types';
import { ViewManagementDialog } from './ViewManagementDialog';

interface ViewTabsProps {
    readonly actions: ReactNode;
    readonly activeViewId?: string | null;
    readonly onAction: ViewActionHandler;
    readonly onAddView: (viewType: string) => unknown;
    readonly onReorderViews?: ((views: readonly HeaderView[]) => unknown) | null;
    readonly onViewSelect?: ((viewId: string) => unknown) | null;
    readonly tabViews: readonly HeaderView[];
    readonly views: readonly HeaderView[];
}

export function ViewTabs({
    actions,
    activeViewId,
    onAction,
    onAddView,
    onReorderViews,
    onViewSelect,
    tabViews,
    views,
}: ViewTabsProps) {
    const { t } = useTranslation();
    const containerRef = useRef<HTMLDivElement>(null);
    const addViewButtonRef = useRef<HTMLButtonElement>(null);
    const [visibleCount, setVisibleCount] = useState(views.length || 1);
    const [showOverflow, setShowOverflow] = useState(false);
    const [isAddingView, setIsAddingView] = useState(false);
    const [viewPopoverLayout, setViewPopoverLayout] = useState<CSSProperties | null>(null);
    const sensors = useSensors(
        useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
        useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
    );
    const closeOverflow = useCallback(() => {
        setShowOverflow(false);
    }, []);
    const closeManagement = useCallback(() => {
        setIsAddingView(false);
    }, []);
    useModalKeyboard({ isOpen: showOverflow, onClose: closeOverflow });
    useModalKeyboard({ isOpen: isAddingView, onClose: closeManagement });

    const updateViewPopoverLayout = useCallback(() => {
        const button = addViewButtonRef.current;
        if (!button) return;
        const viewport = browserViewportSize();
        setViewPopoverLayout(getViewPopoverLayout(
            button.getBoundingClientRect(),
            viewport.width,
            viewport.height,
        ));
    }, []);

    useEffect(() => {
        if (!isAddingView) return undefined;
        const unsubscribeResize = subscribeWindowEvent('resize', updateViewPopoverLayout);
        const unsubscribeScroll = subscribeWindowEvent('scroll', updateViewPopoverLayout, true);
        return () => {
            unsubscribeResize();
            unsubscribeScroll();
        };
    }, [isAddingView, updateViewPopoverLayout]);

    useEffect(() => {
        const container = containerRef.current;
        if (!container) return undefined;
        return observeElementResize(container, (entries) => {
            for (const entry of entries) {
                // Observe the actual tab strip. Search and creation controls may wrap
                // onto a separate line or resize while the pane width stays fixed.
                const tabWidth = 144 + 4; // tab and gap
                const controls = 2 * (44 + 4); // overflow and add, including touch targets
                const count = Math.max(1, Math.floor((entry.contentRect.width - controls) / tabWidth));
                setVisibleCount(count);
            }
        });
    }, []);

    const handleDragEnd = (event: DragEndEvent): void => {
        const { active, over } = event;
        if (!over || active.id === over.id) return;
        const oldIndex = tabViews.findIndex((view) => view.id === active.id);
        const newIndex = tabViews.findIndex((view) => view.id === over.id);
        const newTabOrder = arrayMove([...tabViews], oldIndex, newIndex);
        const hidden = views.filter((view) => isViewHidden(view, views));
        onReorderViews?.([...newTabOrder, ...hidden]);
    };
    const displayViews = displayedTabViews(tabViews, activeViewId, visibleCount);

    return (
        <div className="flex flex-wrap-reverse items-end justify-between gap-x-2 gap-y-1 px-2 md:px-4 min-w-0">
            <div className="flex items-center grow basis-[240px] min-w-0" ref={containerRef}>
                <DndContext
                    sensors={sensors}
                    collisionDetection={closestCenter}
                    onDragEnd={handleDragEnd}
                >
                    <div className="flex items-center gap-1 flex-1 relative min-w-0">
                        <SortableContext
                            items={displayViews.map((view) => view.id)}
                            strategy={horizontalListSortingStrategy}
                        >
                            {displayViews.slice(0, visibleCount).map((view) => (
                                <SortableTab
                                    key={view.id}
                                    view={view}
                                    single={visibleCount === 1}
                                    tableViews={views}
                                    isActive={activeViewId === view.id}
                                    onSelect={onViewSelect}
                                    onAction={onAction}
                                />
                            ))}
                        </SortableContext>
                        {tabViews.length > visibleCount && (
                            <div className="relative">
                                <button
                                    type="button"
                                    aria-label={t('views_header.more_views')}
                                    onClick={() => {
                                        setShowOverflow((visible) => !visible);
                                    }}
                                    aria-expanded={showOverflow}
                                    className={`vault-view-action min-w-10 shrink-0 gap-0.5 ${showOverflow
                                        ? 'bg-[var(--bg-tertiary)] text-[var(--gnosi-link)]'
                                        : 'text-[var(--text-tertiary)] hover:text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)]'}`}
                                    title={t('views_header.more_views')}
                                >
                                    <LayoutGrid size={15} aria-hidden="true" />
                                    <ChevronDown size={12} aria-hidden="true" />
                                </button>
                                {showOverflow && (
                                    <>
                                        <div
                                            className="fixed inset-0 z-40"
                                            onClick={closeOverflow}
                                        />
                                        <div className="absolute top-full right-0 mt-1 w-60 max-w-[calc(100vw-2rem)] bg-[var(--bg-primary)] border border-[var(--border-primary)] rounded-lg shadow-xl z-50 py-1 animate-in fade-in zoom-in-95 duration-100">
                                            <div className="px-3 py-1.5 text-[10px] font-semibold text-[var(--text-tertiary)] uppercase tracking-wider">
                                                {t('views_header.other_views')}
                                            </div>
                                            {displayViews.slice(visibleCount).map((view) => (
                                                <OverflowViewRow
                                                    key={view.id}
                                                    view={view}
                                                    tableViews={views}
                                                    isActive={activeViewId === view.id}
                                                    onSelect={onViewSelect}
                                                    onAction={onAction}
                                                    onCloseOverflow={closeOverflow}
                                                />
                                            ))}
                                        </div>
                                    </>
                                )}
                            </div>
                        )}
                        <button
                            ref={addViewButtonRef}
                            type="button"
                            onClick={() => {
                                if (isAddingView) {
                                    setIsAddingView(false);
                                    return;
                                }
                                updateViewPopoverLayout();
                                setIsAddingView(true);
                            }}
                            title={t('views_header.add_view')}
                            aria-label={t('views_header.add_view')}
                            aria-haspopup="dialog"
                            aria-expanded={isAddingView}
                            className="vault-view-action shrink-0"
                        >
                            <Plus size={16} />
                        </button>
                    </div>
                </DndContext>
            </div>
            <div className="ml-auto mb-1 flex max-w-full flex-wrap items-center justify-end gap-1 md:gap-2">
                {actions}
            </div>
            {isAddingView && viewPopoverLayout && (
                <ViewManagementDialog
                    activeViewId={activeViewId}
                    layout={viewPopoverLayout}
                    onAction={onAction}
                    onAddView={onAddView}
                    onClose={closeManagement}
                    onReorderViews={onReorderViews}
                    views={views}
                />
            )}
        </div>
    );
}

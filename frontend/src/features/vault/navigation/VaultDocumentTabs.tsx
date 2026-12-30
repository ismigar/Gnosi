import type { DragEndEvent } from '@dnd-kit/core';
import {
    DndContext,
    KeyboardSensor,
    PointerSensor,
    closestCenter,
    useSensor,
    useSensors,
} from '@dnd-kit/core';
import {
    SortableContext,
    arrayMove,
    horizontalListSortingStrategy,
    sortableKeyboardCoordinates,
    verticalListSortingStrategy,
} from '@dnd-kit/sortable';
import { Plus } from 'lucide-react';
import { useCallback, useContext, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { VaultShellTabSlotContext } from './vaultShellTabSlotContext';

import { subscribeAppEvent } from '../../../shared/platform/app-events';
import {
    observeElementResize,
    subscribeDocumentEvent,
    subscribeWindowEvent,
} from '../../../shared/platform/browser-events';
import { isDocumentTabShortcut, usesMacTabShortcuts } from '../../../shared/platform/document-tab-keys';
import { TabMenu, type TabMenuTarget } from './vault-document-tabs/TabMenu';
import { CompactDocumentTabs } from './vault-document-tabs/CompactDocumentTabs';
import type { PageCreation } from './vault-document-tabs/CreatePageForm';
import { QuickOpenPopover } from './vault-document-tabs/QuickOpenPopover';
import { SortableDocumentTab } from './vault-document-tabs/SortableDocumentTab';
import {
    calculateQuickOpenPosition,
    filterQuickOpenItems,
    isEditableDocumentTarget,
    tabIndexForShortcut,
    type DocumentTab,
    type QuickOpenItem,
    type QuickOpenPosition,
} from './vault-document-tabs/vaultDocumentTabsModel';


export interface VaultDocumentTabsProps {
    readonly activeTabId?: string | null;
    readonly creation?: PageCreation;
    readonly onQuickOpenItem?: (item: QuickOpenItem) => void;
    readonly onQuickOpenParallel?: (item: QuickOpenItem) => void;
    readonly onReorderTabs?: (tabs: DocumentTab[]) => void;
    readonly onCloseOthers?: (tabId: string) => void;
    readonly onTabClose: (tabId: string) => void;
    readonly onTabSelect: (tabId: string) => void;
    readonly onToggleSplit: (tabId: string) => void;
    readonly quickOpenItems?: readonly QuickOpenItem[];
    readonly splitTabIds?: readonly string[];
    readonly tabs?: readonly DocumentTab[];
}


function runtimeViewportWidth(): number {
    return typeof window === 'undefined' ? 0 : window.innerWidth;
}


export function VaultDocumentTabs({
    activeTabId,
    creation,
    onQuickOpenItem,
    onQuickOpenParallel,
    onReorderTabs,
    onCloseOthers,
    onTabClose,
    onTabSelect,
    onToggleSplit,
    quickOpenItems = [],
    splitTabIds = [],
    tabs = [],
}: VaultDocumentTabsProps) {
    const { t } = useTranslation();
    const slotContext = useContext(VaultShellTabSlotContext);
    const hasHeaderTabs = Boolean(slotContext) && (tabs.length > 1 || (tabs.length === 1 && Boolean(activeTabId)));
    useLayoutEffect(() => {
        if (!slotContext) return undefined;
        slotContext.setTabsInHeader(hasHeaderTabs);
        return () => { slotContext.setTabsInHeader(false); };
    }, [hasHeaderTabs, slotContext]);
    const [mode, setMode] = useState<'search' | 'create' | 'direct' | null>(null);
    const isQuickOpenVisible = mode !== null;
    const [menu, setMenu] = useState<TabMenuTarget | null>(null);
    const dismissMenu = useCallback(() => { setMenu(null); }, []);
    const [query, setQuery] = useState('');
    const [highlightedIndex, setHighlightedIndex] = useState(0);
    const [dropdownPosition, setDropdownPosition] = useState<QuickOpenPosition>(
        () => calculateQuickOpenPosition(null, runtimeViewportWidth()),
    );
    const quickOpenRef = useRef<HTMLDivElement | null>(null);
    const inputRef = useRef<HTMLInputElement | null>(null);
    const plusButtonRef = useRef<HTMLButtonElement | null>(null);
    const scrollRef = useRef<HTMLDivElement>(null);
    const [compactWidth, setCompactWidth] = useState(0);
    const slot = slotContext?.tabSlotEl;
    useLayoutEffect(() => {
        if (!hasHeaderTabs || !slot || typeof ResizeObserver === 'undefined') return undefined;
        // History buttons and the sidebar can change the space independently
        // of the viewport. Keep a touch target for the plus at every width.
        return observeElementResize(slot, ([entry]) => {
            const width = entry?.contentRect.width ?? 0;
            setCompactWidth(width < 176 ? width : 0);
        });
    }, [hasHeaderTabs, slot]);
    const useList = hasHeaderTabs && compactWidth > 0;
    useLayoutEffect(() => {
        const row = scrollRef.current;
        if (!row || row.scrollWidth <= row.clientWidth) return;
        row.querySelector('[aria-current="page"]')?.parentElement?.scrollIntoView({
            block: 'nearest', inline: 'nearest',
        });
    }, [activeTabId, slot, tabs.length, useList]);
    const splitSet = useMemo(() => new Set(splitTabIds), [splitTabIds]);
    const filteredItems = useMemo(
        () => filterQuickOpenItems(quickOpenItems, query),
        [query, quickOpenItems],
    );
    const sensors = useSensors(
        useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
        useSensor(KeyboardSensor, {
            coordinateGetter: sortableKeyboardCoordinates,
            // Enter selects the tab. Space starts keyboard reordering.
            keyboardCodes: { start: ['Space'], cancel: ['Escape'], end: ['Space', 'Enter', 'Tab'] },
        }),
    );
    const isMac = typeof navigator !== 'undefined' && /Mac|iPhone|iPad|iPod/u.test(
        navigator.userAgent,
    );
    const quickOpenShortcutLabel = isMac ? 'Cmd+T' : 'Ctrl+T';
    const tabJumpShortcutLabel = usesMacTabShortcuts() ? 'Cmd+1..9' : 'Ctrl+1..9';

    const closeQuickOpen = useCallback((): void => {
        setMode(null);
        setQuery('');
        setHighlightedIndex(0);
    }, []);
    const updateDropdownPosition = useCallback((): void => {
        setDropdownPosition(calculateQuickOpenPosition(
            plusButtonRef.current?.getBoundingClientRect() ?? null,
            runtimeViewportWidth(),
        ));
    }, []);
    const openQuickOpen = useCallback((): void => {
        updateDropdownPosition();
        setHighlightedIndex(0);
        setMode('search');
    }, [updateDropdownPosition]);

    useEffect(() => {
        if (!isQuickOpenVisible) return undefined;
        const handleDocumentClick = (event: MouseEvent): void => {
            if (
                event.target instanceof Node
                && quickOpenRef.current
                && !quickOpenRef.current.contains(event.target)
                && !plusButtonRef.current?.contains(event.target)
            ) closeQuickOpen();
        };
        return subscribeDocumentEvent('mousedown', handleDocumentClick);
    }, [closeQuickOpen, isQuickOpenVisible]);

    useEffect(() => {
        if (!isQuickOpenVisible) return undefined;
        const timer = window.setTimeout(() => { inputRef.current?.focus(); }, 0);
        const unsubscribeResize = subscribeWindowEvent('resize', updateDropdownPosition);
        const unsubscribeScroll = subscribeWindowEvent('scroll', updateDropdownPosition, true);
        return () => {
            window.clearTimeout(timer);
            unsubscribeResize();
            unsubscribeScroll();
        };
    }, [isQuickOpenVisible, updateDropdownPosition]);

    const canCreate = Boolean(creation);
    const openNewPage = useCallback((repeat = false) => {
        if (!canCreate || document.querySelector('[aria-modal="true"]:not([inert] *), dialog[open], [data-gnosi-modal-layer]:not([inert] *)')) return false;
        if (!repeat) {
            if (mode === 'direct' || mode === 'create') {
                inputRef.current?.focus();
            } else {
                dismissMenu();
                updateDropdownPosition();
                setMode('direct');
            }
        }
        return true;
    }, [canCreate, dismissMenu, mode, updateDropdownPosition]);
    useEffect(() => subscribeAppEvent('gnosi:new-page', () => { openNewPage(); }), [openNewPage]);
    useEffect(() => {
        const handleKeyDown = (event: KeyboardEvent): void => {
            if (event.defaultPrevented || event.isComposing) return;
            if (tabs.length > 1 && isDocumentTabShortcut(event)) {
                const index = tabIndexForShortcut(event.key, tabs.length);
                const tab = index === null ? undefined : tabs[index];
                if (tab && !document.querySelector('[aria-modal="true"]:not([inert] *), dialog[open], [data-gnosi-modal-layer]:not([inert] *)')) {
                    event.preventDefault();
                    event.stopPropagation();
                    dismissMenu();
                    closeQuickOpen();
                    onTabSelect(tab.id);
                    return;
                }
            }
            if (event.metaKey && !event.ctrlKey && !event.altKey && !event.shiftKey
                && event.key.toLowerCase() === 'n' && openNewPage(event.repeat)) {
                event.preventDefault();
                event.stopPropagation();
                return;
            }
            if (event.target instanceof Node && quickOpenRef.current?.contains(event.target)) return;
            if ((event.metaKey || event.ctrlKey) && !event.altKey && !event.shiftKey && event.key.toLowerCase() === 't') {
                if (document.querySelector('[aria-modal="true"]:not([inert] *), dialog[open], [data-gnosi-modal-layer]:not([inert] *)')) return;
                event.preventDefault();
                event.stopPropagation();
                openQuickOpen();
                return;
            }
            if (event.key === 'Escape' && !isEditableDocumentTarget(event.target)) closeQuickOpen();
        };
        return subscribeWindowEvent('keydown', handleKeyDown, true);
    }, [closeQuickOpen, dismissMenu, onTabSelect, openNewPage, openQuickOpen, tabs]);

    useEffect(() => subscribeAppEvent(
        'gnosi:quick-open-document',
        () => {
            if (document.querySelector('[aria-modal="true"]:not([inert] *), dialog[open], [data-gnosi-modal-layer]:not([inert] *)')) return;
            openQuickOpen();
            requestAnimationFrame(() => { inputRef.current?.focus(); });
        },
    ), [openQuickOpen]);

    const handleDragEnd = (event: DragEndEvent): void => {
        if (!event.over || event.active.id === event.over.id || !onReorderTabs) return;
        const oldIndex = tabs.findIndex(({ id }) => id === event.active.id);
        const newIndex = tabs.findIndex(({ id }) => id === event.over?.id);
        if (oldIndex < 0 || newIndex < 0) return;
        onReorderTabs(arrayMove([...tabs], oldIndex, newIndex));
    };

    const showTabs = hasHeaderTabs || (!slotContext && tabs.length !== 1);
    const tabItems = <DndContext
            collisionDetection={closestCenter}
            onDragEnd={handleDragEnd}
            sensors={sensors}
        >
            <SortableContext
                items={tabs.map(({ id }) => id)}
                strategy={useList ? verticalListSortingStrategy : horizontalListSortingStrategy}
            >
                {tabs.map((tab) => <SortableDocumentTab
                    openMenu={setMenu}
                    canSplit={!tab.isTable}
                    compact={hasHeaderTabs}
                    inList={useList}
                    isActive={tab.id === activeTabId}
                    isSplit={splitSet.has(tab.id)}
                    key={tab.id}
                    onTabClose={onTabClose}
                    onTabSelect={onTabSelect}
                    onToggleSplit={onToggleSplit}
                    tab={tab}
                />)}
            </SortableContext>
        </DndContext>;
    const stripContent = <div className={hasHeaderTabs
        ? 'vault-document-tabs vault-document-tabs--in-header relative flex flex-1 min-w-0 h-full items-end gap-1 pt-1 max-[769px]:items-center max-[769px]:gap-0 max-[769px]:pt-0'
        : `vault-document-tabs relative flex min-w-0 shrink-0 items-center gap-1 border-b border-[var(--border-primary)] bg-[var(--bg-secondary)] px-4 pb-0 pt-1 ${tabs.length <= 1 ? 'vault-document-tabs--single' : ''}`}>
        {showTabs && (useList ? <CompactDocumentTabs
            active={tabs.find(tab => tab.id === activeTabId)}
            count={tabs.length}
            onTabClose={onTabClose}
            showClose={compactWidth >= 132}
        >
            {tabItems}
        </CompactDocumentTabs> : <div
            ref={scrollRef}
            className="flex min-w-0 items-center gap-1 overflow-x-auto [scrollbar-width:none] max-[769px]:flex-1"
        >
            {tabItems}
        </div>)}
        <button
            className={`${!showTabs ? 'hidden' : 'ml-0.5 shrink-0 max-[769px]:ml-0'} flex ${hasHeaderTabs ? 'h-7 w-7 mb-0.5 max-[769px]:mb-0' : 'h-8 w-8'} items-center justify-center rounded text-[var(--text-secondary)] transition-colors hover:bg-[var(--bg-tertiary)] hover:text-[var(--gnosi-link)]`}
            aria-expanded={isQuickOpenVisible}
            onClick={() => {
                if (isQuickOpenVisible) closeQuickOpen();
                else openQuickOpen();
            }}
            ref={plusButtonRef}
            title={t('doc_tabs.new_tab_tooltip', {
                defaultValue: 'New tab or quick search ({{shortcut}}). Switch tab: {{tabShortcut}}',
                shortcut: quickOpenShortcutLabel,
                tabShortcut: tabJumpShortcutLabel,
            })}
            type="button"
        >
            <Plus size={15} />
        </button>
        {menu && tabs.length > 0 && tabs.some(tab => tab.id === menu.id)
            ? <TabMenu target={menu} dismiss={dismissMenu} close={onTabClose} closeOthers={onCloseOthers} />
            : null}
        {isQuickOpenVisible ? <QuickOpenPopover
            mode={mode}
            setMode={setMode}
            creation={creation}
            highlightedIndex={highlightedIndex}
            inputRef={inputRef}
            items={filteredItems}
            onClose={closeQuickOpen}
            onOpenItem={onQuickOpenItem}
            onOpenParallel={onQuickOpenParallel}
            onQueryChange={setQuery}
            position={dropdownPosition}
            query={query}
            rootRef={quickOpenRef}
            setHighlightedIndex={setHighlightedIndex}
        /> : null}
    </div>;

    if (hasHeaderTabs && slotContext?.tabSlotEl) {
        return createPortal(stripContent, slotContext.tabSlotEl);
    }
    if (slotContext && !hasHeaderTabs) {
        return isQuickOpenVisible ? <QuickOpenPopover
            mode={mode}
            setMode={setMode}
            creation={creation}
            highlightedIndex={highlightedIndex}
            inputRef={inputRef}
            items={filteredItems}
            onClose={closeQuickOpen}
            onOpenItem={onQuickOpenItem}
            onOpenParallel={onQuickOpenParallel}
            onQueryChange={setQuery}
            position={dropdownPosition}
            query={query}
            rootRef={quickOpenRef}
            setHighlightedIndex={setHighlightedIndex}
        /> : null;
    }
    return stripContent;
}

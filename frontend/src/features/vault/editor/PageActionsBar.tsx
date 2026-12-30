import { useProvideSurfaceCommands } from '../../../shared/commands/surfaceCommands';
import { Fragment, useEffect, useMemo, useRef, useState } from 'react';
import { createPanePortal as createPortal } from '../../../shared/ui/createPanePortal';
import { MoreHorizontal } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useMediaQuery } from '../../../shared/hooks/useMediaQuery';
import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';
import {
    buildPageActionItems,
    pageActionButtonClass,
    pageActionIconFill,
    partitionPageActions,
    type PageActionItem,
    type PageActionsConfig,
} from './page-actions-bar/pageActionsBarModel';


interface MenuPosition {
    readonly right: number;
    readonly top: number;
}


export interface PageActionsBarProps {
    readonly compactHeader?: boolean;
    readonly compactOverflowItems?: readonly PageActionItem[];
    readonly containerWidth?: number;
    readonly pageActions?: PageActionsConfig | null;
}


export function PageActionsBar({
    compactHeader = false,
    compactOverflowItems = [],
    containerWidth,
    pageActions,
}: PageActionsBarProps) {
    const { t } = useTranslation();
    const isCompact = useMediaQuery('(max-width: 768px)');
    const [overflowOpen, setOverflowOpen] = useState(false);
    const [menuPosition, setMenuPosition] = useState<MenuPosition | null>(null);
    const triggerRef = useRef<HTMLButtonElement | null>(null);
    const menuRef = useRef<HTMLDivElement | null>(null);
    const items = useMemo(() => buildPageActionItems(pageActions, t), [pageActions, t]);
    const menuItems = useMemo(() => items.flatMap(item =>
        item.onClick && !item.disabled && !item.danger ? [{
            id: item.key === 'comments' ? 'act-comments' : 'page:' + encodeURIComponent(item.key),
            title: item.label,
            run: item.onClick,
        }] : []), [items]);
    useProvideSurfaceCommands(menuItems);
    const { inline, overflow } = useMemo(() => partitionPageActions({
        compactHeader,
        compactOverflowItems,
        containerWidth,
        isCompact,
        items,
    }), [compactHeader, compactOverflowItems, containerWidth, isCompact, items]);

    useEffect(() => {
        if (!overflowOpen) return undefined;
        const handler = (event: MouseEvent): void => {
            const target = event.target;
            if (!(target instanceof Node)) return;
            if (
                menuRef.current && !menuRef.current.contains(target)
                && triggerRef.current && !triggerRef.current.contains(target)
            ) setOverflowOpen(false);
        };
        document.addEventListener('mousedown', handler);
        return () => { document.removeEventListener('mousedown', handler); };
    }, [overflowOpen]);

    useModalKeyboard({ isOpen: overflowOpen, onClose: () => { setOverflowOpen(false); }, trapFocus: true, containerRef: menuRef });

    if (!items.length && compactOverflowItems.length === 0) return null;
    const showOverflowMenu = overflowOpen && overflow.length > 0 && menuPosition;
    const toggleOverflow = (): void => {
        if (overflowOpen) {
            setOverflowOpen(false);
            return;
        }
        const rect = triggerRef.current?.getBoundingClientRect();
        if (rect) {
            setMenuPosition({
                right: Math.max(8, Math.min(window.innerWidth - rect.right, window.innerWidth - 280)),
                top: rect.bottom + 6 + Math.min(overflow.length * 40 + 10, window.innerHeight - 16) <= window.innerHeight - 8
                    ? rect.bottom + 6
                    : Math.max(8, rect.top - Math.min(overflow.length * 40 + 10, window.innerHeight - 16) - 6),
            });
        }
        setOverflowOpen(true);
    };

    return <div className="vault-page-actions flex shrink-0 items-center gap-0.5">
        {inline.map((item) => {
            const { Icon } = item;
            return <button
                disabled={item.disabled}
                aria-label={item.label}
                aria-pressed={item.active || undefined}
                className={pageActionButtonClass(item)}
                key={item.key}
                onClick={item.onClick}
                title={item.label}
                type="button"
            ><Icon fill={pageActionIconFill(item)} size={16} /></button>;
        })}

        {overflow.length > 0 ? <button
            aria-expanded={overflowOpen}
            aria-haspopup="menu"
            aria-label={t('shell.page_options', 'Page options')}
            className={`rounded-md p-1.5 transition-colors ${overflowOpen
                ? 'bg-[var(--bg-secondary)] text-[var(--text-primary)]'
                : 'text-[var(--text-tertiary)] hover:bg-[var(--bg-secondary)] hover:text-[var(--text-primary)]'}`}
            onClick={toggleOverflow}
            ref={triggerRef}
            title={t('shell.page_options', 'Page options')}
            type="button"
        ><MoreHorizontal size={16} /></button> : null}

        {showOverflowMenu ? createPortal(<div
            className="fixed z-[var(--z-popover)] w-[272px] max-w-[calc(100vw-16px)] animate-in rounded-lg border border-[var(--border-primary)] bg-[var(--bg-secondary)] py-1 shadow-xl duration-150 fade-in zoom-in-95"
            ref={menuRef}
            role="menu"
            aria-label={t('shell.page_options', 'Page options')}
            onKeyDown={event => {
                if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return;
                event.preventDefault();
                event.stopPropagation();
                const buttons = Array.from(menuRef.current?.querySelectorAll<HTMLButtonElement>('button:not(:disabled)') || []);
                if (!buttons.length) return;
                const index = buttons.indexOf(document.activeElement as HTMLButtonElement);
                const next = event.key === 'Home' ? 0 : event.key === 'End' ? buttons.length - 1
                    : (index + (event.key === 'ArrowDown' ? 1 : -1) + buttons.length) % buttons.length;
                buttons[next]?.focus();
            }}
            style={{ right: `${String(menuPosition.right)}px`, top: `${String(menuPosition.top)}px`, maxHeight: `calc(100vh - ${String(menuPosition.top + 8)}px)`, overflowY: 'auto' }}
        >
            {overflow.map((item, index) => {
                const { Icon } = item;
                return <Fragment key={item.key}>
                    {item.danger && index > 0
                        ? <div className="my-1 border-t border-[var(--border-primary)]" />
                        : null}
                    <button
                        disabled={item.disabled}
                        title={item.disabledReason}
                        className={`disabled:opacity-40 disabled:cursor-not-allowed flex w-full items-center gap-2 px-3 py-2 text-left text-sm transition-colors ${item.danger
                            ? 'text-red-700 dark:text-red-400 hover:bg-red-500/10'
                            : item.active
                                ? item.activeClassName
                                    || 'text-[var(--focus-outline-color)] hover:bg-[var(--gnosi-primary)]/10'
                                : 'text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)]'}`}
                        onClick={() => {
                            setOverflowOpen(false);
                            item.onClick?.();
                        }}
                        role={item.toggle ? 'menuitemcheckbox' : 'menuitem'}
                        aria-checked={item.toggle ? Boolean(item.active) : undefined}
                        type="button"
                    >
                        <Icon fill={pageActionIconFill(item)} size={14} />
                        <span>{item.label}</span>
                        {item.toggle ? <span className="ml-auto"><GnosiToggle display active={Boolean(item.active)} /></span> : null}
                    </button>
                </Fragment>;
            })}
        </div>, document.body) : null}
    </div>;
}


export default PageActionsBar;

import { ChevronDown, X } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { useModalKeyboard } from '../../../../shared/hooks/useModalKeyboard';
import {
    browserDocumentBody,
    browserViewportSize,
    subscribeDocumentEvent,
    subscribeWindowEvent,
} from '../../../../shared/platform/browser-events';
import { calculateQuickOpenPosition, type DocumentTab, type QuickOpenPosition } from './vaultDocumentTabsModel';

interface CompactDocumentTabsProps {
    readonly active?: DocumentTab;
    readonly children: ReactNode;
    readonly count: number;
    readonly onTabClose: (id: string) => void;
    readonly showClose: boolean;
}

/** Reuse the sortable tabs, including their split and close controls, in the narrow header. */
export function CompactDocumentTabs({ active, children, count, onTabClose, showClose }: CompactDocumentTabsProps) {
    const { t } = useTranslation();
    const [position, setPosition] = useState<QuickOpenPosition | null>(null);
    const trigger = useRef<HTMLButtonElement>(null);
    const panel = useRef<HTMLDivElement>(null);
    const close = () => { setPosition(null); };
    const label = t('doc_tabs.open_tabs', 'Open tabs');
    const title = active ? active.title || t('common.untitled', 'Untitled') : '';
    useModalKeyboard({ isOpen: Boolean(position), onClose: close, containerRef: panel, trapFocus: true });

    useEffect(() => {
        if (!position) return undefined;
        const detachPointer = subscribeDocumentEvent('pointerdown', event => {
            if (event.target instanceof Node && !panel.current?.contains(event.target)
                && !trigger.current?.contains(event.target)) setPosition(null);
        }, true);
        const detachResize = subscribeWindowEvent('resize', () => { setPosition(null); });
        return () => { detachPointer(); detachResize(); };
    }, [position]);

    return <div className="flex min-w-0 flex-1 items-center border-b-2 border-[var(--sidebar-item-active-text)]">
        <button ref={trigger} type="button" aria-expanded={Boolean(position)}
            aria-label={title ? `${label} · ${title}` : label} title={title || label}
            className="flex h-[var(--control-height-touch)] min-w-0 flex-1 items-center justify-center gap-1 text-[13px] font-medium text-[var(--sidebar-item-active-text)]"
            onClick={event => {
                setPosition(position ? null : calculateQuickOpenPosition(
                    event.currentTarget.getBoundingClientRect(), browserViewportSize().width,
                ));
            }}
        >
            {count}<ChevronDown size={12} aria-hidden="true" />
        </button>
        {showClose && active ? <button type="button" title={t('doc_tabs.close_tab', 'Close tab')}
            className="inline-flex size-[var(--control-height-touch)] shrink-0 items-center justify-center rounded text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)]"
            onClick={() => { onTabClose(active.id); }}
        >
            <X size={14} />
        </button> : null}
        {position && createPortal(<div ref={panel} role="group" aria-label={label}
            className="vault-document-tabs fixed z-[var(--z-popover)] overflow-y-auto rounded-lg border border-[var(--border-primary)] bg-[var(--bg-primary)] p-1 shadow-xl"
            style={{ ...position, maxHeight: `calc(100dvh - ${String(position.top + 8)}px)` }}
            onClickCapture={event => {
                if (event.target instanceof Element && event.target.closest('button')) close();
            }}
        >
            {children}
        </div>, browserDocumentBody())}
    </div>;
}

import { X, CopyX } from 'lucide-react';
import { useEffect, useRef } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { browserDocumentBody, browserViewportSize, subscribeWindowEvent } from '../../../../shared/platform/browser-events';
import { useMenuDismissal } from '../vault-sidebar/useMenuDismissal';

export interface TabMenuTarget { id: string; x: number; y: number }

const item = 'flex w-full items-center gap-2 px-3 py-1.5 text-left text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] focus:bg-[var(--bg-secondary)]';

export function TabMenu({ target, dismiss, close, closeOthers }: {
    target: TabMenuTarget;
    dismiss: () => void;
    close: (id: string) => void;
    closeOthers?: (id: string) => void;
}) {
    const { t } = useTranslation();
    const ref = useRef<HTMLDivElement>(null);
    useMenuDismissal(true, ref, dismiss);
    useEffect(() => {
        ref.current?.querySelector('button')?.focus();
        return subscribeWindowEvent('blur', dismiss);
    }, [dismiss]);
    const { width, height } = browserViewportSize();
    const run = (action: (id: string) => void) => {
        dismiss();
        action(target.id);
    };
    return createPortal(<div ref={ref}
        className="fixed z-[var(--z-popover)] w-64 max-w-[95vw] rounded-lg border border-[var(--border-primary)] bg-[var(--bg-primary)] py-1 shadow-xl"
        style={{ left: Math.max(0, Math.min(target.x, width - 264)), top: Math.max(0, Math.min(target.y, height - 92)) }}
    >
        <button type="button" className={item} onClick={() => { run(close); }}>
            <X size={14} />{t('doc_tabs.close_tab', 'Close tab')}
        </button>
        {closeOthers && <button type="button" className={item} onClick={() => { run(closeOthers); }}>
            <CopyX size={14} />{t('doc_tabs.close_others', 'Close other tabs')}
        </button>}
    </div>, browserDocumentBody());
}

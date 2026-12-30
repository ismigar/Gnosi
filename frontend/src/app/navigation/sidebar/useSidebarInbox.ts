import { useLayoutEffect } from 'react';
import { useMailInboxBadge } from '../../../features/mail';
import type { SidebarNavItem } from './appSidebarModel';
import type { SidebarCountSnapshot, SidebarCounts } from './sidebarCounts';
import { useStartupData } from './useStartupData';

export interface SidebarObserverProps {
    readonly items: readonly SidebarNavItem[];
    readonly scope: SidebarCountSnapshot['scope'];
    readonly onChange: (snapshot: SidebarCountSnapshot) => void;
}

// Observe enabled apps, including those behind the closed quick-access menu.
export function useSidebarInbox({ items, scope, onChange }: SidebarObserverProps, otherCounts?: SidebarCounts) {
    useStartupData(items, scope);
    const mail = useMailInboxBadge(items.some(item => item.to === '/mail'));
    useLayoutEffect(() => {
        onChange({ scope, counts: { ...otherCounts, '/mail': mail } });
    }, [mail, onChange, otherCounts, scope]);
}

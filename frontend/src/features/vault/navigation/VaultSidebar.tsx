import { useEffect, useEffectEvent } from 'react';
import { subscribeAppEvent } from '../../../shared/platform/app-events';
import { DashboardSection } from './vault-sidebar/DashboardSection';
import { DatabaseSection } from './vault-sidebar/DatabaseSection';
import { FavoritesSection } from './vault-sidebar/FavoritesSection';
import { RegistryDialogs } from './vault-sidebar/RegistryDialogs';
import { SidebarNavigation } from './vault-sidebar/SidebarNavigation';
import { WikiSection } from './vault-sidebar/WikiSection';
import type { VaultSidebarProps } from './vault-sidebar/types';
import { useSidebarController } from './vault-sidebar/useSidebarController';

export const VaultSidebar = (props: VaultSidebarProps) => {
    const { wikiViewportRef, ...view } = useSidebarController(props);
    const reveal = useEffectEvent((section: string) => {
        if (section === 'nav-bookmarks') view.setIsFavoritesExpanded(true);
        if (section === 'nav-boards') view.setIsDashboardExpanded(true);
        if (section === 'nav-tables') view.setIsDatabasesExpanded(true);
        if (section === 'nav-pages') view.setIsWorkspaceExpanded(true);
        wikiViewportRef.current?.querySelector('[data-section="' + section + '"]')?.scrollIntoView({ block: 'start' });
    });
    useEffect(() => subscribeAppEvent('gnosi:knowledge-sidebar', section => { reveal(section); }), []);
    return (
        <div ref={wikiViewportRef}
            onScroll={event => { if (view.wikiVirtualizationEnabled) view.setWikiScrollTop(event.currentTarget.scrollTop); }}
            className="vault-sidebar flex flex-col h-full select-none overflow-y-auto custom-scrollbar pb-8 bg-[var(--bg-primary)]">
            <SidebarNavigation view={view} />
            <div data-section="nav-bookmarks" className="shrink-0"><FavoritesSection view={view} /></div>
            <div data-section="nav-boards" className="shrink-0"><DashboardSection view={view} /></div>
            <div data-section="nav-tables" className="shrink-0"><DatabaseSection view={view} /></div>
            <div data-section="nav-pages" className="shrink-0"><WikiSection view={view} /></div>
            <RegistryDialogs view={view} />
        </div>
    );
};

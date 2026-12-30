import type { SidebarCounts } from './sidebarCounts';
import type { RefObject } from 'react';
import { NavLink } from 'react-router-dom';
import {
    Gauge,
    LogOut,
    PanelTopOpen,
    Settings,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { legacyBrowserPathToCanonical } from '../../../shared/routing/vaultRouting';
import { preloadApplicationRoute } from '../../routePreload';
import { HelpMenu } from './HelpMenu';
import { NotificationBellMenu } from './NotificationBellMenu';
import VaultMenu from '../../../features/vault-management/VaultMenu';
import {
    type SidebarNavItem,
} from './appSidebarModel';


function appBadge(pending: SidebarCounts, route: string) {
    const count = pending[route];
    if (!count || !Number.isSafeInteger(count) || count < 0) return null;
    return <span aria-hidden="true" className="app-sidebar__badge">{count > 999 ? '999+' : count}</span>;
}

interface SidebarRailProps {
    readonly pending: SidebarCounts;
    readonly items: readonly SidebarNavItem[];
    readonly onSelect: () => void;
    readonly onToggleQuickAccess: () => void;
    readonly quickAccessOpen: boolean;
    readonly quickAccessTriggerRef: RefObject<HTMLButtonElement | null>;
    readonly showQuickAccess: boolean;
}


export function SidebarRail({
    items, pending,
    onSelect,
    onToggleQuickAccess,
    quickAccessOpen,
    quickAccessTriggerRef,
    showQuickAccess,
}: SidebarRailProps) {
    const { t } = useTranslation();
    return <div
        className="app-sidebar__nav"
        aria-label={t('sidebar.pinned_applications', 'Pinned applications')}
    >
        {items.map(({ to, icon: Icon, labelKey, shortcut }) => {
            const count = pending[to];
            const label = t(labelKey);
            const description = count ? t('sidebar.notifications.unread_count', '{{count}} unread', { count }) : undefined;
            return <NavLink
                key={to}
                to={legacyBrowserPathToCanonical(to)}
                end={to === '/'}
                title={description ? label + ' · ' + description : label}
                aria-description={description}
                data-gnosi-tooltip-shortcut={shortcut || undefined}
                aria-label={label}
                onPointerEnter={() => { void preloadApplicationRoute(to); }}
                onFocus={() => { void preloadApplicationRoute(to); }}
                onTouchStart={() => { void preloadApplicationRoute(to); }}
                onClick={onSelect}
                className={({ isActive }) => (
                    `app-sidebar__item ${isActive ? 'app-sidebar__item--active' : ''}`
                )}
            >
                <Icon size={16} strokeWidth={1.5} />
                {appBadge(pending, to)}
            </NavLink>;
        })}
        {showQuickAccess ? <button
            ref={quickAccessTriggerRef}
            type="button"
            className="app-sidebar__item"
            title={t('sidebar.open_app_launcher', 'More applications')}
            aria-label={t('sidebar.open_app_launcher', 'More applications')}
            aria-haspopup="menu"
            aria-expanded={quickAccessOpen}
            onClick={onToggleQuickAccess}
        >
            <PanelTopOpen size={16} strokeWidth={1.5} />
        </button> : null}
    </div>;
}


interface SidebarFooterProps {
    readonly showDashboard: boolean;
    readonly isPersonal: boolean;
    readonly onLogout: () => Promise<void>;
    readonly onOpenSettings: () => void;
    readonly onPreloadSettings: () => void;
    readonly onSelect: () => void;
    readonly userLabel: string | null;
}


export function SidebarFooter({
    showDashboard,
    isPersonal,
    onLogout,
    onOpenSettings,
    onPreloadSettings,
    onSelect,
    userLabel,
}: SidebarFooterProps) {
    const { t } = useTranslation();
    const logoutLabel = userLabel ? t('sidebar.logout_tooltip_label', 'Sign out ({{user}})', { user: userLabel }) : null;
    return <div className="app-sidebar__footer">
        {isPersonal ? <VaultMenu /> : null}
        <NotificationBellMenu />
        <HelpMenu onSelect={onSelect} />
        {showDashboard && <NavLink
            to="/dashboard"
            title={t('sidebar.nav_dashboard')}
            aria-label={t('sidebar.nav_dashboard')}
            onPointerEnter={() => { void preloadApplicationRoute('/dashboard'); }}
            onFocus={() => { void preloadApplicationRoute('/dashboard'); }}
            onTouchStart={() => { void preloadApplicationRoute('/dashboard'); }}
            onClick={onSelect}
            className={({ isActive }) => (
                `app-sidebar__item ${isActive ? 'app-sidebar__item--active' : ''}`
            )}
        >
            <Gauge size={16} strokeWidth={1.5} />
        </NavLink>}
        <button
            className="app-sidebar__item"
            title={t('sidebar.nav_settings')}
            data-gnosi-tooltip-shortcut="Ctrl ,"
            aria-label={t('sidebar.nav_settings')}
            onClick={onOpenSettings}
            onPointerEnter={onPreloadSettings}
            onFocus={onPreloadSettings}
            onTouchStart={onPreloadSettings}
        >
            <Settings size={16} strokeWidth={1.5} />
        </button>
        {logoutLabel ? <button
            className="app-sidebar__item"
            title={logoutLabel}
            aria-label={logoutLabel}
            onClick={() => {
                void onLogout();
            }}
        >
            <LogOut size={16} strokeWidth={1.5} />
        </button> : null}
    </div>;
}


interface QuickAccessMenuProps {
    readonly pending: SidebarCounts;
    readonly items: readonly SidebarNavItem[];
    readonly navigationRef: RefObject<HTMLElement | null>;
    readonly onSelect: () => void;
}


export function QuickAccessMenu({ items, pending, navigationRef, onSelect }: QuickAccessMenuProps) {
    const { t } = useTranslation();
    return <nav
        ref={navigationRef}
        className="app-quick-access"
        data-gnosi-tooltip-placement="inline-end"
        role="menu"
        aria-label={t('sidebar.quick_access', 'Quick access')}
    >
        {items.map(({ to, icon: Icon, labelKey }) => {
            const count = pending[to];
            const label = t(labelKey);
            const description = count ? t('sidebar.notifications.unread_count', '{{count}} unread', { count }) : undefined;
            return <NavLink
                key={to}
                to={legacyBrowserPathToCanonical(to)}
                role="menuitem"
                title={description ? label + ' · ' + description : label}
                aria-description={description}
                aria-label={label}
                onPointerEnter={() => { void preloadApplicationRoute(to); }}
                onFocus={() => { void preloadApplicationRoute(to); }}
                onTouchStart={() => { void preloadApplicationRoute(to); }}
                onClick={onSelect}
                className={({ isActive }) => (
                    `app-sidebar__item ${isActive ? 'app-sidebar__item--active' : ''}`
                )}
            >
                <Icon size={16} strokeWidth={1.5} />
                {appBadge(pending, to)}
            </NavLink>;
        })}
    </nav>;
}

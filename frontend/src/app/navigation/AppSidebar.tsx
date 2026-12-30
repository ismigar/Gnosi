import { canUseCommand } from '../../shared/commands/navigationCatalog';
import { useApi } from '../../shared/api/use-api';
import { useVisits, type SettingsPlace } from '../../shared/routing/visits';
import { useRequestContext } from '../../shared/hooks/useRequestContext';
import type { SidebarCountSnapshot } from './sidebar/sidebarCounts';
import { hasOpenModal } from '../../shared/hooks/useModalKeyboard';
import { useCloseActiveSurface } from '../../shared/platform/close-active-surface';
import {
    lazy,
    Suspense,
    useEffect,
    useMemo,
    useRef,
    useState,
    type ComponentType,
} from 'react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { Menu, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { fetchSystemHealth } from '../../shared/api/system';
// The Settings modal drags in the BlockEditor (blocknote/tiptap) and other
// heavy views. By lazy-loading it we avoid these libraries
// entering the initial bundle just because the sidebar references the modal.
const loadGlobalSettingsModal = () => import('../../features/settings/GlobalSettingsModal')
    .then((module) => ({ default: module.GlobalSettingsModal }));
const GlobalSettingsModal = lazy(loadGlobalSettingsModal) as unknown as ComponentType<GlobalSettingsModalProps>;

// Show the navigation immediately while Mail and Reader load their counts.
const SidebarCountsObserver = lazy(() => import('./sidebar/SidebarCountsObserver'));

function preloadGlobalSettings(): void {
    // Download the editor on intent; mounting it still owns all data reads.
    void loadGlobalSettingsModal().catch(() => {});
}
import { WorkspaceSwitcher } from '../../features/workspaces/Navigation/WorkspaceSwitcher';
import {
    QuickAccessMenu,
    SidebarFooter,
    SidebarRail,
} from './sidebar/AppSidebarNavigation';
import {
    APP_SIDEBAR_ITEMS as navItems,
    type SidebarNavItem,
} from './sidebar/appSidebarModel';
import { useAuth } from '../../shared/auth/auth-context';
import { toast } from '../../shared/notifications/toast';
import { usePlugins } from '../../shared/plugins/usePlugins';
import { useMediaQuery } from '../../shared/hooks/useMediaQuery';
import { useModalKeyboard } from '../../shared/hooks/useModalKeyboard';
import {
    normalizeSidebarPreferences,
    orderSidebarItems,
    type SidebarPreferences,
} from './appSidebarNavigation';
import { legacyBrowserPathToCanonical } from '../../shared/routing/vaultRouting';
import {
    subscribeAppEvent,
    type OpenSettingsEventDetail,
} from '../../shared/platform/app-events';
import {
    subscribeDocumentEvent,
    subscribeWindowEvent,
} from '../../shared/platform/browser-events';


interface GlobalSettingsModalProps {
    readonly initialAiSection?: string;
    readonly initialAgentId: string | null;
    readonly initialPluginId: string | null;
    readonly initialTab: string;
    readonly isOpen: boolean;
    readonly onClose: (remember?: boolean) => void;
    readonly sidebarNavigation: {
        readonly items: readonly SidebarNavItem[];
        readonly onMovePinned: (route: string, target: string) => void;
        readonly onTogglePinned: (route: string) => void;
        readonly pinnedRoutes: readonly string[];
    };
}


const SIDEBAR_SETTINGS_ID = 'app-sidebar';

function getInitialSettingsRequest(): { readonly open: boolean; readonly tab: string } {
    const params = new URLSearchParams(window.location.search);
    return {
        open: params.has('auth'),
        tab: params.get('tab') || 'general',
    };
}

function readSidebarPreferences(value: unknown): SidebarPreferences | null {
    return typeof value === 'object' && value !== null && 'pinnedRoutes' in value && Array.isArray(value.pinnedRoutes)
        ? { pinnedRoutes: value.pinnedRoutes } : null;
}


export function AppSidebar() {
    const initialSettingsRequest = getInitialSettingsRequest();
    const [mobileOpen, setMobileOpen] = useState(false);
    const [settingsOpen, setSettingsOpen] = useState(initialSettingsRequest.open);
    const [settingsTab, setSettingsTab] = useState(initialSettingsRequest.tab);
    const [settingsPluginId, setSettingsPluginId] = useState<string | null>(null);
    const [settingsAgentId, setSettingsAgentId] = useState<string | null>(null);
    const history = useVisits();
    const visit = history?.current;
    const [lastOverlay, setLastOverlay] = useState(visit?.overlay);
    const [aiSection, setAiSection] = useState<string>();
    const [gnosiMode, setGnosiMode] = useState('personal');
    const { role } = useApi();
    const isPersonal = gnosiMode === 'personal';
    const [quickAccessOpen, setQuickAccessOpen] = useState(false);
    const mobileToggleRef = useRef<HTMLButtonElement>(null);
    const navigationRef = useRef<HTMLElement>(null);
    const quickAccessRef = useRef<HTMLElement>(null);
    const quickAccessTriggerRef = useRef<HTMLButtonElement>(null);
    const isCompact = useMediaQuery('(max-width: 767px)');
    const { t } = useTranslation();
    const navigate = useNavigate();
    const location = useLocation();
    const { user, logout } = useAuth();
    const { isEnabled, getPluginSettings, setPluginSettings } = usePlugins();
    const showSettings = (place?: SettingsPlace) => {
        setSettingsOpen(Boolean(place));
        setSettingsTab(place?.tab ?? 'general');
        setSettingsAgentId(place?.agentId ?? null);
        setSettingsPluginId(place?.pluginId ?? null);
        setAiSection(place?.aiSection);
    };
    if (visit?.overlay !== lastOverlay) {
        setLastOverlay(visit?.overlay);
        const place = visit?.overlay.place;
        if (place?.pluginId && !isEnabled(place.pluginId)) {
            visit?.overlay.remember();
            showSettings({ tab: 'plugins' });
        } else showSettings(place && { ...place, pluginId: null });
    }
    const visibleNavItems = useMemo(
        () => navItems.filter((item) => !item.pluginId || isEnabled(item.pluginId)),
        [isEnabled],
    );
    const scope = useRequestContext();
    const [snapshot, setSnapshot] = useState<SidebarCountSnapshot | null>(null);
    const pending = snapshot?.scope === scope ? snapshot.counts : {};
    const sidebarPreferences = useMemo(
        () => normalizeSidebarPreferences(
            visibleNavItems,
            readSidebarPreferences(getPluginSettings(SIDEBAR_SETTINGS_ID)),
        ),
        [getPluginSettings, visibleNavItems],
    );
    const pinnedNavItems = useMemo(
        () => orderSidebarItems(visibleNavItems, sidebarPreferences.pinnedRoutes),
        [sidebarPreferences.pinnedRoutes, visibleNavItems],
    );
    const activeNavItem = visibleNavItems.find((item) => {
        const canonical = legacyBrowserPathToCanonical(item.to);
        return location.pathname === canonical || location.pathname.startsWith(`${canonical}/`);
    });
    const railNavItems = activeNavItem && !pinnedNavItems.includes(activeNavItem)
        ? [...pinnedNavItems, activeNavItem]
        : pinnedNavItems;
    const quickAccessItems = visibleNavItems.filter((item) => !railNavItems.includes(item));

    const closeNavigation = (): void => {
        setMobileOpen(false);
        setQuickAccessOpen(false);
    };

    useModalKeyboard({
        isOpen: isCompact && mobileOpen,
        onClose: closeNavigation,
        containerRef: navigationRef,
        trapFocus: true,
    });

    // The command palette (and other places) can request opening settings.
    useEffect(() => {
        return subscribeAppEvent('gnosi:open-settings', () => {
            setSettingsOpen(true);
        });
    }, []);

    useCloseActiveSurface(() => {
        if (visit?.overlay.actions) visit.overlay.actions.close();
        else showSettings();
        return true;
    }, settingsOpen, 'overlay');

    useEffect(() => {
        if (!quickAccessOpen) return undefined;
        const closeOnPointerDown = (event: PointerEvent): void => {
            if (!(event.target instanceof Node) || quickAccessRef.current?.contains(event.target)
                || quickAccessTriggerRef.current?.contains(event.target)) return;
            setQuickAccessOpen(false);
        };
        const closeOnEscape = (event: KeyboardEvent): void => {
            if (event.key === 'Escape') {
                setQuickAccessOpen(false);
                quickAccessTriggerRef.current?.focus();
            }
        };
        const unsubscribePointer = subscribeDocumentEvent('pointerdown', closeOnPointerDown);
        const unsubscribeKeyboard = subscribeWindowEvent('keydown', closeOnEscape);
        return () => {
            unsubscribePointer();
            unsubscribeKeyboard();
        };
    }, [quickAccessOpen]);

    const handleLogout = async (): Promise<void> => {
        await logout();
        toast.success(t('sidebar.logged_out', "Signed out."));
    };

    const savePinnedRoutes = (pinnedRoutes: readonly string[]): void => {
        void setPluginSettings(SIDEBAR_SETTINGS_ID, { pinnedRoutes });
    };

    const togglePinnedRoute = (route: string): void => {
        const pinnedRoutes = sidebarPreferences.pinnedRoutes.includes(route)
            ? sidebarPreferences.pinnedRoutes.filter((candidate) => candidate !== route)
            : [...sidebarPreferences.pinnedRoutes, route];
        savePinnedRoutes(pinnedRoutes);
    };

    const movePinnedRoute = (route: string, target: string): void => {
        const currentIndex = sidebarPreferences.pinnedRoutes.indexOf(route);
        const nextIndex = sidebarPreferences.pinnedRoutes.indexOf(target);
        if (currentIndex < 0 || nextIndex < 0 || currentIndex === nextIndex) return;
        const pinnedRoutes = [...sidebarPreferences.pinnedRoutes];
        pinnedRoutes.splice(nextIndex, 0, ...pinnedRoutes.splice(currentIndex, 1));
        savePinnedRoutes(pinnedRoutes);
    };

    useEffect(() => {
        // Fetch health to get gnosi_mode
        fetchSystemHealth()
            .then((data) => {
                if (data.gnosi_mode) setGnosiMode(data.gnosi_mode);
            })
            .catch(() => undefined);

        // Detect OAuth return params
        const params = new URLSearchParams(window.location.search);
        if (params.get('auth')) {
            // Clean up URL params without refreshing
            const newUrl = window.location.pathname;
            window.history.replaceState(window.history.state, '', newUrl);
        }

        const handleOpenSettings = (detail: OpenSettingsEventDetail): void => {
            const target = typeof detail === 'object' ? detail : null;
            const agentId = target?.agentId ?? null;
            if (detail && !agentId) setSettingsTab(typeof detail === 'string' ? detail : detail.tab || 'general');
            setSettingsPluginId(target?.pluginId ?? null);
            setSettingsAgentId(agentId);
            setAiSection(target?.aiSection);
            setSettingsOpen(true);
        };
        return subscribeAppEvent('open-settings', handleOpenSettings);
    }, []);

    useEffect(() => {
        const handler = (event: KeyboardEvent): void => {
            if (event.defaultPrevented || settingsOpen || hasOpenModal()) return;
            if (!event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return;
            const activeElement = document.activeElement;
            const tag = activeElement?.tagName;
            if (
                tag === 'INPUT'
                || tag === 'TEXTAREA'
                || (activeElement instanceof HTMLElement && activeElement.isContentEditable)
            ) return;
            const target = navItems.find((item) => item.shortcut === `Ctrl ${event.key}`);
            if (target && (!target.pluginId || isEnabled(target.pluginId))) {
                event.preventDefault();
                void navigate(legacyBrowserPathToCanonical(target.to));
                setMobileOpen(false);
            } else if (event.key === ',') {
                event.preventDefault();
                setSettingsOpen(true);
            }
        };
        return subscribeWindowEvent('keydown', handler);
    }, [isEnabled, navigate, settingsOpen]);

    const openSettings = (): void => {
        setSettingsOpen(true);
    };
    const userLabel = user ? user.name || user.email : null;

    return (
        <>
            {/* Mobile Toggle */}
            <button
                ref={mobileToggleRef}
                className="app-sidebar-mobile-toggle"
                onClick={() => {
                    setMobileOpen(!mobileOpen);
                }}
                aria-expanded={mobileOpen}
                aria-controls="gnosi-global-navigation"
                aria-label={t('sidebar.toggle_navigation', 'Toggle navigation')}
            >
                {mobileOpen ? <X size={20} /> : <Menu size={20} />}
            </button>

            {/* Overlay */}
            {mobileOpen && (
                <div
                    className="app-sidebar-overlay"
                    onClick={closeNavigation}
                    aria-hidden="true"
                />
            )}

            {/* Sidebar */}
            <nav
                ref={navigationRef}
                id="gnosi-global-navigation"
                aria-label={t('sidebar.main_navigation', 'Main navigation')}
                aria-hidden={isCompact && !mobileOpen ? 'true' : undefined}
                inert={isCompact && !mobileOpen}
                data-gnosi-tooltip-placement="inline-end"
                className={`app-sidebar ${mobileOpen ? 'app-sidebar--open' : ''}`}
            >
                <div className="app-sidebar__header">
                    {/* Logo */}
                    <div className="app-sidebar__logo-wrapper">
                        <Link
                            to="/"
                            className="app-sidebar__logo"
                            title="Gnosi"
                            aria-label={t('command_palette.nav_home', 'Go to Home')}
                            onClick={closeNavigation}
                        >
                            G
                        </Link>
                    </div>

                    {!isPersonal && <WorkspaceSwitcher />}
                </div>

                {scope.vaultId && <Suspense fallback={null}>
                    <SidebarCountsObserver items={visibleNavItems} scope={scope} onChange={setSnapshot} />
                </Suspense>}
                <SidebarRail
                    items={railNavItems}
                    pending={pending}
                    onSelect={closeNavigation}
                    onToggleQuickAccess={() => {
                        setQuickAccessOpen((open) => !open);
                    }}
                    quickAccessOpen={quickAccessOpen}
                    quickAccessTriggerRef={quickAccessTriggerRef}
                    showQuickAccess={quickAccessItems.length > 0}
                />
                <SidebarFooter
                    showDashboard={canUseCommand('nav-dashboard', isEnabled, role, !isPersonal)}
                    isPersonal={isPersonal}
                    onLogout={handleLogout}
                    onOpenSettings={openSettings}
                    onPreloadSettings={preloadGlobalSettings}
                    onSelect={closeNavigation}
                    userLabel={userLabel}
                />
            </nav>

            {quickAccessOpen && quickAccessItems[0] ? <QuickAccessMenu
                items={quickAccessItems}
                pending={pending}
                navigationRef={quickAccessRef}
                onSelect={closeNavigation}
            /> : null}

            {/* Global Settings Modal */}
            {settingsOpen && (
                <Suspense fallback={null}>
                    <GlobalSettingsModal
                        isOpen={settingsOpen}
                        onClose={remember => {
                            if (!remember) history?.discard();
                            showSettings();
                        }}
                        initialAiSection={aiSection}
                        initialAgentId={settingsAgentId}
                        initialTab={settingsAgentId ? 'ai' : settingsTab}
                        initialPluginId={settingsPluginId}
                        sidebarNavigation={{
                            items: visibleNavItems,
                            pinnedRoutes: sidebarPreferences.pinnedRoutes,
                            onTogglePinned: togglePinnedRoute,
                            onMovePinned: movePinnedRoute,
                        }}
                    />
                </Suspense>
            )}
        </>
    );
}

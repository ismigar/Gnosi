import { dispatchWindowEvent } from '../../shared/platform/browser-events';
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { MemoryRouter, useLocation } from 'react-router-dom';
import { pushModalLayer } from '../../shared/hooks/useModalKeyboard';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { AppSidebar } from './AppSidebar';
import { normalizeSidebarPreferences, orderSidebarItems } from './appSidebarNavigation';
import { storageSet } from '../../shared/api/vault-context';
import { emitAppEvent } from '../../shared/platform/app-events';

vi.mock('../../shared/hooks/useTheme', () => ({ useTheme: () => ({ themePreference: 'system' }) }));

interface PluginTestState {
    enabled: Set<string>;
    settings: { pinnedRoutes?: string[] };
}

const pluginState = vi.hoisted<PluginTestState>(() => ({
    enabled: new Set<string>(),
    settings: {},
}));
const systemApi = vi.hoisted(() => ({ fetchSystemHealth: vi.fn() }));

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: string) => fallback || key,
        i18n: { language: 'en' },
    }),
}));

vi.mock('../../shared/auth/auth-context', () => ({
    useAuth: () => ({ user: null, logout: vi.fn() }),
}));

vi.mock('../../shared/notifications/toast', () => ({
    toast: { success: vi.fn() },
}));

vi.mock('../../shared/api/system', () => ({
    fetchSystemHealth: systemApi.fetchSystemHealth,
    fetchSystemNotifications: () => Promise.resolve({ items: [], total: 0, unread_count: 0, limit: 20, offset: 0, has_more: false }),
    markSystemNotificationRead: () => Promise.resolve({ success: true, id: '', is_read: true }),
    markAllSystemNotificationsRead: () => Promise.resolve({ success: true, updated: 0 }),
    subscribeNotificationEvents: () => () => undefined,
}));

vi.mock('../../shared/plugins/usePlugins', () => ({
    usePlugins: () => ({
        isEnabled: (pluginId: string) => pluginState.enabled.has(pluginId),
        getPluginSettings: () => pluginState.settings,
        setPluginSettings: vi.fn(),
    }),
}));

vi.mock('../../features/workspaces/Navigation/WorkspaceSwitcher', () => ({
    WorkspaceSwitcher: () => null,
}));

vi.mock('../../features/vault-management/VaultMenu', () => ({
    default: () => null,
}));

vi.mock('../../features/settings/GlobalSettingsModal', () => ({
    GlobalSettingsModal: ({ initialTab, initialAgentId, onClose }: {
        initialTab: string; initialAgentId: string | null; onClose: () => void;
    }) => <div data-testid="settings-modal" data-tab={initialTab} data-agent={initialAgentId}>
        <button type="button" onClick={onClose}>Close fixture</button>
    </div>,
}));

interface MountedRoot {
    readonly container: HTMLDivElement;
    readonly root: Root;
}

const mountedRoots: MountedRoot[] = [];
const reactTestGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
};

beforeAll(() => {
    reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});


async function renderSidebar(root: Root): Promise<void> {
    await act(async () => {
        root.render(<MemoryRouter><AppSidebar /></MemoryRouter>);
        await Promise.resolve();
    });
}


beforeEach(() => {
    pluginState.enabled.clear();
    pluginState.settings = {};
    systemApi.fetchSystemHealth.mockResolvedValue({ gnosi_mode: 'personal' });
    storageSet('gnosi_active_vault_slug', 'principal');
});

afterEach(async () => {
    vi.restoreAllMocks();
    while (mountedRoots.length > 0) {
        const mounted = mountedRoots.pop();
        if (!mounted) continue;
        const { root, container } = mounted;
        await act(async () => {
            root.unmount();
            await Promise.resolve();
        });
        container.remove();
    }
});

describe('AppSidebar documentation access', () => {
    it('prepares Settings on focus without opening or mounting the modal', async () => {
        const container = document.createElement('div');
        document.body.appendChild(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });
        await renderSidebar(root);
        const settings = container.querySelector('[aria-label="sidebar.nav_settings"]');
        if (!(settings instanceof HTMLButtonElement)) throw new Error('Missing settings action');
        await act(async () => {
            settings.focus();
            await vi.dynamicImportSettled();
        });
        expect(container.querySelector('[data-testid="settings-modal"]')).toBeNull();
        await act(async () => {
            settings.click();
            await vi.dynamicImportSettled();
        });
        expect(container.querySelector('[data-testid="settings-modal"]')).not.toBeNull();
    });

    it('opens the canonical engineering portal in a separate browser context', async () => {
        const container = document.createElement('div');
        document.body.appendChild(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });

        await renderSidebar(root);

        const help = container.querySelector<HTMLButtonElement>('[aria-label="Help"]');
        await act(async () => {
            help?.click();
            await Promise.resolve();
        });
        const link = container.querySelector('a[href="https://gnosi.temenosismael.org/Gnosi/engineering/"]');
        expect(link).not.toBeNull();
        expect(link?.getAttribute('target')).toBe('_blank');
        expect(link?.getAttribute('rel')).toContain('noopener');
        expect(link?.getAttribute('aria-label')).toBe('Engineering documentation');
    });

    it('opens settings through the typed command-palette event bridge', async () => {
        const container = document.createElement('div');
        document.body.appendChild(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });
        await renderSidebar(root);

        await act(async () => {
            emitAppEvent('gnosi:open-settings');
            await Promise.resolve();
        });

        expect(container.querySelector('[data-testid="settings-modal"]')).not.toBeNull();
    });

    it('forwards a profile settings request without navigating away', async () => {
        function Location() { return <output>{useLocation().pathname}</output>; }
        const container = document.createElement('div');
        document.body.append(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });
        await act(async () => {
            root.render(<MemoryRouter initialEntries={['/@principal/literature']}><AppSidebar /><Location /></MemoryRouter>);
            await Promise.resolve();
        });
        await act(async () => {
            emitAppEvent('open-settings', { tab: 'ai', agentId: 'research-assistant' });
            await Promise.resolve();
        });

        expect(container.querySelector('[data-testid="settings-modal"][data-tab="ai"][data-agent="research-assistant"]')).not.toBeNull();
        expect(container.querySelector('output')?.textContent).toBe('/@principal/literature');

        act(() => { container.querySelector<HTMLButtonElement>('[data-testid="settings-modal"] button')?.click(); });
        await act(async () => { emitAppEvent('gnosi:open-settings'); await Promise.resolve(); });
        expect(container.querySelector('[data-testid="settings-modal"][data-tab="general"]:not([data-agent])')).not.toBeNull();
    });

    it('keeps optional navigation hidden until its plugin is enabled', async () => {
        const container = document.createElement('div');
        document.body.appendChild(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });

        await renderSidebar(root);
        expect(container.querySelector('a[href="/@principal/knowledge"]')).not.toBeNull();
        expect(container.querySelector('a[href="/@principal/graph"]')).not.toBeNull();
        expect(container.querySelector('a[href="/@principal/contacts"]')).toBeNull();

        pluginState.enabled.add('contacts');
        await renderSidebar(root);
        expect(container.querySelector('a[href="/@principal/contacts"]')).not.toBeNull();
    });
});

describe('AppSidebar adaptive navigation', () => {
    const items = [{ to: '/one' }, { to: '/two' }, { to: '/three' }];

    it('uses the current destination order when no preference exists', () => {
        expect(normalizeSidebarPreferences(items, {})).toEqual({
            pinnedRoutes: ['/one', '/two', '/three'],
        });
    });

    it('drops unknown and duplicate persisted destinations before ordering', () => {
        const preferences = normalizeSidebarPreferences(items, {
            pinnedRoutes: ['/three', '/missing', '/one', '/three'],
        });
        expect(preferences).toEqual({ pinnedRoutes: ['/three', '/one'] });
        expect(orderSidebarItems(items, preferences.pinnedRoutes).map((item) => item.to)).toEqual(['/three', '/one']);
    });

    it('opens a compact application access menu without configuration controls', async () => {
        pluginState.settings = { pinnedRoutes: ['/vault'] };
        const container = document.createElement('div');
        document.body.appendChild(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });

        await renderSidebar(root);
        const trigger = container.querySelector('[aria-label="More applications"]');
        const navigation = container.querySelector('.app-sidebar__nav');
        expect(navigation?.lastElementChild).toBe(trigger);
        if (!(trigger instanceof HTMLElement)) throw new Error('Quick access trigger not rendered');
        act(() => {
            trigger.click();
        });

        const quickAccess = container.querySelector('[role="menu"]');
        expect(quickAccess).not.toBeNull();
        expect(quickAccess?.querySelectorAll('[role="menuitem"]')).toHaveLength(1);
        expect(quickAccess?.querySelector('[href="/@principal/graph"]')).not.toBeNull();
        expect(quickAccess?.querySelector('[href="/@principal/knowledge"]')).toBeNull();
        expect(quickAccess?.querySelector('input')).toBeNull();
        expect(quickAccess?.querySelector('[aria-pressed]')).toBeNull();
    });

    it('hides the quick-access trigger when every visible application is pinned', async () => {
        const container = document.createElement('div');
        document.body.appendChild(container);
        const root = createRoot(container);
        mountedRoots.push({ root, container });

        await renderSidebar(root);

        expect(container.querySelector('[aria-label="More applications"]')).toBeNull();
    });

    it('keeps enabled Websites in quick access when old pin preferences omit it', async () => {
        pluginState.enabled.add('web-publishing');
        pluginState.settings = { pinnedRoutes: ['/vault'] };
        const container = document.createElement('div'); document.body.appendChild(container);
        const root = createRoot(container); mountedRoots.push({ root, container });
        await renderSidebar(root);
        const rail = container.querySelector('.app-sidebar__nav');
        const trigger = container.querySelector<HTMLButtonElement>('[aria-label="More applications"]');
        expect(rail?.querySelectorAll('[href="/@principal/websites"]')).toHaveLength(0);
        expect(trigger?.previousElementSibling?.getAttribute('href')).toBe('/@principal/knowledge');
        act(() => { trigger?.click(); });
        expect(container.querySelector('[role="menu"] [href="/@principal/websites"]')).not.toBeNull();
        expect(container.querySelector('[role="menu"] [href="/@principal/graph"]')).not.toBeNull();
    });

    it('honors the saved Websites position without duplication or an empty quick-access button', async () => {
        pluginState.enabled.add('web-publishing');
        pluginState.settings = { pinnedRoutes: ['/vault', '/websites', '/graph'] };
        const container = document.createElement('div'); document.body.appendChild(container);
        const root = createRoot(container); mountedRoots.push({ root, container });
        await renderSidebar(root);
        expect(Array.from(container.querySelectorAll('.app-sidebar__nav a')).map(link => link.getAttribute('href')))
            .toEqual(['/@principal/knowledge', '/@principal/websites', '/@principal/graph']);
        expect(container.querySelector('[aria-label="More applications"]')).toBeNull();
    });
});

it('suspends background navigation for modal layers and open Settings', async () => {
    function Location() { return <output>{useLocation().pathname}</output>; }
    const container = document.createElement('div'); document.body.append(container);
    const root = createRoot(container); mountedRoots.push({root, container});
    await act(async () => { root.render(<MemoryRouter><AppSidebar/><Location/></MemoryRouter>); await Promise.resolve(); });
    const navigate = async () => { await act(async () => { dispatchWindowEvent(new KeyboardEvent('keydown', {key: '2', ctrlKey: true, bubbles: true, cancelable: true})); await Promise.resolve(); }); };
    const layer = pushModalLayer();
    try { await navigate(); expect(container.querySelector('output')?.textContent).toBe('/'); }
    finally { layer.release(); }
    await navigate(); expect(container.querySelector('output')?.textContent).toBe('/@principal/graph');
    await act(async () => { emitAppEvent('gnosi:open-settings'); await Promise.resolve(); });
    await act(async () => { dispatchWindowEvent(new KeyboardEvent('keydown', {key: '1', ctrlKey: true, bubbles: true, cancelable: true})); await Promise.resolve(); });
    expect(container.querySelector('output')?.textContent).toBe('/@principal/graph');
});

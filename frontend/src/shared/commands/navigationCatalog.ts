import { BUILTIN_PLUGINS } from '../plugins/registry';
import { AI_SECTIONS } from './aiSections';

export const menuGroups = {
    page: 'shell.page_options', go: 'navigation.go', knowledge: 'navigation.knowledge', organize: 'navigation.organize',
    publish: 'navigation.publish', control: 'dashboard.control_center', ai: 'navigation.ai',
    settings: 'settings.title', plugins: 'settings.tabs.plugins', view: 'desktop_menu.view', file: 'desktop_menu.file',
} as const;
export type MenuGroup = keyof typeof menuGroups;

interface Destination {
    readonly id: string;
    readonly title: string;
    readonly group: MenuGroup;
    readonly pluginId?: string;
    readonly keywords?: readonly string[];
    readonly target: { readonly tab: string; readonly aiSection?: string } | { readonly path: string }
        | { readonly app: string; readonly subpath?: string };
}

const controlRoutes = {
    personal: '/dashboard?tab=schedulers&kind=personal',
    system: '/dashboard?tab=schedulers&kind=system',
    history: '/dashboard?tab=history',
};

export function activityDestination(isEnabled: (id: string) => boolean) {
    if (!isEnabled('automations')) return controlRoutes.history;
    return isEnabled('ai-platform') ? controlRoutes.personal : controlRoutes.system;
}

const preferences = ['general', 'appearance', 'hotkeys', 'notifications', 'menu', 'language',
    'profile', 'account', 'workspace', 'graph', 'plugins', 'api'];
export const destinations: readonly Destination[] = [
    { id: 'nav-notebooks', title: 'sidebar.nav_notebooks', group: 'knowledge', pluginId: 'grounded-notebooks', target: { app: 'notebooks' } },
    { id: 'nav-resources', title: 'sidebar.nav_literature', group: 'knowledge', pluginId: 'resources', target: { app: 'resources' } },
    { id: 'nav-planning', title: 'sidebar.nav_planning', group: 'organize', pluginId: 'project-planning', target: { app: 'planning' } },
    { id: 'nav-websites', title: 'websites.title', group: 'publish', pluginId: 'web-publishing', target: { app: 'websites' } },
    { id: 'nav-compose', title: 'navigation.compose', group: 'publish', pluginId: 'social-publishing', target: { app: 'social', subpath: 'compose' } },
    { id: 'nav-dashboard', title: 'dashboard.control_center', group: 'control', target: { path: '/dashboard' } },
    { id: 'nav-personal', title: 'activity.personal', group: 'control', pluginId: 'automations', keywords: ['planificador', 'scheduler', 'tasques'], target: { path: controlRoutes.personal } },
    { id: 'nav-scheduler', title: 'activity.system', group: 'control', pluginId: 'automations', keywords: ['planificador', 'scheduler'], target: { path: controlRoutes.system } },
    { id: 'nav-history', title: 'activity.runs', group: 'control', target: { path: controlRoutes.history } },
    { id: 'nav-approvals', title: 'activity.approvals', group: 'control', target: { path: '/dashboard?tab=approvals' } },
    { id: 'nav-admin', title: 'dashboard.tab_admin', group: 'control', target: { path: '/dashboard?tab=admin' } },
    ...Object.entries(AI_SECTIONS).map(([aiSection, title]) => ({
        id: 'ai-' + aiSection, title, group: 'ai' as const, pluginId: 'ai-platform',
        keywords: aiSection === 'models' ? ['proveïdors', 'proveedores', 'providers', 'fournisseurs', 'llm'] : [aiSection],
        target: { tab: 'ai', aiSection },
    })),
    ...preferences.map(tab => ({
        id: 'settings-' + tab, title: 'settings.tabs.' + tab, group: 'settings' as const, target: { tab },
    })),
    ...BUILTIN_PLUGINS.flatMap(({ id, settingsTab }) =>
        settingsTab && !['ai', 'automations', 'websites'].includes(settingsTab) ? [{
            id: 'configure-' + id, title: 'settings.plugins.catalog.' + id + '.name', group: 'plugins' as const,
            pluginId: id, target: { tab: settingsTab },
        }] : []),
];

export const builtinGroups: Readonly<Record<string, MenuGroup>> = {
    'nav-back': 'go', 'nav-forward': 'go', 'nav-home': 'go', 'act-search': 'go',
    'nav-vault': 'knowledge', 'nav-graph': 'knowledge', 'nav-reader': 'knowledge', 'act-tags': 'knowledge',
    'nav-contacts': 'organize', 'nav-mail': 'organize', 'nav-calendar': 'organize',
    'nav-social': 'publish', 'nav-media': 'publish', 'act-newnote': 'file', 'act-import': 'file',
    'act-present': 'view', 'act-comments': 'view', 'act-workspaces': 'view',
    'theme-light': 'view', 'theme-dark': 'view', 'theme-system': 'view', 'appearance-reset': 'view',
};

export const knowledgeCommands = [
    { id: 'open-document', group: 'file', title: 'shell.quick_search' },
    { id: 'nav-recent', group: 'go', title: 'sidebar.recent' },
    { id: 'nav-bookmarks', group: 'go', title: 'bookmarks.title', keywords: ['favorits', 'favorites', 'favoritos', 'favoris'] },
    { id: 'nav-pages', group: 'knowledge', title: 'navigation.pages' },
    { id: 'nav-tables', group: 'knowledge', title: 'navigation.tables' },
    { id: 'nav-boards', group: 'knowledge', title: 'sidebar.dashboards' },
    { id: 'nav-drawings', group: 'knowledge', title: 'sidebar.drawings' },
    { id: 'nav-daily', group: 'knowledge', title: 'sidebar.daily_note', pluginId: 'daily-notes' },
    { id: 'nav-trash', group: 'knowledge', title: 'sidebar.trash', admin: true },
    { id: 'new-drawing', group: 'file', title: 'common.new_drawing', editor: true },
    { id: 'new-board', group: 'file', title: 'common.new_dashboard', editor: true },
    { id: 'new-database', group: 'file', title: 'sidebar.add_database', editor: true },
    { id: 'new-table', group: 'file', title: 'sidebar.new_table', editor: true },
    { id: 'new-notebook', group: 'file', title: 'notebooks.create_title', editor: true, pluginId: 'grounded-notebooks' },
    { id: 'view-sidebar', group: 'view', title: 'sidebar.toggle_navigation' },
] satisfies readonly {
    id: string; group: MenuGroup; title: string; pluginId?: string; admin?: boolean; editor?: boolean; keywords?: string[];
}[];

export function canUseCommand(id: string, isEnabled: (plugin: string) => boolean, role = 'viewer', organization = false) {
    const admin = role === 'admin' || role === 'owner';
    const editor = admin || role === 'editor';
    const item = knowledgeCommands.find(command => command.id === id);
    if (item?.admin && !admin) return false;
    if ((item?.editor || id === 'act-import' || id === 'act-newnote') && !editor) return false;
    switch (id) {
        case 'nav-dashboard': return isEnabled('automations') || isEnabled('ai-platform') || (organization && admin);
        case 'nav-personal': return isEnabled('automations') && isEnabled('ai-platform');
        case 'nav-history': return isEnabled('automations') || isEnabled('ai-platform');
        case 'nav-approvals': return isEnabled('ai-platform');
        case 'nav-admin': return organization && admin;
        default: return true;
    }
}

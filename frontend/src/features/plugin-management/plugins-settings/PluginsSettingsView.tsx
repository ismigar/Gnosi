import { useVisitState } from '../../../shared/routing/visits';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { loadGenogramsConfig } from '../../genograms';
import {
    BookOpen, BrainCircuit, Calendar, CalendarDays, CalendarRange, Clock3,
    Cpu, Database, Globe, Hash, Inbox, Languages, LayoutDashboard, MessageSquare,
    NotebookTabs, PackageCheck, Puzzle, RefreshCw, Scissors, Settings,
    Share2, Store, Users,
    type LucideIcon,
} from 'lucide-react';
import { lazy, Suspense, useEffect, useEffectEvent, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { notifyError } from '../../../shared/notifications/notifyError';
import { BUILTIN_PLUGINS } from '../../../shared/plugins/registry';
import { usePlugins } from '../../../shared/plugins/usePlugins';
import ConfirmModal from '../../../shared/ui/dialogs/ConfirmModal';
import { Section } from '../../../shared/ui/settings/SettingsPrimitives';
import { SettingsSectionTabs } from '../../../shared/ui/settings/SettingsSectionTabs';
import {
    isPluginSection,
    lifecycleConflict,
    normalizeBuiltinPlugins,
    sortPluginsByName,
    readPendingPluginId,
    type InstalledFilter,
    type PendingLifecycle,
    type PluginConfigComponent,
    type PluginConfigProps,
    type PluginSection,
} from './pluginSettingsModel';
import { ThirdPartyPlugins } from './ThirdPartyPlugins';

const ICONS: Readonly<Record<string, LucideIcon>> = {
    BookOpen, BrainCircuit, Calendar, CalendarDays, CalendarRange, Clock3,
    Cpu, Database, Globe, Hash, Inbox, Languages, LayoutDashboard, MessageSquare,
    NotebookTabs, Scissors, Share2, Users,
};

const CONFIG_LOADERS: Readonly<Record<string, () => Promise<{ default: PluginConfigComponent }>>> = {
    genograms: loadGenogramsConfig,
    'daily-notes': () => import('./DailyNotesConfig').then(module => ({ default: module.DailyNotesConfig })),
    'llm-wiki': () => import('./LlmWikiConfig').then(module => ({ default: module.LlmWikiConfig })),
    'project-planning': () => import('./ProjectPlanningConfig').then(module => ({ default: module.ProjectPlanningConfig })),
    resources: () => import('../../literature/settings/ResourcesPluginConfig'),
    'web-publishing': () => import('./WebsitesConfig').then(module => ({ default: module.WebsitesConfig })),
    'web-clipper': () => import('./WebClipperConfig').then(module => ({ default: module.WebClipperConfig })),
};
const CONFIGS: Readonly<Record<string, PluginConfigComponent>> = Object.fromEntries(
    Object.entries(CONFIG_LOADERS).map(([id, loader]) => [id, lazy(loader)]),
);

function preloadPluginConfiguration(pluginId: string): void {
    // Do not mount an editor or read/write its settings until it is opened.
    void CONFIG_LOADERS[pluginId]?.().catch(() => {});
}

export interface PluginsSettingsProps extends PluginConfigProps {
    readonly configurationPluginId?: string | null;
    readonly initialPluginId?: string | null;
    readonly onOpenSettingsTab: (tab: string, pluginId: string) => void;
}

export function PluginsSettingsView({
    onOpenSettingsTab,
    onOpenAISettings,
    configurationPluginId = null,
    initialPluginId = null,
}: PluginsSettingsProps) {
    const { t, i18n } = useTranslation();
    const { builtins, isEnabled, setPluginEnabled, loaded, loadError, reload } = usePlugins();
    const pluginName = (plugin: { id: string; name: string }): string => t(`settings.plugins.catalog.${plugin.id}.name`, { defaultValue: plugin.name });
    const catalog = sortPluginsByName(
        normalizeBuiltinPlugins(builtins.length > 0 ? builtins : BUILTIN_PLUGINS),
        pluginName, i18n.resolvedLanguage ?? i18n.language,
    );
    const [openedPluginIds, setOpenedPluginIds] = useVisitState<ReadonlySet<string>>('settings.plugins.opened', () => new Set());
    const [expandedPluginId, setExpandedPluginId] = useVisitState<string | null>('settings.plugins.expanded', null);
    const [section, setSection] = useVisitState<PluginSection>('settings.plugins.section', 'installed');
    const [installedFilter, setInstalledFilter] = useVisitState<InstalledFilter>('settings.plugins.filter', 'all');
    const [pendingLifecycle, setPendingLifecycle] = useState<PendingLifecycle | null>(null);
    const [busyPluginIds, setBusyPluginIds] = useState<ReadonlySet<string>>(() => new Set());
    const pendingPluginRequest = useRef<string | null>(null);
    const tp = (key: string, values: Readonly<Record<string, unknown>> = {}): string => (
        t(`settings.plugins.${key}`, values)
    );

    const openPendingConfiguration = useEffectEvent((pluginId: string) => {
        const plugin = catalog.find(candidate => candidate.id === pluginId);
        if (plugin?.settingsTab && isEnabled(pluginId)) onOpenSettingsTab(plugin.settingsTab, pluginId);
    });

    useEffect(() => {
        if (!loaded || configurationPluginId) return undefined;
        const pendingPluginId = pendingPluginRequest.current ?? readPendingPluginId();
        pendingPluginRequest.current = pendingPluginId;
        const targetPluginId = initialPluginId ?? pendingPluginId;
        if (!targetPluginId) return undefined;
        const stateTimer = setTimeout(() => {
            setSection('installed');
            setInstalledFilter('all');
            pendingPluginRequest.current = null;
            if (pendingPluginId) openPendingConfiguration(pendingPluginId);
        }, 0);
        const scrollTimer = setTimeout(() => {
            document.getElementById(`settings-plugin-${targetPluginId}`)?.scrollIntoView({
                behavior: 'smooth',
                block: 'start',
            });
        }, 120);
        return () => {
            clearTimeout(stateTimer);
            clearTimeout(scrollTimer);
        };
    }, [configurationPluginId, initialPluginId, loaded, setInstalledFilter, setSection]);

    const markBusy = (pluginId: string, busy: boolean): void => {
        setBusyPluginIds((current) => {
            const next = new Set(current);
            if (busy) next.add(pluginId);
            else next.delete(pluginId);
            return next;
        });
    };

    const togglePlugin = async (pluginId: string, enabled: boolean): Promise<void> => {
        if (busyPluginIds.has(pluginId)) return;
        markBusy(pluginId, true);
        try {
            await setPluginEnabled(pluginId, enabled);
        } catch (error) {
            const conflict = lifecycleConflict(error);
            if (conflict) {
                setPendingLifecycle({ ...conflict, enabled, pluginId });
            } else {
                notifyError('plugin-lifecycle', error, tp('lifecycle_error'));
            }
        } finally {
            markBusy(pluginId, false);
        }
    };

    const confirmLifecycle = async (): Promise<void> => {
        if (!pendingLifecycle) return;
        markBusy(pendingLifecycle.pluginId, true);
        try {
            await setPluginEnabled(pendingLifecycle.pluginId, pendingLifecycle.enabled, {
                confirmDependencies: pendingLifecycle.enabled,
                confirmDisable: !pendingLifecycle.enabled,
            });
            setPendingLifecycle(null);
        } catch (error) {
            notifyError('plugin-lifecycle', error, tp('lifecycle_error'));
        } finally {
            markBusy(pendingLifecycle.pluginId, false);
        }
    };

    if (!loaded) return (
        <div role={loadError ? 'alert' : 'status'}>
            {loadError
                ? t('settings.plugins.llm_wiki_load_error', { defaultValue: 'The configuration could not be loaded. Please retry.' })
                : <LoadingIndicator announce={false}>{t('common.loading', { defaultValue: 'Loading...' })}</LoadingIndicator>}
            {loadError && <button type="button" onClick={() => { void reload(); }}>{t('common.retry', { defaultValue: 'Retry' })}</button>}
        </div>
    );

    const configuredPlugin = catalog.find(plugin => plugin.id === configurationPluginId && isEnabled(plugin.id));
    const Configuration = CONFIGS[configurationPluginId ?? ''];
    if (configuredPlugin && Configuration) return (
        <Section title={pluginName(configuredPlugin)} icon={ICONS[configuredPlugin.icon] ?? Puzzle}>
            <Suspense fallback={<div role="status"><LoadingIndicator announce={false}>{t('common.loading')}</LoadingIndicator></div>}>
                <Configuration key={configuredPlugin.id} onOpenAISettings={onOpenAISettings} />
            </Suspense>
        </Section>
    );

    return (
        <div>
            <div style={{ alignItems: 'center', display: 'flex', gap: 8, marginBottom: 6 }}>
                <Puzzle size={18} /><h3 style={{ fontSize: 16, fontWeight: 700, margin: 0 }}>{tp('title')}</h3>
            </div>
            <p style={{ color: 'var(--text-tertiary, #94a3b8)', fontSize: 13, marginBottom: 16 }}>{tp('desc')}</p>
            <SettingsSectionTabs
                ariaLabel={tp('sections_label')}
                activeId={section}
                onChange={(id) => {
                    if (isPluginSection(id)) setSection(id);
                }}
                items={[
                    { id: 'installed', icon: PackageCheck, label: tp('installed_tab') },
                    { id: 'catalog', icon: Store, label: tp('catalog_tab') },
                    { id: 'updates', icon: RefreshCw, label: tp('updates_tab') },
                ]}
            />
            {section === 'installed' && (
                <>
                    <div className="settings-filter-tabs" role="group" aria-label={tp('installed_filters_label')}>
                        {(['all', 'enabled', 'disabled'] as const).map((filter) => (
                            <button key={filter} type="button" className={installedFilter === filter ? 'is-active' : ''} aria-pressed={installedFilter === filter} onClick={() => { setInstalledFilter(filter); }}>{tp(`filter_${filter}`)}</button>
                        ))}
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                        {catalog.filter((plugin) => installedFilter === 'all' || (installedFilter === 'enabled' ? isEnabled(plugin.id) : !isEnabled(plugin.id))).map((plugin) => {
                            const Icon = ICONS[plugin.icon] ?? Puzzle;
                            const enabled = isEnabled(plugin.id);
                            const InlineConfiguration = CONFIGS[plugin.id];
                            return (
                                <div key={plugin.id} id={`settings-plugin-${plugin.id}`} className="settings-plugin-item" style={{ background: 'var(--bg-secondary, #f8fafc)', border: '1px solid var(--border-primary, #e2e8f0)', borderRadius: 10, display: 'flex', flexDirection: 'column', gap: 0, padding: '12px 14px' }}>
                                    <div style={{ alignItems: 'center', display: 'flex', gap: 12 }}>
                                        <Icon size={18} style={{ color: 'var(--gnosi-primary)', flexShrink: 0 }} />
                                        <div style={{ flex: 1, minWidth: 0 }}>
                                            <div style={{ color: 'var(--text-primary, #0f172a)', fontSize: 14, fontWeight: 600 }}>{pluginName(plugin)}</div>
                                            <div style={{ color: 'var(--text-tertiary, #94a3b8)', fontSize: 12 }}>{tp(`catalog.${plugin.id}.description`)}</div>
                                        </div>
                                        {plugin.settingsTab && enabled && (
                                            <button type="button" onPointerEnter={() => { preloadPluginConfiguration(plugin.id); }} onFocus={() => { preloadPluginConfiguration(plugin.id); }} onTouchStart={() => { preloadPluginConfiguration(plugin.id); }} onClick={() => { if (InlineConfiguration) { setOpenedPluginIds(current => new Set([...current, plugin.id])); setExpandedPluginId(current => current === plugin.id ? null : plugin.id); } else if (plugin.settingsTab) onOpenSettingsTab(plugin.settingsTab, plugin.id); }} aria-expanded={InlineConfiguration ? expandedPluginId === plugin.id : undefined} aria-label={tp('configure')} title={tp('configure')} style={{ alignItems: 'center', background: 'transparent', border: '1px solid var(--border-primary, #e2e8f0)', borderRadius: 8, color: 'var(--text-tertiary, #94a3b8)', display: 'flex', flexShrink: 0, height: 30, justifyContent: 'center', width: 30 }}><Settings size={16} /></button>
                                        )}
                                        <button type="button" role="switch" aria-checked={enabled} onClick={() => { void togglePlugin(plugin.id, !enabled); }} disabled={busyPluginIds.has(plugin.id)} style={{ background: enabled ? 'var(--gnosi-primary)' : 'var(--border-primary, #cbd5e1)', border: 'none', borderRadius: 999, cursor: 'pointer', flexShrink: 0, height: 24, opacity: busyPluginIds.has(plugin.id) ? 0.65 : 1, position: 'relative', transition: 'background 0.15s', width: 42 }} title={enabled ? tp('disable') : tp('enable')}>
                                            <span style={{ background: '#fff', borderRadius: '50%', boxShadow: '0 1px 2px rgba(0,0,0,0.2)', height: 20, left: enabled ? 20 : 2, position: 'absolute', top: 2, transition: 'left 0.15s', width: 20 }} />
                                        </button>
                                    </div>
                                    {enabled && openedPluginIds.has(plugin.id) && InlineConfiguration && <div hidden={expandedPluginId !== plugin.id}><Suspense fallback={<div role="status"><LoadingIndicator announce={false}>{t('common.loading')}</LoadingIndicator></div>}>
                                        <InlineConfiguration key={plugin.id} onOpenAISettings={onOpenAISettings} />
                                    </Suspense></div>}
                                </div>
                            );
                        })}
                    </div>
                </>
            )}
            <ConfirmModal
                isOpen={Boolean(pendingLifecycle)}
                onClose={() => { setPendingLifecycle(null); }}
                onConfirm={confirmLifecycle}
                title={tp('dependency_confirm_title', { defaultValue: 'Change related plugins?' })}
                message={pendingLifecycle?.enabled
                    ? tp('dependency_enable_message', { defaultValue: 'This feature also needs: {{plugins}}. They will be activated together.', plugins: pendingLifecycle.enable.join(', ') })
                    : tp('dependency_disable_message', { defaultValue: 'These dependent features will also be disabled: {{plugins}}. Their data and settings will be preserved.', plugins: pendingLifecycle?.disable.join(', ') ?? '' })}
                confirmText={tp('dependency_confirm_action', { defaultValue: 'Confirm change' })}
                isDestructive={!pendingLifecycle?.enabled}
            />
            <ThirdPartyPlugins section={section} installedFilter={installedFilter} />
        </div>
    );
}

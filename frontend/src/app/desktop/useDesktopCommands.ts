import { useEffect, useEffectEvent } from 'react';
import type { i18n as Translator } from 'i18next';
import { builtinGroups, menuGroups, type MenuGroup } from '../../shared/commands/navigationCatalog';
import { subscribeWindowEvent } from '../../shared/platform/browser-events';
import { getDesktopMenuLabels, syncDesktopApplicationMenu } from './desktopMenu';

interface MenuCommand {
    readonly id: string;
    readonly title: string;
    readonly group?: MenuGroup;
}

export function desktopLabels(commands: readonly MenuCommand[], i18n: Translator) {
    const labels = getDesktopMenuLabels(i18n);
    for (const [name, key] of Object.entries(menuGroups)) labels['group.' + name] = i18n.t(key);
    for (const command of commands) {
        const group = command.group ?? builtinGroups[command.id] ?? (command.id.startsWith('plugin:') ? 'plugins' : undefined);
        if (group) labels['cmd.' + group + '.' + command.id] = command.title;
    }
    labels['cmd.go.command-palette'] = i18n.t('command_palette.title');
    return labels;
}

// Electron has one application menu. Refresh it from the focused window and
// resolve its commands against that window's current permissions at click time.
export function useDesktopCommands(commands: readonly MenuCommand[], i18n: Translator | undefined, execute: (id: string) => void) {
    const invoke = useEffectEvent(execute);
    const labels = i18n && window.electronAPI?.onMenuCommand ? JSON.stringify(desktopLabels(commands, i18n)) : '';
    const locale = i18n?.resolvedLanguage ?? i18n?.language;
    useEffect(() => window.electronAPI?.onMenuCommand?.(id => { invoke(id); }), []);
    useEffect(() => {
        if (!labels) return;
        const sync = () => {
            if (!document.hasFocus()) return;
            void window.electronAPI?.setApplicationMenu?.(JSON.parse(labels) as Record<string, string>, locale)
                .catch((error: unknown) => { console.error('Desktop menu', error); });
        };
        sync();
        return subscribeWindowEvent('focus', sync);
    }, [labels, locale]);
    useEffect(() => () => {
        if (i18n && document.hasFocus()) void syncDesktopApplicationMenu(i18n).catch(() => {});
    }, [i18n]);
}

import { emitAppEvent } from '../../shared/platform/app-events';
import { closeActiveSurface } from '../../shared/platform/close-active-surface';

const MENU_LABEL_KEYS = Object.freeze([
    'about',
    'checkForUpdates',
    'settings',
    'services',
    'hide',
    'hideOthers',
    'showAll',
    'quit',
    'file',
    'newPage',
    'newTab',
    'newWindow',
    'closeTab',
    'closeWindow',
    'edit',
    'undo',
    'redo',
    'cut',
    'copy',
    'paste',
    'pasteAndMatchStyle',
    'delete',
    'selectAll',
    'view',
    'reload',
    'forceReload',
    'toggleDeveloperTools',
    'actualSize',
    'zoomIn',
    'zoomOut',
    'toggleFullScreen',
    'window',
    'minimize',
    'zoom',
    'bringAllToFront',
    'help',
    'documentation',
    'helpCenter',
    'gettingStarted',
]);

interface DesktopMenuTranslator {
    readonly language?: string;
    readonly resolvedLanguage?: string;
    t(key: string): string;
}

interface DesktopMenuI18n extends DesktopMenuTranslator {
    on(event: 'languageChanged', listener: () => void): unknown;
}

export function getDesktopMenuLabels(i18n: DesktopMenuTranslator): Record<string, string> {
    return Object.fromEntries(
        MENU_LABEL_KEYS.map((key) => [key, i18n.t(`desktop_menu.${key}`)] as const),
    );
}

export async function syncDesktopApplicationMenu(i18n: DesktopMenuTranslator): Promise<boolean> {
    if (!window.electronAPI?.setApplicationMenu) return false;
    await window.electronAPI.setApplicationMenu(getDesktopMenuLabels(i18n), i18n.resolvedLanguage || i18n.language);
    return true;
}

export function installDesktopApplicationMenu(i18n: DesktopMenuI18n): void {
    if (!window.electronAPI) return;

    const sync = () => {
        void syncDesktopApplicationMenu(i18n).catch((error: unknown) => {
            console.error('Failed to synchronize the desktop application menu:', error);
        });
    };
    const openSettings = () => {
        emitAppEvent('open-settings', null);
    };
    const closeActiveTab = () => {
        if (!closeActiveSurface()) {
            void window.electronAPI?.closeWindow?.();
        }
    };

    window.electronAPI.onNewPage?.(() => { emitAppEvent('gnosi:new-page'); });
    window.electronAPI.onNewTab?.(() => { emitAppEvent('gnosi:quick-open-document'); });
    window.electronAPI.onOpenSettings?.(openSettings);
    window.electronAPI.onCloseActiveTab?.(closeActiveTab);
    window.electronAPI.onNavigateNotification?.((payload) => {
        emitAppEvent('navigate-notification', payload);
    });
    i18n.on('languageChanged', sync);
    sync();
}

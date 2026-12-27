// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from 'vitest';

import {
    getDesktopMenuLabels,
    installDesktopApplicationMenu,
    syncDesktopApplicationMenu,
} from './desktopMenu';
import { subscribeAppEvent } from '../../shared/platform/app-events';
import {
    clearCloseActiveSurfacesForTest,
    registerCloseActiveSurface,
} from '../../shared/platform/close-active-surface';

afterEach(() => {
    clearCloseActiveSurfacesForTest();
    delete window.electronAPI;
});

describe('desktop application menu integration', () => {
    it('builds every label from the active i18n catalog', () => {
        const i18n = { t: vi.fn((key: string) => `translated:${key}`) };
        const labels = getDesktopMenuLabels(i18n);

        expect(labels.settings).toBe('translated:desktop_menu.settings');
        expect(labels.newPage).toBe('translated:desktop_menu.newPage');
        expect(labels.newTab).toBe('translated:desktop_menu.newTab');
        expect(labels.newWindow).toBe('translated:desktop_menu.newWindow');
        expect(labels.closeTab).toBe('translated:desktop_menu.closeTab');
        expect(labels.documentation).toBe('translated:desktop_menu.documentation');
        expect(Object.keys(labels)).toHaveLength(39);
    });

    it('sends translated labels only when the Electron bridge exists', async () => {
        const i18n = { t: (key: string) => key, language: 'ca' };
        expect(await syncDesktopApplicationMenu(i18n)).toBe(false);

        const setApplicationMenu = vi.fn().mockResolvedValue(true);
        window.electronAPI = { setApplicationMenu };
        expect(await syncDesktopApplicationMenu(i18n)).toBe(true);
        expect(setApplicationMenu).toHaveBeenCalledWith(
            expect.objectContaining({ settings: 'desktop_menu.settings' }), 'ca',
        );
    });

    it.each([
        ['onNewPage', 'gnosi:new-page'],
        ['onNewTab', 'gnosi:quick-open-document'],
    ] as const)('forwards %s to the document tabs', (method, event) => {
        let open: (() => void) | undefined;
        window.electronAPI = {
            [method]: (handler: () => void) => { open = handler; return () => { open = undefined; }; },
        };
        const listener = vi.fn();
        const unsubscribe = subscribeAppEvent(event, listener);
        try {
            installDesktopApplicationMenu({ t: key => key, on: vi.fn() });
            if (!open) throw new Error('Missing document handler');
            open();
            expect(listener).toHaveBeenCalledOnce();
        } finally { unsubscribe(); }
    });

    it('connects the native Settings command and language changes', () => {
        let nativeSettingsHandler: (() => void) | undefined;
        const setApplicationMenu = vi.fn().mockResolvedValue(true);
        window.electronAPI = {
            setApplicationMenu,
            onOpenSettings: (handler) => {
                nativeSettingsHandler = handler;
            },
        };
        const i18n = {
            t: (key: string) => key,
            on: vi.fn(),
        };
        const settingsListener = vi.fn();
        const unsubscribe = subscribeAppEvent('open-settings', settingsListener);

        installDesktopApplicationMenu(i18n);
        if (!nativeSettingsHandler) throw new Error('Expected native Settings handler.');
        nativeSettingsHandler();

        expect(settingsListener).toHaveBeenCalledOnce();
        expect(i18n.on).toHaveBeenCalledWith('languageChanged', expect.any(Function));
        expect(setApplicationMenu).toHaveBeenCalledOnce();
        unsubscribe();
    });

    it('closes the active surface on Cmd/Ctrl+W and falls back to closing the window when none is open', () => {
        let nativeCloseTabHandler: (() => void) | undefined;
        const closeWindow = vi.fn().mockResolvedValue(undefined);
        window.electronAPI = {
            setApplicationMenu: vi.fn().mockResolvedValue(true),
            closeWindow,
            onCloseActiveTab: (handler) => {
                nativeCloseTabHandler = handler;
            },
        };
        const i18n = { t: (key: string) => key, on: vi.fn() };
        installDesktopApplicationMenu(i18n);
        if (!nativeCloseTabHandler) throw new Error('Expected native Close Tab handler.');

        const closeTab = vi.fn(() => true);
        const unregister = registerCloseActiveSurface(closeTab);

        nativeCloseTabHandler();
        expect(closeTab).toHaveBeenCalledOnce();
        expect(closeWindow).not.toHaveBeenCalled();

        unregister();
        nativeCloseTabHandler();
        expect(closeWindow).toHaveBeenCalledOnce();
    });
});

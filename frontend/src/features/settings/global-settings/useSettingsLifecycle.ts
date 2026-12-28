import { activityDestination } from '../../../shared/commands/navigationCatalog';
import { canKeyboardScroll } from '../../../shared/hooks/keyboardScroll';
import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { subscribeDocumentEvent, subscribeWindowEvent } from '../../../shared/platform/browser-events';
import type { SettingsState } from './stateTypes';
import type { useSettingsLoaders } from './useSettingsLoaders';
import type { useSettingsModels } from './useSettingsModels';
import type { useSettingsReader } from './useSettingsReader';
import type { useSettingsSocial } from './useSettingsSocial';
import { BUILTIN_PLUGIN_BY_ID } from '../../../shared/plugins/registry';
import { usePlugins } from '../../../shared/plugins/usePlugins';
import { pluginForSettingsTab } from './pluginSettingsNavigation';

type Input = SettingsState & ReturnType<typeof useSettingsLoaders> & ReturnType<typeof useSettingsModels> & ReturnType<typeof useSettingsReader> & ReturnType<typeof useSettingsSocial>;

export function useSettingsLifecycle(state: Input) {
  const loadedSections = useRef(new Set<string>());
  const { initialAgentId } = state;
  const hydratedOpen = useRef(false);
  const [attempt, setAttempt] = useState(0);
  const { loaded: pluginsLoaded, isEnabled } = usePlugins();
  const { activeTab, checkGoogleAuth, configLoadedRef, hydrationGenerationRef, identityLoadedRef, initialPluginId, initialTab, integrationsLoadedRef, isOpen, lastSavedDataRef, loadAiRegistry, loadConfig, loadIdentity, loadIntegrations, loadNewsletterAccount, loadNewsletterSources, loadSocialSettings, loadTablesAndDatabases, setAccountEditorTarget, setActiveTab, setAddAccountType, setAiSection, setAgentEditorTarget, setEditingAccountId, setEditingAgent, setEditingSnippetId, setEditingTableColor, setIsAddingTable, setIsAdvancedOpen, setReaderSection, setSnippetEditorTarget, setTableColorEditorTarget } = state;
  const requestedPluginTab = useEffectEvent(() => (
    initialPluginId && isEnabled(initialPluginId) ? BUILTIN_PLUGIN_BY_ID[initialPluginId]?.settingsTab : undefined
  ));
  useEffect(() => {
    if (!isOpen) return;
    const pluginTab = requestedPluginTab();
    const requestedTab = pluginTab ?? (initialTab === 'newsletters' ? 'reader' : (initialTab ?? 'general'));
    setActiveTab(['automations', 'voice'].includes(requestedTab) ? 'ai' : requestedTab);
    if (requestedTab === 'ai' && initialAgentId) setAiSection('agents');
    else if (requestedTab === 'ai' && state.initialAiSection) setAiSection(state.initialAiSection);
    if (requestedTab === 'automations') setAiSection('automations');
    if (requestedTab === 'voice') setAiSection('voice');
    if (initialTab === 'newsletters') setReaderSection('subscriptions');
    if (['api', 'plugins'].includes(requestedTab) || pluginForSettingsTab(requestedTab) || initialPluginId) {
      setIsAdvancedOpen(true);
    }
  }, [initialAgentId, state.initialAiSection, initialPluginId, initialTab, isOpen, pluginsLoaded, setActiveTab, setAiSection, setIsAdvancedOpen, setReaderSection]);

  useEffect(() => {
    setEditingAgent(null);
    setAgentEditorTarget(null);
    setEditingAccountId(null);
    setAccountEditorTarget(null);
    setEditingTableColor(null);
    setTableColorEditorTarget(null);
    setEditingSnippetId(null);
    setSnippetEditorTarget(null);
    setAddAccountType(null);
    setIsAddingTable(false);
  }, [activeTab, setAccountEditorTarget, setAddAccountType, setAgentEditorTarget, setEditingAccountId, setEditingAgent, setEditingSnippetId, setEditingTableColor, setIsAddingTable, setSnippetEditorTarget, setTableColorEditorTarget]);

  const hydrate = useEffectEvent(() => {
    if (isOpen && hydratedOpen.current) return;
    // StrictMode replays mount effects. Hydrate once per visible opening;
    // closing resets the guard so a later visit still reads fresh documents.
    hydratedOpen.current = isOpen;
    loadedSections.current.clear();
    if (isOpen) {
      const hydrationGeneration = ++hydrationGenerationRef.current;
      configLoadedRef.current = false;
      integrationsLoadedRef.current = false;
      identityLoadedRef.current = false;
      lastSavedDataRef.current = null; // Reset baseline to avoid spurious saves
      state.setHydration('loading');
      void Promise.all([loadConfig(hydrationGeneration), loadIntegrations(hydrationGeneration), loadIdentity(hydrationGeneration)])
        .then(() => {
          if (hydrationGeneration !== hydrationGenerationRef.current) return;
          const ready = configLoadedRef.current && integrationsLoadedRef.current && identityLoadedRef.current;
          state.setHydration(ready ? 'ready' : 'error');
        });
    }
  });
  useEffect(() => { hydrate(); }, [isOpen, attempt]);

  const loadSection = useEffectEvent(() => {
    if (!isOpen) return;
    const once = (key: string, load: () => void): void => {
      if (loadedSections.current.has(key)) return;
      loadedSections.current.add(key);
      load();
    };
    // Shared editable documents above still hydrate together for safe autosave.
    // Auxiliary data belongs to the section that actually displays it.
    if (activeTab === 'ai' || activeTab === 'reader') {
      once('models', () => { void loadAiRegistry(); });
    }
    if (activeTab === 'calendar' || activeTab === 'graph') {
      once('tables', () => { void loadTablesAndDatabases(); });
    }
    if (['calendar', 'contacts', 'mail'].includes(activeTab)) {
      once('google-auth', () => { void checkGoogleAuth(); });
    }
    if (activeTab === 'reader') {
      once('reader', () => {
        void loadNewsletterSources();
        void loadNewsletterAccount();
      });
    }
    if (activeTab === 'social') {
      once('social', () => { void loadSocialSettings(); });
    }
  });
  useEffect(() => { loadSection(); }, [isOpen, activeTab]);

  const refreshAccounts = useEffectEvent(() => { void loadIntegrations(); });
  useEffect(() => {
    if (!isOpen || !['calendar', 'contacts', 'mail'].includes(activeTab)) return;
    // Google finishes in the system browser; returning must reveal the account
    // without reopening Settings or replacing the user's unsaved fields.
    return subscribeWindowEvent('focus', () => { refreshAccounts(); });
  }, [isOpen, activeTab]);

  useEffect(() => {
    if (!isOpen) return;

    const wheelHandler = (e: WheelEvent) => {
      if (e.ctrlKey || e.metaKey) return;
      // There is a nested modal on top (e.g. SchemaConfigModal, ported to the
      // body): defer scrolling to it, don't steal the event toward .settings-main.
      if (document.body.classList.contains('gnosi-modal-open')) return;
      const t = e.target;
      if (!(t instanceof Element)) return;
      const main = t.closest('.settings-main');
      if (!main) return;
      const tag = t.tagName;
      if (tag !== 'SELECT' && tag !== 'INPUT' && tag !== 'TEXTAREA') return;
      if (tag === 'TEXTAREA' && t.scrollHeight > t.clientHeight + 1) return;
      if (main.scrollHeight > main.clientHeight) {
        main.scrollTop += e.deltaY;
        e.preventDefault();
      }
    };

    const keyScrollHandler = (e: KeyboardEvent) => {
      const scrollKeys = ['ArrowDown', 'ArrowUp', 'PageDown', 'PageUp', 'Home', 'End', ' '];
      if (!scrollKeys.includes(e.key)) return;
      // Nested modal open on top: let it handle keyboard scroll itself. Otherwise,
      // this handler (on window, in capture phase) scrolls the background .settings-main
      // and calls preventDefault → the nested modal's handler bails out due to defaultPrevented.
      if (document.body.classList.contains('gnosi-modal-open')) return;

      const ae = document.activeElement;
      if (ae) {
        const tag = ae.tagName;
        if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (ae instanceof HTMLElement && ae.isContentEditable)) {
          return;
        }
      }

      const main = document.querySelector('.settings-main');
      const sidebar = document.querySelector('.settings-sidebar');
      if (!main) return;

      let scrollTarget = main;
      if (sidebar && sidebar.contains(ae)) {
        scrollTarget = sidebar;
      }

      if (!(scrollTarget instanceof HTMLElement) || !canKeyboardScroll(e, scrollTarget)) return;

      const step = 40;
      const pageStep = scrollTarget.clientHeight - 40;

      if (e.key === 'ArrowDown') {
        scrollTarget.scrollTop += step;
        e.preventDefault();
      } else if (e.key === 'ArrowUp') {
        scrollTarget.scrollTop -= step;
        e.preventDefault();
      } else if (e.key === 'PageDown' || (e.key === ' ' && !e.shiftKey)) {
        scrollTarget.scrollTop += pageStep;
        e.preventDefault();
      } else if (e.key === 'PageUp' || (e.key === ' ' && e.shiftKey)) {
        scrollTarget.scrollTop -= pageStep;
        e.preventDefault();
      } else if (e.key === 'Home') {
        scrollTarget.scrollTop = 0;
        e.preventDefault();
      } else if (e.key === 'End') {
        scrollTarget.scrollTop = scrollTarget.scrollHeight;
        e.preventDefault();
      }
    };

    const stopWheel = subscribeDocumentEvent('wheel', wheelHandler, { passive: false, capture: true });
    const stopKeys = subscribeWindowEvent('keydown', keyScrollHandler);

    return () => {
      stopWheel();
      stopKeys();
    };
  }, [isOpen]);
  const retryHydration = () => {
    hydratedOpen.current = false;
    setAttempt(value => value + 1);
  };
  return { retryHydration, activityPath: activityDestination(isEnabled) };
}

import { useSettingsHistory } from './useSettingsHistory';
import { SettingsLink } from '../../../shared/routing/SettingsLink';
import { VisitButtons } from '../../../shared/routing/VisitHistory';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { ModalPortal } from '../../../shared/ui/ModalPortal';
import { detachBotModels } from '../model-comparison/detachBotModels';
import { withBotModel } from '../model-comparison/botModelChoice';
import { ProfileSettingsNavigation } from '../../../shared/ui/settings/ProfileSettingsNavigation';
import { lazy, Suspense, useEffect, useRef, useState } from 'react';
import { AppearancePanel } from './AppearancePanel';
import { HotkeysPanel } from './HotkeysPanel';
import { OfflineSettingsLink } from '../../offline';
import { ConfirmModal } from '../../../shared/ui/dialogs/ConfirmModal';
import { Database } from 'lucide-react';
import { FileText } from 'lucide-react';
import { GeneralPanel } from './GeneralPanel';
import { LanguagePanel } from './LanguagePanel';
import { Image as ImageIcon, Mail } from 'lucide-react';
import { SettingsBackButton } from '../../../shared/ui/settings/SettingsBackButton';
import { pluginConfigurationForSettingsTab, pluginForSettingsTab } from './pluginSettingsNavigation';
import { Section } from '../../../shared/ui/settings/SettingsPrimitives';
import { SettingsSectionTabs } from '../../../shared/ui/settings/SettingsSectionTabs';
import { SettingsSidebar } from './SettingsSidebar';
import { X } from 'lucide-react';
import type { SettingsController } from './useGlobalSettingsController';
import { settingsPanelLoaders } from './settingsPanelLoaders';
import { googleSignInPath } from '../../../shared/api/google-auth';
import { usePluginAISettingsNavigation } from './usePluginAISettingsNavigation';

// Load editors only when their section or dialog is opened.
const AIModelComparisonModal = lazy(() => import('../AIModelComparisonModal'));
const AIUsageHistoryModal = lazy(() => import('../AIUsageHistoryModal'));
const AccountSettings = lazy(settingsPanelLoaders.account);
const MailImagesPanel = lazy(() => import('./MailImagesPanel'));
const AccountsPanel = lazy(settingsPanelLoaders.accounts);
const AiPanel = lazy(settingsPanelLoaders.ai);
const ApiTokensSettings = lazy(settingsPanelLoaders.api);
const AppSidebarSettings = lazy(settingsPanelLoaders.menu);
const FilesystemPickerModal = lazy(() => import('../../../shared/ui/filesystem-picker/FilesystemPickerModal').then(module => ({ default: module.FilesystemPickerModal })));
const GraphPanel = lazy(settingsPanelLoaders.graph);
const IdentityProfile = lazy(settingsPanelLoaders.profile);
const NotificationsPanel = lazy(settingsPanelLoaders.notifications);
const NotionImportSettings = lazy(settingsPanelLoaders.notion);
const PluginsSettings = lazy(settingsPanelLoaders.plugins);
const ReaderPanel = lazy(settingsPanelLoaders.reader);
const SnippetsPanel = lazy(() => import('./SnippetsPanel').then(module => ({ default: module.SnippetsPanel })));
const SocialPanel = lazy(settingsPanelLoaders.social);
const TranslationPanel = lazy(settingsPanelLoaders.translate);
const WorkspacePanel = lazy(settingsPanelLoaders.workspace);

export function GlobalSettingsView({ context }: { context: SettingsController }) {
  const navigateToProfile = usePluginAISettingsNavigation(context);
  const [profileOrigin, setProfileOrigin] = useState<{ tab: string | null; scroll: number; id: string } | null>(null);
  const restoreScroll = useRef<number | null>(null);
  const { initialAgentId } = context;
  const { activeTab, aiRegistry, confirmConfig, draft, googleCalAuthError, handleClose, initialPluginId, isModelComparisonOpen, isOpen, isUsageHistoryOpen, mailSection, panelRef, pickerField, pickerOpen, setActiveTab, setAddAccountType, setConfirmConfig, setDraft, setIsModelComparisonOpen, setIsUsageHistoryOpen, setMailSection, setPickerOpen, sidebarNavigation, t, tn } = context;
  useEffect(() => {
    if (!isOpen || !initialAgentId) return;
    const timer = setTimeout(() => { setProfileOrigin({ tab: null, scroll: 0, id: initialAgentId }); }, 0);
    return () => { clearTimeout(timer); };
  }, [initialAgentId, isOpen]);
  useEffect(() => {
    if (isOpen && activeTab === 'ai') return;
    const timer = setTimeout(() => { setProfileOrigin(null); }, 0);
    return () => { clearTimeout(timer); };
  }, [isOpen, activeTab]);
  const mainRef = useRef<HTMLElement>(null);
  useEffect(() => {
    if (mainRef.current && restoreScroll.current !== null) mainRef.current.scrollTop = restoreScroll.current;
    restoreScroll.current = null;
  }, [activeTab]);
  const openPluginAISettings = (section: 'agents' | 'skills', id?: string) => {
    if (id) setProfileOrigin({ tab: activeTab, scroll: mainRef.current?.scrollTop ?? 0, id });
    navigateToProfile(section, id);
  };
  const backToOrigin = () => {
    if (!profileOrigin) return;
    if (profileOrigin.tab === null) {
      void handleClose();
      return;
    }
    restoreScroll.current = profileOrigin.scroll;
    setActiveTab(profileOrigin.tab);
    setProfileOrigin(null);
  };
  const navigation = useSettingsHistory(context, mainRef, profileOrigin ? backToOrigin : undefined);
  const pluginTab = activeTab === 'ai' ? profileOrigin?.tab ?? activeTab : activeTab;
  return (
    <ModalPortal><SettingsLink.Provider value={navigation.open}><ProfileSettingsNavigation.Provider value={openPluginAISettings}>
      <div className={`settings-overlay ${isOpen ? 'active' : ''}`} />
      <div
        ref={panelRef}
        className={`settings-modal ${isOpen ? 'active' : ''}`}
        role="dialog"
        aria-modal="true"
        aria-labelledby="settings-modal-title"
      >
        {/* X button outside .settings-main so it anchors to the modal and doesn't
                    disappear when the content scrolls. */}
        <button onClick={() => { void handleClose(); }} className="gnosi-close-btn settings-close-btn" aria-label={tn('close_settings')}>
          <X />
        </button>
        <div className="settings-inner">

          {/* SIDEBAR */}
          <SettingsSidebar context={context} navigation={<VisitButtons compact={Boolean(pluginForSettingsTab(activeTab))} back={navigation.back} forward={navigation.forward} />} />

          {/* CONTENT AREA */}
          <main ref={mainRef} className="settings-main gnosi-modal-scroll" tabIndex={0} onPointerDown={event => {
            const target = event.target;
            if (event.button !== 0 || !(target instanceof Element)) return;
            if (target.closest('button, a[href], input, textarea, select, label, summary, [contenteditable]:not([contenteditable="false"]), [role="button"], [role="switch"], [role="checkbox"], [role="combobox"], [role="listbox"], [role="tablist"], [role="tree"], [role="grid"], [role="slider"], [role="spinbutton"], [role="radio"]')) return;
            event.currentTarget.focus({ preventScroll: true });
          }}>
            {context.hydrationFailed && <p role="alert">
              {t('navigation.load_failed')}{' '}
              <button type="button" className="btn-gnosi btn-gnosi-secondary" onClick={context.retryHydration}>{t('common.retry')}</button>
            </p>}
            {/* Custom switches and links also need to wait for the initial snapshot. */}
            <fieldset className="settings-content-wrap" disabled={!context.hydrated} inert={!context.hydrated}
              aria-busy={!context.hydrated && !context.hydrationFailed}
              style={{ border: 0, minInlineSize: 0, width: '100%' }}>
              {context.savingStatus === 'error' && <p role="alert">{t('navigation.save_failed')}</p>}
              {activeTab === 'ai' && profileOrigin ? <button type="button" className="btn-gnosi btn-gnosi-secondary" style={{ marginBottom: 16 }} onClick={backToOrigin}>{t('common.back')}</button> : pluginForSettingsTab(activeTab) && (
                <SettingsBackButton onClick={() => { setActiveTab('plugins'); setAddAccountType(null); }} />
              )}
              <Suspense fallback={<div role="status"><LoadingIndicator announce={false}>{t('common.loading')}</LoadingIndicator></div>}>
                {activeTab === 'hotkeys' && <HotkeysPanel role={context.role} organization={draft.settings.gnosi_mode === 'org'} />}
                {activeTab === 'general' && <OfflineSettingsLink />}

                {/* API I TOKENS (PAT) */}
                {activeTab === 'api' && (
                  <div className="animate-in">
                    <ApiTokensSettings />
                  </div>
                )}

                {/* IDENTITY PROFILE */}
                {activeTab === 'profile' && (
                  <div className="animate-in">
                    <IdentityProfile
                      userName={draft.settings.user_name}
                      setUserName={(val) => { setDraft(prev => ({ ...prev, settings: { ...prev.settings, user_name: typeof val === "function" ? val(prev.settings.user_name) : val } })); }}
                      profile={draft.identity}
                      setProfile={(val) => { setDraft(prev => ({ ...prev, identity: typeof val === "function" ? val(prev.identity) : val })); }}
                    />
                  </div>
                )}

                {/* ACCOUNT (credentials) */}
                {activeTab === 'account' && <AccountSettings />}

                {activeTab === 'menu' && sidebarNavigation && (
                  <div className="animate-in">
                    <AppSidebarSettings {...sidebarNavigation} />
                  </div>
                )}

                {/* GENERAL */}
                <GeneralPanel context={context} />

                {/* WORKSPACE — member management and vault access */}
                {activeTab === 'workspace' && <WorkspacePanel context={context} />}

                {/* LANGUAGE AND REGION */}
                <LanguagePanel context={context} />

                {/* APPEARANCE */}
                <AppearancePanel context={context} />

                {/* Warning: Google token expired (calendars won't load) */}
                {activeTab === 'calendar' && googleCalAuthError && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: '14px', padding: '14px 16px', marginBottom: '16px', borderRadius: '14px', background: 'rgba(245,158,11,0.08)', border: '1px solid rgba(245,158,11,0.3)' }}>
                    <div style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', flex: 1 }}>
                      {t('settings.calendar.google_token_expired') || "El token de Google ha caducat o s'ha revocat. Reconnecta el compte per tornar a carregar els calendaris."}
                    </div>
                    <button
                      onClick={() => { window.location.href = googleSignInPath('calendar'); }}
                      style={{ padding: '8px 16px', fontSize: '0.82rem', borderRadius: '10px', border: 'none', background: 'var(--gnosi-action-bg)', color: 'white', cursor: 'pointer', whiteSpace: 'nowrap', flexShrink: 0 }}
                    >
                      {t('settings.calendar.reconnect_google') || 'Reconnecta Google'}
                    </button>
                  </div>
                )}

                {activeTab === 'mail' && (
                  <SettingsSectionTabs
                    ariaLabel={tn('mail_accounts.sections_label')}
                    activeId={mailSection}
                    onChange={setMailSection}
                    items={[
                      { id: 'accounts', icon: Mail, label: tn('mail_accounts.title') },
                      { id: 'snippets', icon: FileText, label: tn('snippets.title') },
                      { id: 'images', icon: ImageIcon, label: t('mail.images_title') },
                    ]}
                  />
                )}

                {/* CALENDAR, CONTACTS, MAIL */}
                {(activeTab === 'calendar' || activeTab === 'contacts' || (activeTab === 'mail' && mailSection === 'accounts')) && (
                  <AccountsPanel context={context} />
                )}

                {activeTab === 'mail' && mailSection === 'images' && <MailImagesPanel />}

                {/* MAIL SNIPPETS */}
                {activeTab === 'mail' && mailSection === 'snippets' && (
                  <SnippetsPanel context={context} />
                )}

                {/* SOCIAL */}
                {activeTab === 'social' && (
                  <SocialPanel context={context} />
                )}

                {/* READER */}
                {activeTab === 'reader' && (
                  <ReaderPanel context={context} />
                )}

                {/* NOTIFICATIONS */}
                {activeTab === 'notifications' && (
                  <NotificationsPanel />
                )}

                {/* GRAF */}
                {activeTab === 'graph' && (
                  <GraphPanel context={context} />
                )}

                {/* IA */}
                {activeTab === 'ai' && (
                  <AiPanel context={context} focusedProfileId={profileOrigin?.id} />
                )}


                {/* NOTION IMPORT */}
                {activeTab === 'notion' && (
                  <Section title={t('settings.tabs.notion')} icon={Database}>
                    <NotionImportSettings />
                  </Section>
                )}

                {/* PLUGINS */}
                {(pluginTab === 'plugins' || pluginConfigurationForSettingsTab(pluginTab)) && (
                  <div hidden={activeTab === 'ai'}>
                  <PluginsSettings
                    onOpenAISettings={openPluginAISettings}
                    configurationPluginId={pluginConfigurationForSettingsTab(pluginTab)}
                    initialPluginId={initialPluginId}
                    onOpenSettingsTab={(tab) => {
                      if (tab === 'automations') {
                        navigation.open(context.activityPath);
                      } else {
                        setActiveTab(tab);
                      }
                      setAddAccountType(null);
                    }}
                  />
                  </div>
                )}

                {/* TRANSLATION */}
                {activeTab === 'translate' && (
                  <TranslationPanel context={context} />
                )}

              </Suspense>
            </fieldset>
          </main>
        </div>
      </div>
      <Suspense fallback={<div role="status"><LoadingIndicator announce={false}>{t('common.loading')}</LoadingIndicator></div>}>
        {pickerOpen && <FilesystemPickerModal
          isOpen={pickerOpen}
          onClose={() => { setPickerOpen(false); }}
          initialPath={draft.paths[pickerField ?? "null"] || ''}
          mode="folder"
          onSelect={(path) => {
            setDraft(prev => ({
              ...prev,
              paths: { ...prev.paths, [pickerField ?? "null"]: path }
            }));
            setPickerOpen(false);
          }}
          preferNative={true}
        />}
      </Suspense>


      <ConfirmModal
        isOpen={confirmConfig.isOpen}
        onClose={() => { setConfirmConfig(prev => ({ ...prev, isOpen: false })); }}
        onConfirm={confirmConfig.onConfirm}
        title={confirmConfig.title}
        message={confirmConfig.message}
        isDestructive={true}
      />

      <Suspense fallback={<div role="status"><LoadingIndicator announce={false}>{t('common.loading')}</LoadingIndicator></div>}>
        {isModelComparisonOpen && <AIModelComparisonModal
          isOpen={isModelComparisonOpen}
          bots={draft.ai.agents} skillCatalog={context.aiResources.skills} skillCatalogStatus={context.aiResources.loading ? 'loading' : context.aiResources.error ? 'error' : 'ready'} principalId={draft.ai.active_agent_id} saveStatus={context.savingStatus}
          onModelsDetached={routes => { context.setEditingAgent(current => current ? detachBotModels(current, routes, aiRegistry) : current); setDraft(prev => ({ ...prev, ai: { ...prev.ai,
            agents: prev.ai.agents.map(bot => detachBotModels(bot, routes, aiRegistry)),
          } })); }}
          onAssignModel={(id, provider, model) => {
            context.setEditingAgent(current => current?.id === id ? withBotModel({ ...current, id }, provider, model, aiRegistry) : current);
            setDraft(prev => ({ ...prev, ai: { ...prev.ai,
            agents: prev.ai.agents.map(bot => bot.id === id ? withBotModel(bot, provider, model, aiRegistry) : bot),
          } })); }}
          onConfigureBot={id => { setIsModelComparisonOpen(false); openPluginAISettings('agents', id); context.setEditingAgent(draft.ai.agents.find(bot => bot.id === id) ?? null); }}
          onClose={() => { setIsModelComparisonOpen(false); }}
        />}

        {isUsageHistoryOpen && <AIUsageHistoryModal
          isOpen={isUsageHistoryOpen}
          onClose={() => { setIsUsageHistoryOpen(false); }}
          activeModels={aiRegistry}
        />}
      </Suspense>

    </ProfileSettingsNavigation.Provider></SettingsLink.Provider></ModalPortal>
  );
}

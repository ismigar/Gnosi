import { useMediaQuery } from '../../../shared/hooks/useMediaQuery';
import { pluginForSettingsTab } from './pluginSettingsNavigation';
import { ChevronDown } from 'lucide-react';
import { ChevronRight } from 'lucide-react';
import { Globe } from 'lucide-react';
import { Bell, Keyboard, KeyRound, PanelLeft, Puzzle, UserCog } from 'lucide-react';
import { Palette } from 'lucide-react';
import { Settings as SettingsIcon } from 'lucide-react';
import { SettingsNavGroup } from './SettingsNavigation';
import { Share2 } from 'lucide-react';
import { SidebarItem } from './SettingsNavigation';
import { User } from 'lucide-react';
import { Users } from 'lucide-react';
import type { SettingsController } from './useGlobalSettingsController';

type Props = { navigation?: React.ReactNode; context: Pick<SettingsController, 'activeTab' | 'isAdvancedOpen' | 'isOpen' | 'setActiveTab' | 'setAddAccountType' | 'setIsAdvancedOpen' | 'sidebarNavigation' | 't'> };

export function SettingsSidebar({ context, navigation }: Props) {
  const compact = useMediaQuery('(max-width: 700px)');
  const { activeTab, isAdvancedOpen, setActiveTab, setAddAccountType, setIsAdvancedOpen, sidebarNavigation, t } = context;
  return (<aside className="settings-sidebar gnosi-modal-scroll">
    <div className="settings-sidebar-header">
      {navigation}
      <div className="settings-sidebar-brand">
        <div className="settings-section-icon-wrap">
          <SettingsIcon size={20} strokeWidth={2} />
        </div>
        <h2 id="settings-modal-title" className="settings-sidebar-title">{t('settings.title')}</h2>
      </div>

    </div>

    {compact ? (
      <select className="gnosi-input" aria-label={t('settings.title')}
        value={activeTab}
        onChange={event => {
          const tab = event.currentTarget.value;
          setActiveTab(tab);
          setIsAdvancedOpen(tab === 'plugins' || tab === 'api');
          setAddAccountType(null);
        }}>
        {pluginForSettingsTab(activeTab) && <option hidden value={activeTab}>{t('settings.tabs.plugins')}</option>}
        {['general', 'appearance', 'hotkeys', 'notifications', 'menu', 'language',
          'profile', 'account', 'workspace', 'graph', 'plugins', 'api']
          .filter(tab => tab !== 'menu' || sidebarNavigation)
          .map(tab => <option key={tab} value={tab}>{t(`settings.tabs.${tab}`)}</option>)}
      </select>
    ) : <div className="settings-sidebar-nav">
      <SettingsNavGroup label={t('settings.navigation.basic')}>
        <SidebarItem id="general" icon={SettingsIcon} label={t('settings.tabs.general') || 'General'} active={activeTab === 'general'} onClick={() => { setActiveTab('general'); setAddAccountType(null); }} />
        <SidebarItem id="appearance" icon={Palette} label={t('settings.tabs.appearance') || 'Aparença'} active={activeTab === 'appearance'} onClick={() => { setActiveTab('appearance'); setAddAccountType(null); }} />
        <SidebarItem id="hotkeys" icon={Keyboard} label={t('settings.tabs.hotkeys')} active={activeTab === 'hotkeys'} onClick={() => { setActiveTab('hotkeys'); setAddAccountType(null); }} />
        <SidebarItem id="notifications" icon={Bell} label={t('settings.tabs.notifications', 'Notifications')} active={activeTab === 'notifications'} onClick={() => { setActiveTab('notifications'); setAddAccountType(null); }} />
        {sidebarNavigation && <SidebarItem id="menu" icon={PanelLeft} label={t('settings.tabs.menu', 'Menú')} active={activeTab === 'menu'} onClick={() => { setActiveTab('menu'); setAddAccountType(null); }} />}
        <SidebarItem id="language" icon={Globe} label={t('settings.tabs.language') || 'Idioma i Regió'} active={activeTab === 'language'} onClick={() => { setActiveTab('language'); setAddAccountType(null); }} />
        <SidebarItem id="profile" icon={User} label={t('settings.tabs.profile', 'Assistant profile')} active={activeTab === 'profile'} onClick={() => { setActiveTab('profile'); setAddAccountType(null); }} />
        <SidebarItem id="account" icon={UserCog} label={t('settings.tabs.account', 'Account details')} active={activeTab === 'account'} onClick={() => { setActiveTab('account'); setAddAccountType(null); }} />
        <SidebarItem id="workspace" icon={Users} label={t('settings.tabs.workspace') || 'Workspace'} active={activeTab === 'workspace'} onClick={() => { setActiveTab('workspace'); setAddAccountType(null); }} />
        <SidebarItem id="graph" icon={Share2} label={t('settings.tabs.graph') || 'Grafe'} active={activeTab === 'graph'} onClick={() => { setActiveTab('graph'); setAddAccountType(null); }} />
      </SettingsNavGroup>

      <section className="settings-sidebar-group settings-sidebar-group--advanced">
        <button
          type="button"
          className="settings-sidebar-group__toggle gnosi-sidebar-section-title"
          aria-expanded={isAdvancedOpen}
          onClick={() => { setIsAdvancedOpen(isOpen => !isOpen); }}
        >
          <span>{t('settings.navigation.advanced')}</span>
          {isAdvancedOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
        </button>
        {isAdvancedOpen && (
          <div className="settings-sidebar-group__content">
            <SidebarItem id="plugins" icon={Puzzle} label={t('settings.tabs.plugins', 'Plugins')} active={activeTab === 'plugins' || Boolean(pluginForSettingsTab(activeTab))} onClick={() => { setActiveTab('plugins'); setAddAccountType(null); }} />
            <SidebarItem id="api" icon={KeyRound} label={t('settings.tabs.api', { defaultValue: 'API i tokens' })} active={activeTab === 'api'} onClick={() => { setActiveTab('api'); setAddAccountType(null); }} />
          </div>
        )}
      </section>
    </div>}

  </aside>);
}

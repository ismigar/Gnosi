import { writeStorage, themeKey, mailDarkBodyKey } from './settingsStorage';
import { dispatchWindowEvent } from '../../../shared/platform/browser-events';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';
import { Monitor } from 'lucide-react';
import { Palette } from 'lucide-react';
import { Section } from '../../../shared/ui/settings/SettingsPrimitives';
import type { SettingsController } from './useGlobalSettingsController';
import { CustomAppearancePanel } from './CustomAppearancePanel';

import './appearance.css';

type Props = { context: Pick<SettingsController, 'activeTab' | 'draft' | 'mailDarkBody' | 'setDraft' | 'setMailDarkBody' | 'tn'> };

export function AppearancePanel({ context }: Props) {
  const { activeTab, draft, mailDarkBody, setDraft, setMailDarkBody, tn } = context;
  return (activeTab === 'appearance' && (
    <Section title={tn('appearance.section_title')} icon={Palette}>
      <div className="settings-theme-options">
        {[
          { id: 'light', label: tn('appearance.theme_light'), bg: '#ffffff' },
          { id: 'dark', label: tn('appearance.theme_dark'), bg: '#000000' },
          { id: 'system', label: tn('appearance.theme_system'), bg: 'linear-gradient(135deg, #fff 50%, #000 50%)' }
        ].map(opt => (
          <button key={opt.id} className="settings-theme-option" aria-pressed={draft.settings.theme === opt.id} type="button" onClick={() => {
            setDraft({ ...draft, settings: { ...draft.settings, theme: opt.id } });
            // Wire the selector into the theme engine (useTheme / index.html bootstrap
            // read the persisted 'db-theme' key and react to 'db-theme-changed').
            writeStorage(themeKey, opt.id);
            emitAppEvent('db-theme-changed');
          }}>
            <span className="settings-theme-sample" style={{ background: opt.bg }}>
              <Monitor size={24} color={opt.id === 'light' ? '#64748b' : '#94a3b8'} />
            </span>
            {opt.label}
          </button>
        ))}
      </div>

      <div className="settings-preference-row">
        <div style={{ flex: 1 }}>
          <div className="settings-label">{tn('appearance.reduce_fx_title')}</div>
          <div className="settings-desc">{tn('appearance.reduce_fx_desc')}</div>
        </div>
        <GnosiToggle
          active={draft.settings.reduce_animations}
          label={tn('appearance.reduce_fx_title')}
          onChange={() => { setDraft({ ...draft, settings: { ...draft.settings, reduce_animations: !draft.settings.reduce_animations } }); }}
        />
      </div>

      <div className="settings-preference-row">
        <div style={{ flex: 1 }}>
          <div className="settings-label">{tn('appearance.mail_dark_title')}</div>
          <div className="settings-desc">{tn('appearance.mail_dark_desc')}</div>
        </div>
        <GnosiToggle
          active={mailDarkBody}
          label={tn('appearance.mail_dark_title')}
          onChange={() => {
            const next = !mailDarkBody;
            setMailDarkBody(next);
            try { writeStorage(mailDarkBodyKey, next ? '1' : '0'); } catch {
              // Storage can be unavailable in restricted browser contexts.
            }
            try { dispatchWindowEvent(new Event('gnosi-mail-dark-body-changed')); } catch {
              // The event target may be unavailable while the modal unmounts.
            }
          }}
        />
      </div>
      <CustomAppearancePanel />
    </Section>
  ));
}

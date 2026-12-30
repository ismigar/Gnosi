import { writeStorage, themeKey } from './settingsStorage';
import { writeMailBodyTheme } from '../../../shared/theme/mailBodyTheme';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';
import { Monitor } from 'lucide-react';
import { Palette } from 'lucide-react';
import { Section } from '../../../shared/ui/settings/SettingsPrimitives';
import type { SettingsController } from './useGlobalSettingsController';
import { CustomAppearancePanel } from './CustomAppearancePanel';

import './appearance.css';

type Props = { context: Pick<SettingsController, 'activeTab' | 'draft' | 'mailBodyTheme' | 'setDraft' | 'setMailBodyTheme' | 'tn'> };

export function AppearancePanel({ context }: Props) {
  const { activeTab, draft, mailBodyTheme, setDraft, setMailBodyTheme, tn } = context;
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

      <div className="settings-preference-row flex-wrap" style={{ display: 'flex', alignItems: 'center', gap: '1rem' }}>
        <div style={{ flex: '1 1 14rem' }}>
          <label className="settings-label" htmlFor="mail-body-theme">{tn('appearance.mail_dark_title')}</label>
          <div className="settings-desc" id="mail-body-theme-help">{tn('appearance.mail_dark_desc')}</div>
        </div>
        <select
          aria-describedby="mail-body-theme-help"
          className="gnosi-select"
          id="mail-body-theme"
          style={{ width: 'auto', maxWidth: '100%' }}
          value={mailBodyTheme}
          onChange={(event) => {
            const next = event.target.value;
            if (next !== 'auto' && next !== 'light' && next !== 'dark') return;
            if (writeMailBodyTheme(next)) setMailBodyTheme(next);
          }}
        >
          <option value="auto">{tn('appearance.mail_theme_auto')}</option>
          <option value="light">{tn('appearance.theme_light')}</option>
          <option value="dark">{tn('appearance.theme_dark')}</option>
        </select>
      </div>
      <CustomAppearancePanel />
    </Section>
  ));
}

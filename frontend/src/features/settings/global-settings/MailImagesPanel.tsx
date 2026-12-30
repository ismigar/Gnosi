import { Image as ImageIcon, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useMailImagePreferences } from '../../../shared/hooks/useMailImagePreferences';
import { FormGroup, GnosiToggle, Section } from '../../../shared/ui/settings/SettingsPrimitives';

export default function MailImagesPanel() {
  const { t } = useTranslation();
  const { automatic, senders, failed, setAutomatic, setSender } = useMailImagePreferences();
  return (
    <Section title={t('mail.images_title')} icon={ImageIcon}>
      <FormGroup horizontal label={t('mail.images_automatic')} description={t('mail.images_description')}>
        <GnosiToggle active={automatic} label={t('mail.images_automatic')} onChange={() => { setAutomatic(!automatic); }} />
      </FormGroup>
      {failed && <p role="alert" className="settings-desc">{t('mail.images_save_failed')}</p>}
      <div className="settings-label">{t('mail.images_senders')}</div>
      <p className="settings-desc">{t('mail.images_scope')}</p>
      {senders.length > 0 && (
        <ul className="divide-y divide-[var(--border-primary)]">
          {senders.map(item => (
            <li key={JSON.stringify([item.account, item.sender])} className="flex flex-wrap items-center gap-3 py-3">
              <div className="flex-1 min-w-0 [overflow-wrap:anywhere]">
                <div className="settings-label">{item.sender}</div>
                <div className="settings-desc">{item.account}</div>
              </div>
              <button type="button" className="btn-gnosi btn-gnosi-secondary" aria-label={t('mail.images_forget', { ...item })} onClick={() => { setSender(item, false); }}>
                <X size={14} />{t('mail.images_remove')}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

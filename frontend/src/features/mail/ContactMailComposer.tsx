import { useTranslation } from 'react-i18next';
import { useIntegrations } from '../../shared/api/useIntegrationsData';
import MailComposer from './components/MailComposer';
import { buildMailAccountCatalog } from './page/mailPageModel';

export default function ContactMailComposer({ to, close }: { to: string; close: () => void }) {
  const { t } = useTranslation();
  const { data, isLoading } = useIntegrations();
  const catalog = buildMailAccountCatalog(data ?? {});
  if (!catalog.identities.length) {
    return <div className="p-6">
      <p>{isLoading ? t('common.loading', 'Loading…') : t('contacts.configure_mail', 'Connect a mail account in Settings to send messages.')}</p>
      <button type="button" className="gnosi-button gnosi-button--secondary" onClick={close}>{t('common.back', 'Back')}</button>
    </div>;
  }
  return <MailComposer account={catalog.defaultAccount} accounts={catalog.identities}
    initialTo={to} onClose={close} onSent={close} />;
}

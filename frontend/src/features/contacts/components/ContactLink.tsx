import { PhoneCall, Send } from 'lucide-react';
import { useTranslation } from 'react-i18next';

interface Props {
  kind: 'email' | 'phone';
  value: string;
  compose?: (email: string) => void;
}

export function ContactLink({ kind, value, compose }: Props) {
  const { t } = useTranslation();
  const email = kind === 'email';
  const address = value.trim();
  const number = address.replace(/[\s().-]/g, '');
  if (email && address.toLowerCase() === 'no-email@placeholder.local') return null;
  if (email ? !/^[^\s@,;<>?&#]+@[^\s@,;<>?&#]+$/.test(address) : !/^\+?\d{1,15}$/.test(number)) {
    return <span>{address}</span>;
  }
  const action = email ? t('contacts.send_email', 'Send email') : t('contacts.call', 'Call');
  return (
    <a className="inline-flex min-w-0 items-center gap-2 text-sm text-[var(--gnosi-link)] underline underline-offset-4 [overflow-wrap:anywhere]"
      href={email ? `mailto:${address}` : `tel:${number}`}
      target={email ? undefined : '_blank'} rel="noreferrer"
      aria-label={`${action} · ${address}`} title={action}
      onClick={event => {
        if (email && compose) {
          event.preventDefault();
          compose(address);
        }
      }}>
      {email ? <Send size={16} className="shrink-0" /> : <PhoneCall size={16} className="shrink-0" />}
      {address}
    </a>
  );
}

import { SquarePen } from 'lucide-react';
import { useTranslation } from 'react-i18next';


export function MailComposeButton({ onCompose }: { readonly onCompose: () => unknown }) {
  const { t } = useTranslation();
  const label = t('mail.compose', 'Compose');
  return (
    <button
      aria-label={label}
      className="grid size-10 shrink-0 place-items-center rounded-xl bg-[var(--gnosi-action-bg)] text-white hover:brightness-95 pointer-coarse:size-11"
      onClick={onCompose}
      title={label}
      type="button"
    >
      <SquarePen aria-hidden="true" size={19} />
    </button>
  );
}

import { SquarePen } from 'lucide-react';
import { useTranslation } from 'react-i18next';


export function MailComposeButton({ onCompose }: { readonly onCompose: () => unknown }) {
  const { t } = useTranslation();
  const label = t('mail.compose', 'Compose');
  return (
    <button
      aria-label={label}
      className="relative grid size-9 shrink-0 place-items-center rounded-[10px] bg-[var(--gnosi-action-bg)] text-white hover:brightness-95 pointer-coarse:after:absolute pointer-coarse:after:-inset-1"
      onClick={onCompose}
      title={label}
      type="button"
    >
      <SquarePen aria-hidden="true" size={17} />
    </button>
  );
}

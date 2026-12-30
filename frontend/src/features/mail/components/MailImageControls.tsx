import { Image as ImageIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';

interface Props {
  readonly sender?: string;
  readonly loaded: boolean;
  readonly failed: boolean;
  readonly onLoad: () => void;
  readonly onRemember: () => void;
}

export function MailImageControls({ sender, loaded, failed, onLoad, onRemember }: Props) {
  const { t } = useTranslation();
  if (loaded && !sender && !failed) return null;
  return (
    <div className="mb-3 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-lg bg-[var(--bg-secondary)] px-3 py-2 text-xs text-[var(--text-secondary)]">
      {!loaded && (
        <>
          <div className="flex items-start gap-2 w-full">
            <ImageIcon className="mt-0.5 shrink-0" size={15} />
            <span>{t('mail.images_privacy')}</span>
          </div>
          <button type="button" className="shrink-0 rounded-lg bg-[var(--sidebar-item-active)] px-3 py-1.5 font-bold text-[var(--gnosi-blue)] hover:opacity-80" onClick={onLoad}>
            {t('mail.images_load')}
          </button>
        </>
      )}
      {sender && (
        <button type="button" className="min-w-0 text-start py-1.5 font-semibold text-[var(--gnosi-blue)] hover:underline [overflow-wrap:anywhere]" onClick={onRemember}>
          {t('mail.images_always', { sender })}
        </button>
      )}
      {failed && <span role="alert">{t('mail.images_save_failed')}</span>}
    </div>
  );
}

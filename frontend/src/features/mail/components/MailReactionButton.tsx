import { SmilePlus } from 'lucide-react';
import { useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { MailPopup } from './MailPopup';
import { mailReactions } from './mailReactions';
import type { MessageReaction } from './useMailReactions';

interface Props {
  readonly reaction: MessageReaction;
}

export function MailReactionButton({ reaction }: Props) {
  const { t } = useTranslation();
  const { email, to, status, send } = reaction;
  const sending = status === 'sending';
  const sent = sending ? null : status;
  const [anchor, setAnchor] = useState<DOMRect | null>(null);
  const trigger = useRef<HTMLButtonElement>(null);

  const close = () => {
    setAnchor(null);
    trigger.current?.focus({ preventScroll: true });
  };

  const label = sent ? t('mail.reaction_sent', { emoji: sent }) : t('mail.react');
  return (
    <>
      <button
        aria-expanded={Boolean(anchor)}
        aria-haspopup="dialog"
        aria-label={label}
        className="me-2 flex size-9 shrink-0 items-center justify-center rounded-xl text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] hover:text-[var(--gnosi-blue)]"
        disabled={sending || Boolean(sent)}
        onClick={(event) => {
          event.currentTarget.focus({ preventScroll: true });
          setAnchor(event.currentTarget.getBoundingClientRect());
        }}
        ref={trigger}
        title={label}
        type="button"
      >
        {sending ? <BusySpinner /> : sent ?? <SmilePlus size={17} />}
      </button>
      {anchor && createPortal(
        <MailPopup
          className="mail-reaction"
          label={t('mail.react')}
          onClose={close}
          style={{
            left: Math.max(12, Math.min(anchor.right - 292, window.innerWidth - 304)),
            top: Math.max(8, Math.min(anchor.bottom + 4, window.innerHeight - 228)),
          }}
        >
          <div className="px-2 text-xs text-[var(--text-secondary)]">
            <div>{t('mail.from_label')} <bdi>{email}</bdi></div>
            <div>{t('mail.to_label')} <bdi className="font-semibold text-[var(--text-primary)]">{to}</bdi></div>
          </div>
          <div className="mail-reaction__choices">
            {mailReactions.map(([name, emoji]) => (
              <button
                aria-label={t(`mail.reaction_${name}`)}
                key={name}
                onClick={() => { close(); void send(emoji); }}
                title={t(`mail.reaction_${name}`)}
                type="button"
              >{emoji}</button>
            ))}
          </div>
          <p className="px-2 pb-1 text-xs text-[var(--text-secondary)]">{t('mail.reaction_hint')}</p>
        </MailPopup>, document.body,
      )}
    </>
  );
}

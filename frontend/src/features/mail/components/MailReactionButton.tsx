import { SmilePlus } from 'lucide-react';
import { useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { MailSubmissionError, replyMailMultipart } from '../../../shared/api/mail-specialized';
import { toast } from '../../../shared/notifications/toast';
import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { MailPopup } from './MailPopup';
import { mailReactions, type MailReaction } from './mailReactions';

interface Props {
  readonly email: string;
  readonly expanded: boolean;
  readonly folder: string;
  readonly messageId: string;
  readonly sender: string;
}

function singleMailbox(sender: string): string | null {
  const address = /^[^<>@\r\n]*<([^<>]+)>$/.exec(sender.trim())?.[1] ?? sender.trim();
  return /^[\w.!#$%&'*+/=?^_`{|}~-]+@[\w.-]+$/.test(address) ? address : null;
}

export function MailReactionButton({ email, expanded, folder, messageId, sender }: Props) {
  const { t } = useTranslation();
  const to = singleMailbox(sender);
  const [anchor, setAnchor] = useState<DOMRect | null>(null);
  const [sent, setSent] = useState<MailReaction | null>(null);
  const [sending, setSending] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const submitted = useRef(false);

  // Keep the pending/sent state when the user collapses and reopens this card.
  if (!expanded && !sent && !sending) return null;
  if (!to || !email || !messageId || to.toLowerCase() === email.toLowerCase()
    || (messageId.startsWith('imap_') && !folder)) return null;

  const close = () => {
    setAnchor(null);
    trigger.current?.focus({ preventScroll: true });
  };

  const send = async (emoji: MailReaction) => {
    if (submitted.current) return;
    submitted.current = true;
    setSending(true);
    close();
    const form = new FormData();
    form.set('to', to);
    // This is also the standalone HTML fallback for clients without reactions.
    form.set('body', '<span data-gnosi-reaction="1">' + emoji + '</span>');
    try {
      const result = await replyMailMultipart(messageId, email, folder, form);
      if (result.status !== 'success') throw new MailSubmissionError('unknown');
      setSent(emoji);
      toast.success(t('mail.reaction_sent', { emoji }));
    } catch (error) {
      submitted.current = false;
      toast.error(error instanceof MailSubmissionError
        ? t(error.reason === 'in_progress' ? 'mail.send_in_progress' : 'mail.reaction_unknown')
        : t('mail.send_error'));
    } finally {
      setSending(false);
    }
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
                onClick={() => { void send(emoji); }}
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

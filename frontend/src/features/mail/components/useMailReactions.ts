import { useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { MailSubmissionError, replyMailMultipart } from '../../../shared/api/mail-specialized';
import { toast } from '../../../shared/notifications/toast';
import { mailContentVersion } from '../mailIdentity';
import type { MailReaction } from './mailReactions';
import type { MailViewerMessage } from './mailViewerTypes';

type ReactionStatus = 'sending' | MailReaction | undefined;

export interface MessageReaction {
  readonly key: string;
  readonly email: string;
  readonly to: string;
  readonly status: ReactionStatus;
  readonly send: (emoji: MailReaction) => Promise<void>;
}

function singleMailbox(sender: string): string | null {
  if (/[\r\n]/.test(sender)) return null;
  const text = sender.trim();
  const named = /^([^<>]*)<([^<>]+)>$/.exec(text);
  const name = named?.[1]?.trim() ?? '';
  const address = named?.[2]?.trim() ?? text;
  // Graph and IMAP can return a decoded display name without quotes. A
  // standalone @ in that name is not an address. Refuse an extra mailbox
  // or a list prefix, except for quoted names and an exact repeated address.
  const quoted = /^"(?:[^"\\]|\\.)*"$/.test(name);
  const extraMailbox = /[^\s,;:@]@[^\s,;:@]/.test(name) || (name.includes('@') && /[,;:]/.test(name));
  if (extraMailbox && !quoted && name.toLowerCase() !== address.toLowerCase()) return null;
  return /^[\w.!#$%&'*+/=?^_`{|}~-]+@[\w.-]+$/.test(address) ? address : null;
}

// A pending conversation lookup may replace the inbox row with its All Mail
// counterpart. Keep delivery state on the open thread, keyed by the actual
// reply target, so that a remounted card cannot submit the same reaction twice.
export function useMailReactions() {
  const { t } = useTranslation();
  const submitted = useRef(new Set<string>());
  const [statuses, setStatuses] = useState<Record<string, ReactionStatus>>({});

  return (content: MailViewerMessage, email: string, folder: string, sender: string): MessageReaction | null => {
    const to = singleMailbox(sender);
    if (!to || !content.id || to.toLowerCase() === email.toLowerCase()
      || (content.id.startsWith('imap_') && !folder)) return null;

    const key = JSON.stringify([email.toLowerCase(), folder, content.id, mailContentVersion(content), to.toLowerCase()]);
    const update = (status: ReactionStatus) => { setStatuses(prev => ({ ...prev, [key]: status })); };
    const send = async (emoji: MailReaction) => {
      if (submitted.current.has(key)) return;
      submitted.current.add(key);
      update('sending');
      const form = new FormData();
      form.set('to', to);
      form.set('body', '<span data-gnosi-reaction="1">' + emoji + '</span>');
      try {
        const result = await replyMailMultipart(content.id, email, folder, form);
        if (result.status !== 'success') throw new MailSubmissionError('unknown');
      } catch (error) {
        submitted.current.delete(key);
        update(undefined);
        toast.error(error instanceof MailSubmissionError
          ? t(error.reason === 'in_progress' ? 'mail.send_in_progress' : 'mail.reaction_unknown')
          : t('mail.send_error'));
        return;
      }
      update(emoji);
      toast.success(t('mail.reaction_sent', { emoji }));
    };
    return { key, email, to, status: statuses[key], send };
  };
}

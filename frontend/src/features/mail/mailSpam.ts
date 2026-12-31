import { fetchMailFolders, moveMailMessage, spamMailMessage } from '../../shared/api/mail';
import { currentRequestContext } from '../../shared/api/request-context';
import type { MailViewerMessage } from './components/mailViewerTypes';
import { changeMailCounts } from './mailChanges';

export async function saveMailSpam(
  mail: MailViewerMessage, email: string, spam: boolean, activeFolder?: string | null,
): Promise<void> {
  const scope = currentRequestContext();
  if (mail.source !== 'imap' && mail.source !== 'microsoft') {
    await spamMailMessage(mail.id, email, spam);
    return;
  }
  let target = spam ? 'SPAM' : 'INBOX';
  if (mail.source === 'imap') {
    if (!mail.imap_uid || !mail.imap_folder) throw new Error('Missing IMAP location');
    if (spam) {
      // Match the exact name before the special-use fallback, like the IMAP list provider.
      const { folders } = await fetchMailFolders(email);
      const candidates = folders.filter(folder => folder.type === 'Spam');
      const junk = candidates.find(folder => folder.name === 'SPAM') ?? candidates[0];
      if (!junk?.name) throw new Error('Missing IMAP spam folder');
      target = junk.name;
    }
  }
  if (JSON.stringify(scope) !== JSON.stringify(currentRequestContext())) throw new Error('Mailbox context changed');
  await changeMailCounts(email, mail, 'move', () => moveMailMessage(mail.id, email, {
    imap_folder: mail.imap_folder,
    imap_uid: mail.imap_uid,
    target_folder: target,
  }), activeFolder, scope);
}

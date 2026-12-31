import { isSameMailMessageContent, mailContentVersion, mailMessageIdentity } from '../mailIdentity';
import type { MailViewerMessage } from './mailViewerTypes';
import { isSpamMail } from './mailViewerModel';

// Match a single mailbox. Never trust a display name, part of a domain or a list.
function mailbox(from: string | null | undefined): string | undefined {
  if (!from || /[\r\n]/.test(from)) return undefined;
  const header = from.trim();
  const address = /^(?:"[^"<>]*"|[^"<>@,;:]*)\s*<([^<>]+)>$/.exec(header)?.[1]?.trim() ?? header;
  return /^[^\s<>@,;:"()]+@[^\s<>@,;:"()]+$/.test(address) ? address.toLowerCase() : undefined;
}

function junkFolder(name?: string | null) {
  const folder = name?.trim().toLowerCase().split(/[/.\\]/).at(-1);
  return /^(?:junk(?: ?e-?mail| mail)?|spam|bulk(?: mail)?|correu brossa|correo no deseado|courrier indésirable)$/.test(folder ?? '');
}

function isJunk(message: MailViewerMessage) {
  return isSpamMail(message) || message.type?.toLowerCase() === 'spam'
    || message.category?.toLowerCase() === 'spam' || junkFolder(message.imap_folder);
}

function accountKey(mail: MailViewerMessage, fallback?: string | null) {
  return (mail.account || mail.account_email || fallback || '').trim().toLowerCase();
}

function warningKeys(mail: MailViewerMessage, account: string) {
  const version = mailContentVersion(mail);
  const keys = [mailMessageIdentity(mail, account)];
  if (version && account) keys.push(JSON.stringify(['content', account, version]));
  return keys;
}

// Keep positive evidence for the lifetime of the Mail page. Both readers
// check the identity of each expanded message, including Gmail aliases.
export function createMailImageWarnings() {
  const warnings = new Map<string, Set<string>>();
  const listeners = new Set<(account: string) => void>();
  let destination: { remember: typeof remember; forAccount: typeof forAccount } | undefined;
  function remember(messages: readonly MailViewerMessage[]): void {
    if (destination) {
      destination.remember(messages);
      return;
    }
    const changed = new Set<string>();
    for (const row of messages) {
      for (const message of [row, ...(row.thread_messages ?? [])]) {
        if (!isJunk(message)) continue;
        const account = accountKey(message, accountKey(row));
        const ids = warnings.get(account) ?? new Set<string>();
        const previous = ids.size;
        warningKeys(message, account).forEach(id => ids.add(id));
        if (previous !== ids.size) {
          warnings.set(account, ids);
          changed.add(account);
        }
      }
    }
    changed.forEach(account => { listeners.forEach(listener => { listener(account); }); });
  }
  function subscribe(mail: MailViewerMessage, listener: () => void) {
    const account = accountKey(mail);
    const update = (key: string) => { if (account === key) listener(); };
    listeners.add(update);
    return () => { listeners.delete(update); };
  }
  function forAccount(mail: MailViewerMessage): ReadonlySet<string> | undefined {
    if (destination) return destination.forAccount(mail);
    return warnings.get(accountKey(mail));
  }
  function include(account: string, ids: ReadonlySet<string>) {
    const known = warnings.get(account) ?? new Set<string>();
    const previous = known.size;
    ids.forEach(id => known.add(id));
    if (known.size !== previous) {
      warnings.set(account, known);
      listeners.forEach(listener => { listener(account); });
    }
  }
  // Pending startup thread checks still hold these callbacks when Mail
  // takes over. Forward both reads and writes to the live page from now on.
  function handOffTo(target: { include: typeof include; remember: typeof remember; forAccount: typeof forAccount }) {
    destination = target;
    warnings.forEach((ids, account) => { target.include(account, ids); });
    warnings.clear();
  }
  return { forAccount, remember, subscribe, include, handOffTo };
}

interface MailImageView {
  readonly imageWarnings?: ReadonlySet<string>;
  readonly selected?: MailViewerMessage | null;
  readonly latest?: MailViewerMessage | null;
  readonly main?: boolean;
  readonly activeFolder?: string | null;
  readonly threadError?: boolean;
}

export function messageImageContext(header: MailViewerMessage, content: MailViewerMessage, view: MailImageView = {}) {
  // A Gmail conversation can replace the selected inbox row with an All Mail
  // alias. Keep the original sender and junk evidence for this message only.
  const sources = [content, header];
  // Refreshes can change the list header while the message body is in flight.
  // Neither an old selection nor a sparse refresh can erase a known warning.
  for (const row of [view.selected, view.latest]) {
    if (!row) continue;
    if (view.main) sources.push(row);
    for (const local of row.thread_messages ?? []) {
      if (isSameMailMessageContent(local, content, content.account || content.account_email)) sources.push(local);
    }
  }
  const account = accountKey(content, accountKey(header, view.selected && accountKey(view.selected)));
  const { imageWarnings } = view;
  const warned = imageWarnings && sources.some(item =>
    warningKeys(item, account).some(id => imageWarnings.has(id)));
  const sender = mailbox(sources.find(item => item.sender)?.sender);
  const agrees = sources.every(item => !item.sender || mailbox(item.sender) === sender);
  return {
    sender: agrees ? sender : undefined,
    manualOnly: view.threadError || junkFolder(view.activeFolder) || sources.some(isJunk) || Boolean(warned),
  };
}

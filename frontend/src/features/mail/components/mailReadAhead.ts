import { fetchMailMessage } from '../../../shared/api/mail';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { canUseMailBody, mailContentVersion, tryMailMessageIdentity } from '../mailIdentity';
import type { MailViewerMessage } from './mailViewerTypes';

interface Pending {
  readonly key: string;
  readonly abort: AbortController;
  readonly result: Promise<MailViewerMessage | null>;
  readonly expires: number;
}

// A single, short-lived body read. No read flag, conversation or image requests.
// Require a versioned provider row. A UID by itself can be reused by the server.
function target(message: MailViewerMessage) {
  const identity = tryMailMessageIdentity(message);
  const version = mailContentVersion(message);
  const email = message.account || message.account_email;
  if (!identity || !email || !version || message.is_spam || message.category?.toLowerCase() === 'spam'
    || message.type !== 'Received'
    || (message.source !== 'imap' && message.source !== 'microsoft')) return null;
  return { key: JSON.stringify([identity, message.id, version]), email, version };
}

export function createMailReadAhead() {
  let pending: Pending | null = null;
  const clear = () => {
    pending?.abort.abort();
    pending = null;
  };
  function prepare(message: MailViewerMessage, scope: RequestContext) {
    const next = target(message);
    const current = currentRequestContext();
    if (!next || current.userId !== scope.userId || current.userEmail !== scope.userEmail
      || current.vaultId !== scope.vaultId || current.workspaceId !== scope.workspaceId) return;
    if (pending?.key === next.key && pending.expires > Date.now()) return;
    clear();
    const abort = new AbortController();
    const result = fetchMailMessage(message.id, {
      email: next.email, folder: message.imap_folder || undefined,
    }, abort.signal).then(data => {
      if (abort.signal.aborted || mailContentVersion(data) !== next.version
        || !canUseMailBody(message, data, next.version, next.email)) return null;
      return JSON.stringify(data).length <= 1024 * 1024 ? data : null;
    }).catch(() => null);
    pending = { abort, key: next.key, result, expires: Date.now() + 60_000 };
  }
  function take(message: MailViewerMessage) {
    if (!pending) return null;
    if (pending.key !== target(message)?.key || pending.expires <= Date.now()) {
      clear();
      return null;
    }
    const match = pending;
    pending = null;
    return match;
  }
  return { clear, prepare, take };
}

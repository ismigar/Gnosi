import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { openBrowserWindow } from '../../../shared/platform/browser-events';
import type { createMailImageWarnings } from '../components/mailImagePolicy';
import type { MailViewerMessage } from '../components/mailViewerTypes';

export interface ReaderSelection {
  readonly scope: string;
  readonly mail: MailViewerMessage;
  readonly imageWarnings?: ReadonlySet<string>;
  readonly activeFolder: string | null;
}

export function readerScope({ userId, userEmail, workspaceId, vaultId }: RequestContext) {
  return JSON.stringify([userId, userEmail, workspaceId, vaultId]);
}

export function readerChannel(token: string) {
  return new BroadcastChannel('gnosi-mail-reader-' + token);
}

// Transfer the selection only to the new same-origin reader. The URL and
// history contain neither mailbox coordinates nor message content.
export function openMailReaderWindow(
  mail: MailViewerMessage,
  activeFolder: string | null,
  warnings: ReturnType<typeof createMailImageWarnings> & { readonly scope: string },
  onRead: () => void,
) {
  const token = crypto.randomUUID();
  const { scope } = warnings;
  if (scope !== readerScope(currentRequestContext())) return;
  const channel = readerChannel(token);
  let read = false;
  const snapshot = () => ({ scope, imageWarnings: warnings.forAccount(mail) });
  const unsubscribe = warnings.subscribe(mail, () => {
    if (readerScope(currentRequestContext()) === scope) channel.postMessage(snapshot());
  });
  const close = () => { clearTimeout(timeout); unsubscribe(); channel.close(); };
  const timeout = setTimeout(close, 30_000);
  channel.onmessage = ({ data }: MessageEvent<unknown>) => {
    if (readerScope(currentRequestContext()) !== scope) { close(); return; }
    if (data === 'ready') {
      clearTimeout(timeout);
      channel.postMessage({ ...snapshot(), mail, activeFolder } satisfies ReaderSelection);
    } else if (data === 'read' && !read) {
      read = true;
      onRead();
    } else if (data === 'closed') close();
  };
  const url = new URL(window.location.href);
  if (url.protocol === 'app:') url.pathname = '/index.html';
  url.search = '';
  url.hash = 'mail-reader=' + token;
  openBrowserWindow(url.href, '_blank', 'popup,noopener,noreferrer,width=900,height=780');
}

import { fetchMailThread } from '../../../shared/api/mail';
import { currentMailImagePreferences } from '../../../shared/hooks/useMailImagePreferences';
import { isSameMailMessageContent, mailContentVersion } from '../mailIdentity';
import { mailImageFrame, mailImageKey, type MailImageCache } from './mailImageCache';
import { createMailImageLoader } from './mailImageLoader';
import type { SpareImageSlot } from './mailReadAhead';
import { type createMailImageWarnings, messageImageContext } from './mailImagePolicy';
import { buildMailHtmlDocument } from './mailViewerModel';
import type { MailViewerMessage } from './mailViewerTypes';

export function prepareMailImages(cache: MailImageCache,
  warningsFor?: (row: MailViewerMessage) => ReadonlySet<string> | undefined,
  startup?: ReturnType<typeof createMailImageWarnings>) {
  return async (row: MailViewerMessage, detail: MailViewerMessage, signal: AbortSignal,
    spare?: SpareImageSlot, queued = () => true) => {
    const email = detail.account || detail.account_email || row.account || row.account_email;
    if (!warningsFor || !email || !detail.body_html || !/<img\b/i.test(detail.body_html)) return;
    const account = email.trim().toLowerCase();
    const folder = detail.imap_folder || row.imap_folder;
    const { scope } = currentMailImagePreferences();
    const headers: MailViewerMessage[] = [row];
    function authorizedSender() {
      if (signal.aborted) return undefined;
      const prefs = currentMailImagePreferences();
      if (prefs.scope !== scope) return undefined;
      const view = { main: true, selected: row, imageWarnings: warningsFor?.(row) };
      const { sender } = messageImageContext(row, detail, view);
      if (!sender) return undefined;
      // A saved sender alone must never trigger a request at app launch.
      const permitted = startup ? prefs.automatic
        : prefs.senders.some(item => item.account === account && item.sender === sender);
      if (!permitted) return undefined;
      for (const header of headers) {
        const policy = messageImageContext(header, detail, view);
        if (policy.manualOnly || policy.sender !== sender) return undefined;
      }
      return sender;
    }
    const sender = authorizedSender();
    if (!sender) return;
    const sources = new Set<string>();
    buildMailHtmlDocument(detail.body_html, {
      email, folder, messageId: detail.id, themeCss: '',
      registerRemoteSource(source) {
        if (sources.size < 8) sources.add(source);
        return 'deferred';
      },
    });
    const frame = mailImageFrame(scope, account, folder, detail.id, mailContentVersion(detail));
    const keyFor = (source: string) => mailImageKey(frame, sender, source);
    if (![...sources].some(source => !cache.get(keyFor(source)))) return;
    if (detail.thread_id && detail.thread_id !== detail.id) {
      const thread = await fetchMailThread(detail.thread_id, email, signal);
      if (signal.aborted) return;
      const matching: MailViewerMessage[] = thread.messages.filter(item => isSameMailMessageContent(item, detail, email));
      if (!matching.length) return;
      startup?.remember(matching.map(item => ({ ...item, account: item.account || item.account_email || email })));
      headers.push(...matching);
    }
    if (authorizedSender() !== sender) return;
    const load = createMailImageLoader(signal, cache);
    const remaining = sources.values();
    async function worker() {
      while (queued() && authorizedSender() === sender) {
        const next = remaining.next();
        if (next.done) return;
        const source = next.value;
        const key = keyFor(source);
        if (cache.get(key)) continue;
        try {
          await load(source, key, async (blob, owner) => {
            if (authorizedSender() !== sender) return;
            const bitmap = await createImageBitmap(blob);
            bitmap.close();
            if (!owner.aborted && authorizedSender() === sender) cache.set(key, blob, !queued());
          });
        } catch {
          // A failed preview leaves the normal reader's recovery action available.
        }
      }
    }
    await Promise.all([worker(), sources.size > 1 ? spare?.(worker) : undefined]);
  };
}

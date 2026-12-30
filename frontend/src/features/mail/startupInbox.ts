import { fetchMailMessages, type MailMessages } from '../../shared/api/mail';
import { queryClient } from '../../shared/api/query-client';
import { currentRequestContext, type RequestContext } from '../../shared/api/request-context';
import { currentMailImagePreferences, subscribeMailImagePreferences } from '../../shared/hooks/useMailImagePreferences';
import { readStorage } from '../../shared/platform/browser-storage';
import { subscribeMailboxChanges } from './mailEvents';
import { accountKey, hiddenAccountsKey, mailIntegrations } from './page/mailboxQueries';
import { buildMailAccountCatalog } from './page/mailPageModel';
import { mailContentVersion, mailMessageIdentity } from './mailIdentity';
import { createMailImageCache } from './components/mailImageCache';
import { createMailImageWarnings } from './components/mailImagePolicy';
import { prepareMailImages } from './components/prepareMailImages';
import type { MailViewerMessage } from './components/mailViewerTypes';
import { createMailReadAhead } from './components/mailReadAhead';
import {
  accountEmails, buildMailListQuery, DEFAULT_MAIL_LIST_CONFIG, deduplicateMailListMessages,
  enabledMailAccounts, processMailListMessages, threadMailListMessages,
} from './components/mail-list/mailListModel';

type Pages = Map<string, Promise<MailMessages | null>>;
interface Inbox {
  key: string;
  ahead: ReturnType<typeof createMailReadAhead>;
  imageCache: ReturnType<typeof createMailImageCache>;
  imageKeys: Set<string>;
  warnings: ReturnType<typeof createMailImageWarnings>;
  detach: (owner?: AbortSignal) => Pages | undefined;
}

let inbox: Inbox | undefined;

function inboxKey(scope: RequestContext, emails: readonly string[]) {
  return JSON.stringify([scope.workspaceId, scope.vaultId, scope.userId, scope.userEmail, emails]);
}

function imageKey(row: MailViewerMessage) {
  return JSON.stringify([mailMessageIdentity(row), row.id, mailContentVersion(row)]);
}

// Transfer pending requests, too. The list claims them only after React commits
// the matching account selection. Folder changes then own cancellation as usual.
export function createMailQueue(warnings?: ReturnType<typeof createMailImageWarnings>) {
  let ahead = createMailReadAhead();
  let imageCache = createMailImageCache();
  let warm = prepareMailImages(imageCache, warnings?.forAccount);
  return {
    get ahead() { return ahead; },
    get imageCache() { return imageCache; },
    get warm() { return warm; },
    claim: (emails: readonly string[], signal: AbortSignal) => {
      if (!inbox || inbox.key !== inboxKey(currentRequestContext(), emails)) return;
      ahead.clear();
      imageCache.clear();
      const { imageKeys } = inbox;
      ahead = inbox.ahead;
      imageCache = inbox.imageCache;
      if (warnings) inbox.warnings.handOffTo(warnings);
      const senders = prepareMailImages(imageCache, warnings?.forAccount);
      const automatic = prepareMailImages(imageCache, warnings?.forAccount, warnings);
      // Continue incomplete work only for messages from the launch window.
      warm = (row, ...args) => imageKeys.has(imageKey(row)) && currentMailImagePreferences().automatic
        ? automatic(row, ...args) : senders(row, ...args);
      return inbox.detach(signal);
    },
  };
}

export async function prepareInbox(scope: RequestContext, signal: AbortSignal, active: () => boolean) {
  const document = await queryClient.query(mailIntegrations(scope));
  if (!active()) return;
  const { accounts, selectedAccount } = buildMailAccountCatalog(document);
  const hidden = readStorage(hiddenAccountsKey) ?? [];
  const visible = accounts.filter(account =>
    !hidden.includes(accountKey(account)) && (!selectedAccount || accountKey(selectedAccount) === accountKey(account)));
  const emails = accountEmails(null, enabledMailAccounts(visible));
  if (!emails.length) return;

  const key = inboxKey(scope, emails);
  const ahead = createMailReadAhead();
  let requests = new AbortController();
  const pages: Pages = new Map();
  let started = 0;
  let refreshTimer: ReturnType<typeof setTimeout> | undefined;
  let partialTimer: ReturnType<typeof setTimeout> | undefined;
  const imageCache = createMailImageCache();
  const warnings = createMailImageWarnings();
  const automatic = prepareMailImages(imageCache, warnings.forAccount, warnings);
  const entry: Inbox = { key, ahead, imageCache, imageKeys: new Set(), warnings, detach };
  inbox?.detach();
  inbox = entry;

  // Keep speculative bodies and decoded bytes in memory for at most one
  // minute unless the matching inbox adopts them.
  function cancelImages() {
    ahead.resetImages();
    entry.imageKeys.clear();
  }
  const stopPreferences = subscribeMailImagePreferences(() => {
    cancelImages();
    imageCache.clear();
  });
  const expire = () => { detach(); };
  const timeout = setTimeout(expire, 60_000);
  signal.addEventListener('abort', expire, { once: true });
  const unsubscribe = subscribeMailboxChanges(() => {
    requests.abort();
    // Recheck the new headers, retaining validated bytes for unchanged
    // versions only. A flag update must not trigger another remote open.
    cancelImages();
    pages.clear();
    clearTimeout(refreshTimer);
    clearTimeout(partialTimer);
    refreshTimer = setTimeout(() => { load(true); }, 400);
  });

  function detach(owner?: AbortSignal) {
    if (inbox !== entry) return;
    inbox = undefined;
    signal.removeEventListener('abort', expire);
    clearTimeout(timeout);
    clearTimeout(refreshTimer);
    clearTimeout(partialTimer);
    unsubscribe?.();
    stopPreferences();
    if (!owner) {
      ahead.clear();
      imageCache.clear();
    }
    // Older bodies can still match by version, but flags and headers need a refresh.
    if (!owner || Date.now() - started > 15_000) {
      requests.abort();
      return;
    }
    owner.addEventListener('abort', () => { requests.abort(); }, { once: true });
    return pages;
  }

  function load(force: boolean) {
    if (inbox !== entry || !active()) return;
    started = Date.now();
    requests = new AbortController();
    const batch = requests.signal;
    const loading = () => inbox === entry && !batch.aborted && active();
    const remaining = [...emails];
    const results = new Map<string, MailMessages>();
    async function next() {
      while (remaining.length && loading()) {
        const email = remaining.shift();
        if (!email) return;
        const page = fetchMailMessages(buildMailListQuery(email, 'INBOX', null, { force: force || undefined }), batch)
          .then(result => result.error ? null : result).catch(() => null);
        pages.set(email, page);
        const result = await page;
        if (result && loading()) {
          results.set(email, result);
          // One unavailable account must not stall every other inbox.
          clearTimeout(partialTimer);
          partialTimer = setTimeout(() => { prepare(false); }, 250);
        }
      }
    }
    function prepare(complete: boolean) {
      if (!loading()) return;
      const summaries = emails.flatMap(email => results.get(email)?.messages ?? []);
      warnings.remember(summaries);
      const rows = deduplicateMailListMessages(summaries, { collapseInternetCopies: selectedAccount === null });
      const sorted = processMailListMessages(rows, {
        folder: 'INBOX', activeTagId: null, activeView: null, config: DEFAULT_MAIL_LIST_CONFIG,
        messageTags: {}, searchQuery: '', unreadOnly: false,
      });
      if (sorted.length) void import('./components/MailViewer').catch(() => undefined);
      const first = threadMailListMessages(sorted).slice(0, 10);
      // A later account can displace an entire partial page. Wait for the
      // combined order before contacting any external image origin.
      const images = complete && currentMailImagePreferences().automatic;
      if (images) first.forEach(row => { entry.imageKeys.add(imageKey(row)); });
      ahead.prepare(first, scope, images ? automatic : undefined);
    }
    void Promise.all(emails.slice(0, 3).map(next)).then(() => {
      if (inbox !== entry || batch.aborted) return;
      clearTimeout(partialTimer);
      prepare(true);
    }).catch(expire);
  }
  load(false);
}

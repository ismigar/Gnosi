import { fetchMailMessages, type MailMessages } from '../../shared/api/mail';
import { queryClient } from '../../shared/api/query-client';
import { currentRequestContext, type RequestContext } from '../../shared/api/request-context';
import { readStorage } from '../../shared/platform/browser-storage';
import { subscribeMailboxChanges } from './mailEvents';
import { accountKey, hiddenAccountsKey, mailIntegrations } from './page/mailboxQueries';
import { buildMailAccountCatalog } from './page/mailPageModel';
import { createMailReadAhead } from './components/mailReadAhead';
import {
  accountEmails, buildMailListQuery, DEFAULT_MAIL_LIST_CONFIG, deduplicateMailListMessages,
  enabledMailAccounts, processMailListMessages, threadMailListMessages,
} from './components/mail-list/mailListModel';

type Pages = Map<string, Promise<MailMessages | null>>;
interface Inbox {
  key: string;
  ahead: ReturnType<typeof createMailReadAhead>;
  detach: (owner?: AbortSignal) => Pages | undefined;
}

let inbox: Inbox | undefined;

function inboxKey(scope: RequestContext, emails: readonly string[]) {
  return JSON.stringify([scope.workspaceId, scope.vaultId, scope.userId, scope.userEmail, emails]);
}

// Transfer pending requests, too. The list claims them only after React commits
// the matching account selection. Folder changes then own cancellation as usual.
export function createMailQueue() {
  let ahead = createMailReadAhead();
  return {
    get ahead() { return ahead; },
    claim(this: void, emails: readonly string[], signal: AbortSignal) {
      if (!inbox || inbox.key !== inboxKey(currentRequestContext(), emails)) return;
      ahead.clear();
      ahead = inbox.ahead;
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
  const entry: Inbox = { key, ahead, detach };
  inbox?.detach();
  inbox = entry;

  // The reader alone handles remote content. Only headers and the safe body
  // window live here, in memory, for at most one minute without a consumer.
  const expire = () => { detach(); };
  const timeout = setTimeout(expire, 60_000);
  signal.addEventListener('abort', expire, { once: true });
  const unsubscribe = subscribeMailboxChanges(() => {
    requests.abort();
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
    if (!owner) ahead.clear();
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
    const remaining = [...emails];
    const results = new Map<string, MailMessages>();
    async function next() {
      while (remaining.length && inbox === entry && !batch.aborted && active()) {
        const email = remaining.shift();
        if (!email) return;
        const page = fetchMailMessages(buildMailListQuery(email, 'INBOX', null, { force: force || undefined }), batch)
          .then(result => result.error ? null : result).catch(() => null);
        pages.set(email, page);
        const result = await page;
        if (result && inbox === entry && !batch.aborted) {
          results.set(email, result);
          // One unavailable account must not stall every other inbox.
          clearTimeout(partialTimer);
          partialTimer = setTimeout(prepare, 250);
        }
      }
    }
    function prepare() {
      if (inbox !== entry || batch.aborted || !active()) return;
      const rows = deduplicateMailListMessages(emails.flatMap(email => results.get(email)?.messages ?? []),
        { collapseInternetCopies: selectedAccount === null });
      const sorted = processMailListMessages(rows, {
        folder: 'INBOX', activeTagId: null, activeView: null, config: DEFAULT_MAIL_LIST_CONFIG,
        messageTags: {}, searchQuery: '', unreadOnly: false,
      });
      if (sorted.length) void import('./components/MailViewer').catch(() => undefined);
      ahead.prepare(threadMailListMessages(sorted).slice(0, 10), scope);
    }
    void Promise.all(emails.slice(0, 3).map(next)).then(() => {
      if (inbox !== entry || batch.aborted) return;
      clearTimeout(partialTimer);
      prepare();
    }).catch(expire);
  }
  load(false);
}

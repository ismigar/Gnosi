import {
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from 'react';

import {
  fetchMailMessages,
  type MailMessages,
} from '../../../../shared/api/mail';
import { currentRequestContext } from '../../../../shared/api/request-context';
import { subscribeAppEvent } from '../../../../shared/platform/app-events';
import { subscribeMailboxChanges } from '../../mailEvents';
import {
  purgeMailListCacheMessages,
  readMailListCache,
  writeMailListCache,
} from './mailListCache';
import {
  accountEmails,
  buildMailListQuery,
  deduplicateMailListMessages,
  enabledMailAccounts,
  filterOutMailThread,
  mailListCacheKey,
} from './mailListModel';
import { MailPreload } from '../useMailPreload';
import { observeMailRemovals, pendingRemovals } from '../../mailChanges';
import { mailMessageIdentity } from '../../mailIdentity';
import type { MailIdentityMessage } from '../../mailIdentity';
import type { MailAccount, MailListMessage } from './mailListTypes';


interface UseMailListDataOptions {
  readonly account: MailAccount | null;
  readonly accountsLoading: boolean;
  readonly accounts: readonly MailAccount[];
  readonly category: string | null;
  readonly folder: string | null;
  readonly listRefreshToken: number;
  readonly readMail: MailIdentityMessage | null;
  readonly removedMail: MailIdentityMessage | null;
  readonly searchQuery: string;
}


interface FetchMessagesOptions {
  readonly force?: boolean;
}


type NumberByAccount = Record<string, number>;
type TokenByAccount = Record<string, string | null>;
type MessageMemoryCache = Record<string, MailListMessage[]>;


const EMPTY_MAIL_MESSAGES: MailMessages = {
  messages: [],
  next_page_token: null,
  total: 0,
};


export function markMailReadInList(
  messages: readonly MailListMessage[],
  target: MailIdentityMessage,
): MailListMessage[] {
  const identity = mailMessageIdentity(target);
  return messages.map((message) => (
    mailMessageIdentity(message) === identity
      ? { ...message, is_read: true }
      : message
  ));
}


function applyStarChanges(rows: MailListMessage[], changes: ReadonlyMap<string, boolean>): MailListMessage[] {
  if (changes.size === 0) return rows;
  return rows.map(row => {
    const starred = changes.get(mailMessageIdentity(row));
    return starred === undefined || row.is_starred === starred ? row : { ...row, is_starred: starred };
  });
}


// Apply only confirmations received since this particular list request
// started. A subsequent refresh must still honour changes on other devices.
function listChanges() {
  return { stars: new Map<string, boolean>(), read: new Set<string>(), removed: [] as MailIdentityMessage[] };
}

function reconcileRows(rows: MailListMessage[], changes: ReturnType<typeof listChanges>) {
  const starred = applyStarChanges(rows, changes.stars);
  const updated = changes.read.size ? starred.map(row => (
    !row.is_read && changes.read.has(mailMessageIdentity(row)) ? { ...row, is_read: true } : row
  )) : starred;
  return changes.removed.reduce(filterOutMailThread, updated);
}

export function useMailListData({
  account,
  accountsLoading,
  accounts,
  category,
  folder,
  listRefreshToken,
  readMail,
  removedMail,
  searchQuery,
}: UseMailListDataOptions) {
  const claimInbox = useContext(MailPreload)?.queue.claim;
  const normalizedSearch = searchQuery.trim();
  const [search, setSearch] = useState(normalizedSearch);
  const enabledAccounts = useMemo(() => enabledMailAccounts(accounts), [accounts]);
  const emails = useMemo(
    () => accountEmails(account, enabledAccounts),
    [account, enabledAccounts],
  );
  const cacheKey = useMemo(
    () => mailListCacheKey(emails, folder, category, search),
    [category, emails, folder, search],
  );
  const [rows, setMessages] = useState<MailListMessage[]>([]);
  // Keep the authoritative rows intact until the provider confirms the action.
  // A refresh while pending must neither resurrect the row nor destroy rollback data.
  const removalScope = JSON.stringify(currentRequestContext());
  const [pending, setPending] = useState(() => pendingRemovals(removalScope));
  const messages = useMemo(() => pending.reduce(
    (current, removal) => filterOutMailThread(current, removal.message), rows,
  ), [rows, pending]);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [unavailableAccounts, setUnavailableAccounts] = useState<ReadonlySet<string>>(() => new Set());
  const unavailableAccountCount = unavailableAccounts.size;
  const [pageTokens, setPageTokens] = useState<TokenByAccount>({});
  const [offsets, setOffsets] = useState<NumberByAccount>({});
  const [totals, setTotals] = useState<NumberByAccount>({});
  // An aggregate load republishes earlier accounts whenever a later one settles.
  // Replay only changes confirmed during that load, never over a fresh refresh.
  const loadingChanges = useRef(listChanges());
  const messageCacheRef = useRef<MessageMemoryCache>({});
  const fetchAbortRef = useRef<AbortController | null>(null);
  const loadMoreAbortRef = useRef<AbortController | null>(null);
  const unavailableAccountsRef = useRef(new Set<string>());
  const unavailablePagesRef = useRef(new Set<string>());

  useEffect(() => {
    if (normalizedSearch === search) return undefined;
    const timer = setTimeout(() => { setSearch(normalizedSearch); }, 250);
    return () => { clearTimeout(timer); };
  }, [normalizedSearch, search]);

  const fetchMessages = useCallback((options: FetchMessagesOptions = {}): void => {
    fetchAbortRef.current?.abort();
    loadMoreAbortRef.current?.abort();
    loadMoreAbortRef.current = null;
    setLoadingMore(false);
    const abortController = new AbortController();
    fetchAbortRef.current = abortController;
    const confirmed = listChanges();
    loadingChanges.current = confirmed;
    setPageTokens({});
    setOffsets({});
    setTotals({});
    unavailableAccountsRef.current.clear();
    unavailablePagesRef.current.clear();
    setUnavailableAccounts(new Set());
    if (emails.length === 0) {
      setMessages([]);
      setLoading(accountsLoading);
      return;
    }

    const stale = messageCacheRef.current[cacheKey]
      || (!options.force && readMailListCache(cacheKey));
    const staleMessages = Array.isArray(stale) ? stale : undefined;
    if (staleMessages && !options.force) {
      setMessages(staleMessages);
      setLoading(false);
      setSyncing(true);
    } else {
      setLoading(true);
    }

    const settledResults = new Map<string, MailMessages>();
    const staleByAccount = new Map<string, MailListMessage[]>();
    const unscopedStale: MailListMessage[] = [];
    for (const message of staleMessages ?? []) {
      const messageAccount = message.account?.trim();
      if (!messageAccount) {
        unscopedStale.push(message);
        continue;
      }
      const accountMessages = staleByAccount.get(messageAccount) ?? [];
      accountMessages.push(message);
      staleByAccount.set(messageAccount, accountMessages);
    }
    let settledCount = 0;

    const publishResult = (
      email: string,
      result: MailMessages,
      unavailable: boolean,
    ): void => {
      if (abortController.signal.aborted) return;
      settledResults.set(email, result);
      settledCount += 1;
      if (unavailable) unavailableAccountsRef.current.add(email);
      else unavailableAccountsRef.current.delete(email);
      const unavailableCount = unavailableAccountsRef.current.size;
      const newTokens: TokenByAccount = {};
      const newOffsets: NumberByAccount = {};
      const newTotals: NumberByAccount = {};
      const scopedMessages = emails.flatMap((accountEmail) => {
        const accountResult = settledResults.get(accountEmail);
        if (!accountResult) return staleByAccount.get(accountEmail) ?? [];
        newTokens[accountEmail] = accountResult.next_page_token;
        newTotals[accountEmail] = accountResult.total;
        newOffsets[accountEmail] = accountResult.messages.length;
        if (unavailableAccountsRef.current.has(accountEmail) && accountResult.messages.length === 0) {
          return staleByAccount.get(accountEmail) ?? [];
        }
        return accountResult.messages;
      });
      const visibleMessages = (
        settledCount < emails.length || unavailableCount > 0
      ) ? [...scopedMessages, ...unscopedStale] : scopedMessages;
      setPageTokens(newTokens);
      setOffsets(newOffsets);
      setTotals(newTotals);
      setUnavailableAccounts(new Set(unavailableAccountsRef.current));

      const merged = reconcileRows(deduplicateMailListMessages(
        visibleMessages,
        { collapseInternetCopies: account === null },
      ), confirmed);
      messageCacheRef.current[cacheKey] = merged;
      writeMailListCache(cacheKey, merged);
      setMessages(merged);
      setLoading(false);
      setSyncing(settledCount < emails.length);
    };

    const startup = !options.force && folder === 'INBOX' && !category && !search
      ? claimInbox?.(emails, abortController.signal) : undefined;
    emails.forEach((email) => {
      const fetchPage = () => fetchMailMessages(buildMailListQuery(
        email,
        folder,
        category,
        { force: options.force, search },
      ), abortController.signal);
      const pending = startup?.get(email);
      const page = pending ? pending.then(result => {
        abortController.signal.throwIfAborted();
        return result ?? fetchPage();
      }) : fetchPage();
      void page.then((result) => {
        publishResult(email, result, Boolean(result.error));
      }).catch(() => {
        if (abortController.signal.aborted) return;
        publishResult(email, EMPTY_MAIL_MESSAGES, true);
      });
    });
  }, [account, accountsLoading, cacheKey, category, claimInbox, emails, folder, search]);

  const hasMore = emails.some((email) => (
    !unavailableAccounts.has(email) && (Boolean(pageTokens[email])
    || Boolean(totals[email] && (offsets[email] ?? 0) < (totals[email] ?? 0)))
  ));

  const loadMore = useCallback((retryEmails?: readonly string[]): void => {
    if (loading || syncing || loadingMore || loadMoreAbortRef.current) return;
    const initialRetries = new Set((retryEmails ?? []).filter(email => (
      unavailableAccountsRef.current.has(email) && !unavailablePagesRef.current.has(email)
    )));
    const requestedEmails = (retryEmails ?? emails).filter(email => (
      emails.includes(email)
      && (retryEmails !== undefined || !unavailableAccountsRef.current.has(email))
      && (initialRetries.has(email) || Boolean(pageTokens[email])
        || Boolean(totals[email] && (offsets[email] ?? 0) < (totals[email] ?? 0)))
    ));
    if (requestedEmails.length === 0) return;
    const abortController = new AbortController();
    loadMoreAbortRef.current = abortController;
    const confirmed = listChanges();
    loadingChanges.current = confirmed;
    setLoadingMore(true);
    let pending = requestedEmails.length;
    const unavailable = (email: string): void => {
      if (abortController.signal.aborted) return;
      unavailableAccountsRef.current.add(email);
      if (!initialRetries.has(email)) unavailablePagesRef.current.add(email);
      setUnavailableAccounts(new Set(unavailableAccountsRef.current));
    };
    requestedEmails.forEach(email => {
      const initialRetry = initialRetries.has(email);
      const token = initialRetry ? null : pageTokens[email];
      const offset = initialRetry ? 0 : offsets[email] ?? 0;
      void fetchMailMessages(buildMailListQuery(
        email,
        folder,
        category,
        { force: initialRetry || undefined, offset, pageToken: token, search },
      ), abortController.signal).then(result => {
        if (abortController.signal.aborted) return;
        if (result.error) {
          unavailable(email);
          return;
        }
        if ((result.messages.length === 0 && (result.next_page_token || result.total > offset))
          || (token && token === result.next_page_token)) {
          unavailable(email);
          return;
        }
        unavailableAccountsRef.current.delete(email);
        unavailablePagesRef.current.delete(email);
        setUnavailableAccounts(new Set(unavailableAccountsRef.current));
        setPageTokens(current => ({ ...current, [email]: result.next_page_token }));
        setOffsets(current => ({ ...current, [email]: offset + result.messages.length }));
        setTotals(current => ({ ...current, [email]: result.total }));
        const incoming = reconcileRows(result.messages, confirmed);
        setMessages(current => {
          const retained = initialRetry ? current.filter(message => (
            (message.account || message.account_email)?.trim().toLocaleLowerCase()
              !== email.trim().toLocaleLowerCase()
          )) : current;
          return deduplicateMailListMessages(
            [...retained, ...incoming],
            { collapseInternetCopies: account === null },
          );
        });
      }).catch(() => {
        unavailable(email);
      }).finally(() => {
        if (abortController.signal.aborted) return;
        pending -= 1;
        if (pending === 0) {
          loadMoreAbortRef.current = null;
          setLoadingMore(false);
        }
      });
    });
  }, [account, category, emails, folder, loading, loadingMore, offsets, pageTokens, search, syncing, totals]);

  const retryUnavailable = useCallback((): void => {
    loadMore([...unavailableAccountsRef.current]);
  }, [loadMore]);

  const fetchRef = useRef(fetchMessages);
  useEffect(() => {
    fetchRef.current = fetchMessages;
  }, [fetchMessages]);

  // Switching accounts remounts this list. Apply confirmed removals to its
  // own fallback before a failed refresh can restore a discarded draft.
  const scope = JSON.stringify(currentRequestContext());
  useLayoutEffect(() => subscribeAppEvent('mail-drafts-changed', change => {
    if (change.scope !== scope || !emails.some(email => change.accounts.includes(email.trim().toLowerCase()))) return;
    if (change.removedIdentities.length) {
      const removed = new Set(change.removedIdentities);
      const retain = (message: MailListMessage) => !removed.has(mailMessageIdentity(message));
      for (const [key, cached] of Object.entries(messageCacheRef.current)) {
        messageCacheRef.current[key] = cached.filter(retain);
      }
      if (folder === change.folder) setMessages(current => current.filter(retain));
    }
    if (folder === change.folder) fetchMessages({ force: true });
  }), [scope, emails, folder, fetchMessages]);

  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!active) return;
      setMessages((current) => (
        messageCacheRef.current[cacheKey] ? current : []
      ));
      fetchRef.current();
    });
    return () => {
      active = false;
      fetchAbortRef.current?.abort();
      loadMoreAbortRef.current?.abort();
    };
  }, [account, accounts, accountsLoading, cacheKey]);

  useEffect(() => subscribeMailboxChanges(email => {
    if (email && !emails.some(address => address.toLowerCase() === email.toLowerCase())) return;
    messageCacheRef.current = Object.fromEntries(
      Object.entries(messageCacheRef.current).filter(([key]) => key !== cacheKey),
    );
    fetchRef.current({ force: true });
  }), [cacheKey, emails]);

  useEffect(() => {
    if (!removedMail) return;
    setMessages((current) => {
      Object.entries(messageCacheRef.current).forEach(([key, cached]) => {
        messageCacheRef.current[key] = filterOutMailThread(cached, removedMail);
      });
      purgeMailListCacheMessages([removedMail]);
      return filterOutMailThread(current, removedMail);
    });
  }, [removedMail]);

  const starScope = JSON.stringify(currentRequestContext());
  useEffect(() => subscribeAppEvent('gnosi-mail-star-changed', change => {
    if (change.scope !== starScope) return;
    loadingChanges.current.stars.set(change.identity, change.starred);
    const changes = new Map([[change.identity, change.starred]]);
    const updateStar = (rows: MailListMessage[]) => applyStarChanges(rows, changes);
    for (const [key, cached] of Object.entries(messageCacheRef.current)) {
      const updated = updateStar(cached);
      if (updated.some((row, index) => row !== cached[index])) {
        messageCacheRef.current[key] = updated;
        writeMailListCache(key, updated);
      }
    }
    setMessages(updateStar);
  }), [starScope]);

  useEffect(() => {
    if (!readMail) return;
    loadingChanges.current.read.add(mailMessageIdentity(readMail));
    for (const [key, cached] of Object.entries(messageCacheRef.current)) {
      const updated = markMailReadInList(cached, readMail);
      if (updated.some((row, index) => row !== cached[index])) {
        messageCacheRef.current[key] = updated;
        writeMailListCache(key, updated);
      }
    }
    queueMicrotask(() => {
      setMessages((current) => markMailReadInList(current, readMail));
    });
  }, [readMail]);

  useEffect(() => {
    if (listRefreshToken <= 0) return;
    queueMicrotask(() => {
      fetchRef.current({ force: true });
    });
  }, [listRefreshToken]);

  useLayoutEffect(() => observeMailRemovals((removal, status) => {
    if (removal.scope !== removalScope) return;
    if (status === 'confirmed') {
      const target = removal.message;
      loadingChanges.current.removed.push(target);
      for (const [key, cached] of Object.entries(messageCacheRef.current)) {
        messageCacheRef.current[key] = filterOutMailThread(cached, target);
      }
      setMessages(current => filterOutMailThread(current, target));
    }
    setPending(pendingRemovals(removalScope));
  }), [removalScope]);

  const purgeMessagesFromCaches = useCallback((targets: readonly MailListMessage[]): void => {
    const selected = new Set(targets.map((message) => mailMessageIdentity(message)));
    Object.entries(messageCacheRef.current).forEach(([key, cached]) => {
      messageCacheRef.current[key] = cached.filter(
        (message) => !selected.has(mailMessageIdentity(message)),
      );
    });
    // Draft removal confirms specific messages, never an entire conversation.
    purgeMailListCacheMessages(folder?.toUpperCase() === 'DRAFTS'
      ? targets.map(target => ({ ...target, thread_id: null }))
      : targets);
  }, [folder]);

  const clearCurrentMemoryCache = useCallback((): void => {
    messageCacheRef.current[cacheKey] = [];
  }, [cacheKey]);

  return {
    cacheKey,
    clearCurrentMemoryCache,
    emails,
    enabledAccounts,
    fetchMessages,
    hasMore,
    loadMore,
    loading,
    loadingMore,
    messages,
    purgeMessagesFromCaches,
    retryUnavailable,
    search,
    setLoading,
    setMessages,
    syncing,
    unavailableAccountCount,
  };
}

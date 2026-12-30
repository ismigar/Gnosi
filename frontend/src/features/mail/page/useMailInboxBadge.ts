import { useEffect, useSyncExternalStore } from 'react';
import { useQuery } from '@tanstack/react-query';
import { queryClient } from '../../../shared/api/query-client';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { subscribeAppSignal } from '../../../shared/platform/app-events';
import { readStorage } from '../../../shared/platform/browser-storage';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { subscribeMailboxChanges } from '../mailEvents';
import { buildMailAccountCatalog, mailAccountAddress } from './mailPageModel';
import { accountKey, hiddenAccountsKey, mailIntegrations, refreshMailCounts, useAccountCounts } from './mailboxQueries';

function subscribeVisibility(listener: () => void) {
  const stop = subscribeAppSignal('mail-visibility-changed', listener);
  const storage = subscribeWindowEvent('storage', listener);
  return () => { stop(); storage(); };
}

export function useMailInboxBadge(enabled: boolean) {
  const scope = useRequestContext();
  const active = enabled && Boolean(scope.vaultId);
  const { data } = useQuery({ ...mailIntegrations(scope), enabled: active, refetchOnWindowFocus: true }, queryClient);
  const hidden = useSyncExternalStore(subscribeVisibility, () => JSON.stringify(readStorage(hiddenAccountsKey) ?? []));
  const excluded = new Set<string>(JSON.parse(hidden) as string[]);
  const emails = active && data ? buildMailAccountCatalog(data).accounts
    .filter(account => account.enabled !== false && !excluded.has(accountKey(account))).map(mailAccountAddress) : [];
  const { results } = useAccountCounts(emails, true);
  const subscribed = emails.length > 0;
  useEffect(() => {
    if (!subscribed) return;
    let timer: number | undefined;
    const stop = subscribeMailboxChanges(() => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => { void refreshMailCounts(scope); }, 200);
    });
    return () => { stop?.(); window.clearTimeout(timer); };
  }, [scope, subscribed]);

  // A partial sum would look like a real fall in unread mail.
  let count = 0;
  for (const result of results) {
    const unread = (result.data?.INBOX ?? result.data?.inbox)?.unread;
    if (typeof unread !== 'number' || !Number.isSafeInteger(unread) || unread < 0) return undefined;
    count += unread;
  }
  return count;
}

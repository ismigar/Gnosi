import { useQueries } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useState } from 'react';

import { fetchMailCounts } from '../../../shared/api/mail';
import { readAppPreview, rememberAppPreview, type AppPreviewItem } from '../../../shared/api/app-previews';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { queryClient } from '../../../shared/api/query-client';
import { countsKey, pendingCounts, refreshMailCounts } from '../mailChanges';
import { mailAccountAddress, mergeMailCounts, type MailAccount } from './mailPageModel';

export interface MailCountAccountStatus {
  readonly email: string;
  readonly status: 'pending' | 'ready' | 'unavailable';
  readonly hasPrevious: boolean;
}

export function useMailCounts(accounts: readonly MailAccount[], selectedAccount: MailAccount | null, accountsReady: boolean) {
  const emails = useMemo(() => [...new Set(
    (selectedAccount ? [selectedAccount] : accounts.filter(account => account.enabled !== false))
      .map(mailAccountAddress).filter(Boolean),
  )], [accounts, selectedAccount]);
  const scope = useRequestContext();
  const [refreshing, setRefreshing] = useState(false);
  const refreshCounts = useCallback(() => {
    setRefreshing(true);
    void refreshMailCounts(scope).finally(() => { setRefreshing(false); });
  }, [scope]);
  const results = useQueries({
    queries: emails.map(email => ({
      queryKey: countsKey(scope, email),
      queryFn: ({ signal }: { signal: AbortSignal }) => (
        pendingCounts(scope, email) ?? fetchMailCounts(email, signal, scope)
      ),
      retry: false,
      refetchOnMount: 'always' as const,
    })),
    combine: accounts => accounts.map(({ data, dataUpdatedAt, isPending, isFetching, isError }) => (
      { data, dataUpdatedAt, isPending, isFetching, isError }
    )),
  }, queryClient);
  const counts = mergeMailCounts(results.flatMap(result => result.data ? [result.data] : []));
  const countStatuses: MailCountAccountStatus[] = emails.map((email, index) => {
    const result = results[index];
    const status = !result || result.isPending || (refreshing && result.isFetching) ? 'pending' : result.isError ? 'unavailable' : 'ready';
    return { email, status, hasPrevious: status !== 'ready' && result?.data !== undefined };
  });

  useEffect(() => {
    if (!accountsReady) return;
    const previous = readAppPreview('mail', scope);
    const rows: AppPreviewItem[] = [];
    const observations: number[] = [];
    emails.forEach((email, index) => {
      const result = results[index];
      const unread = (result?.data?.INBOX ?? result?.data?.inbox)?.unread;
      if (typeof unread === 'number' && Number.isSafeInteger(unread) && unread >= 0) {
        rows.push({ id: email, title: email, count: unread });
        if (result?.dataUpdatedAt) observations.push(result.dataUpdatedAt);
      } else if (previous) {
        rows.push(...previous.items.filter(row => row.id === email));
        observations.push(previous.observedAt);
      }
    });
    rows.sort((a, b) => (b.count ?? 0) - (a.count ?? 0) || a.title.localeCompare(b.title));
    rememberAppPreview('mail', scope, rows, undefined, observations.length ? Math.min(...observations) : undefined);
  }, [accountsReady, emails, results, scope]);
  return { counts, countStatuses, refreshCounts };
}

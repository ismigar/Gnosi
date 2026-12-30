import { useEffect, useMemo } from 'react';

import { readAppPreview, rememberAppPreview } from '../../../shared/api/app-previews';
import { mailAccountAddress, mergeMailCounts, type MailAccount } from './mailPageModel';
import { useAccountCounts } from './mailboxQueries';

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
  const { results, scope, refreshCounts } = useAccountCounts(emails);
  const counts = mergeMailCounts(results.flatMap(result => result.data ? [result.data] : []));
  const countStatuses: MailCountAccountStatus[] = emails.map((email, index) => {
    const result = results[index];
    const status = !result || result.isPending ? 'pending' : result.isError ? 'unavailable' : 'ready';
    return { email, status, hasPrevious: result?.data !== undefined && status !== 'ready' };
  });

  // Preserve the scoped Home preview. Never turn a failed account into zero
  // or stamp its retained snapshot as freshly observed.
  useEffect(() => {
    if (!accountsReady) return;
    const entries = emails.map((email, index) => {
      const result = results[index];
      const inbox = result?.data?.INBOX ?? result?.data?.inbox;
      return { email, unread: inbox?.unread, observedAt: result?.dataUpdatedAt };
    });
    const previous = readAppPreview('mail', scope);
    const rows = entries.flatMap(({ email, unread }) => {
      if (typeof unread === 'number' && Number.isSafeInteger(unread) && unread >= 0) {
        return [{ id: email, title: email, count: unread }];
      }
      return previous?.items.filter(row => row.id === email) ?? [];
    }).sort((a, b) => (b.count ?? 0) - (a.count ?? 0) || a.title.localeCompare(b.title));
    const observed = entries.map(entry => entry.observedAt || previous?.observedAt).filter((time): time is number => Boolean(time));
    rememberAppPreview('mail', scope, rows, undefined, observed.length ? Math.min(...observed) : undefined);
  }, [accountsReady, emails, results, scope]);
  return { counts, countStatuses, refreshCounts };
}

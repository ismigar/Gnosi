import { useQueries } from '@tanstack/react-query';
import { useCallback } from 'react';
import { fetchIntegrations } from '../../../shared/api/integrations';
import { fetchMailCounts } from '../../../shared/api/mail';
import { queryClient } from '../../../shared/api/query-client';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { defineStorageKey, jsonStorageCodec } from '../../../shared/platform/browser-storage';
import type { MailIdentityMessage } from '../mailIdentity';
import { changeMailCounts, countsKey, pendingCounts, refreshMailCounts } from '../mailChanges';
import { mailAccountAddress, type MailAccount } from './mailPageModel';

export { refreshMailCounts };

export const hiddenAccountsKey = defineStorageKey('mail.hiddenAccounts', jsonStorageCodec(
  (value: unknown): value is string[] => Array.isArray(value) && value.every(item => typeof item === 'string'),
));
export const accountKey = (account: MailAccount) => mailAccountAddress(account).trim().toLowerCase();

export function mailIntegrations(scope: RequestContext) {
  return {
    queryKey: ['integrations', scope] as const,
    queryFn: ({ signal }: { signal: AbortSignal }) => fetchIntegrations(signal, scope),
    retry: false,
    staleTime: 15_000,
  };
}

export function leaveUnreadInbox<T>(
  email: string,
  message: MailIdentityMessage & { readonly is_read?: boolean | null },
  action: () => Promise<T>,
  scope = currentRequestContext(),
) {
  return changeMailCounts(email, message, 'read', action, undefined, scope);
}

export function useAccountCounts(emails: readonly string[], background = false) {
  const scope = useRequestContext();
  const results = useQueries({
    queries: emails.map(email => ({
      queryKey: countsKey(scope, email),
      queryFn: ({ signal }: { signal: AbortSignal }) => {
        return pendingCounts(scope, email) ?? fetchMailCounts(email, signal, scope);
      },
      retry: false,
      staleTime: 30_000,
      refetchOnWindowFocus: background,
      refetchInterval: background ? 300_000 : false as const,
    })),
    combine: accounts => accounts.map(({ data, dataUpdatedAt, isFetching, isPending, isError }) => (
      { data, dataUpdatedAt, isFetching, isPending, isError }
    )),
  }, queryClient);
  const refreshCounts = useCallback(() => { void refreshMailCounts(scope); }, [scope]);
  return { results, scope, refreshCounts };
}

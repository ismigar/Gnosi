import type { QueryKey } from '@tanstack/react-query';

import { queryClient } from './query-client';
import { currentRequestContext, type RequestContext } from './request-context';

export function isCurrentScope(scope: RequestContext) {
  const active = currentRequestContext();
  return active.userId === scope.userId && active.userEmail === scope.userEmail
    && active.workspaceId === scope.workspaceId && active.vaultId === scope.vaultId;
}

// Use the screen's cache, including in-flight requests. Never retry speculative
// work or let a paused query start against the next signed-in account.
export function prepareQuery(scope: RequestContext, owner: AbortSignal, queryKey: QueryKey,
  read: (signal: AbortSignal) => Promise<unknown>, staleTime = 15_000) {
  if (owner.aborted || !isCurrentScope(scope)) return;
  void queryClient.query({
    queryKey, retry: false, staleTime,
    queryFn: ({ signal }) => {
      if (!isCurrentScope(scope)) throw new DOMException('Session changed', 'AbortError');
      const combined = AbortSignal.any([signal, owner]);
      combined.throwIfAborted();
      return read(combined);
    },
  }).catch(() => undefined);
}

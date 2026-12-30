import { createContext, useContext, useEffect, useMemo } from 'react';

import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { createMailImageCache } from './mailImageCache';
import { createMailReadAhead } from './mailReadAhead';
import type { MailViewerMessage } from './mailViewerTypes';

// The list and the lazy reader share one queue. Selection must not recreate it.
export function useMailPreload(view: string) {
  const scope = useRequestContext();
  const session = useMemo(() => {
    const ahead = createMailReadAhead();
    const imageCache = createMailImageCache();
    return { ahead, imageCache, view, scope };
  }, [scope, view]);
  useEffect(() => () => {
    session.ahead.clear();
    session.imageCache.clear();
  }, [session]);
  return session;
}

export const MailPreload = createContext<ReturnType<typeof useMailPreload> | null>(null);

export function useFirstMessages(rows: readonly MailViewerMessage[], folder: string | null, idle: boolean) {
  const session = useContext(MailPreload);
  useEffect(() => {
    if (!session || !folder || !idle) return undefined;
    // The list clears the previous folder and publishes cached headers in a
    // microtask. Defer until those updates and the current filters have settled.
    const timer = setTimeout(() => {
      session.ahead.prepare(rows.slice(0, 10), session.scope);
    }, 100);
    return () => { clearTimeout(timer); };
  }, [folder, idle, rows, session]);
}

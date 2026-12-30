import { createContext, useContext, useEffect, useMemo, useState } from 'react';

import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { subscribeMailImagePreferences } from '../../../shared/hooks/useMailImagePreferences';
import { prepareMailImages } from './prepareMailImages';
import { createMailImageCache } from './mailImageCache';
import { createMailQueue } from '../startupInbox';
import type { MailViewerMessage } from './mailViewerTypes';

// The list and the lazy reader share one queue. Selection must not recreate it.
export function useMailPreload(view: string, warningsFor: (row: MailViewerMessage) => ReadonlySet<string> | undefined) {
  const scope = useRequestContext();
  const session = useMemo(() => {
    const queue = createMailQueue();
    const imageCache = createMailImageCache();
    return { queue, imageCache, view, scope, warm: prepareMailImages(imageCache, warningsFor) };
  }, [scope, view, warningsFor]);
  useEffect(() => () => {
    session.queue.ahead.clear();
    session.imageCache.clear();
  }, [session]);
  const [revision, setRevision] = useState(0);
  useEffect(() => subscribeMailImagePreferences(() => {
    session.imageCache.clear();
    session.queue.ahead.resetImages();
    setRevision(value => value + 1);
  }), [session]);
  return useMemo(() => ({ ...session, revision }), [revision, session]);
}

export const MailPreload = createContext<ReturnType<typeof useMailPreload> | null>(null);

export function useFirstMessages(rows: readonly MailViewerMessage[], folder: string | null, idle: boolean) {
  const session = useContext(MailPreload);
  useEffect(() => {
    if (!session || !folder || !idle) return undefined;
    // The list clears the previous folder and publishes cached headers in a
    // microtask. Defer until those updates and the current filters have settled.
    const timer = setTimeout(() => {
      session.queue.ahead.prepare(rows.slice(0, 10), session.scope,
        folder === 'SPAM' || folder === 'TRASH' ? undefined : session.warm);
    }, 100);
    return () => { clearTimeout(timer); };
  }, [folder, idle, rows, session]);
}

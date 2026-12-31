import { mailEventsUrl } from '../../shared/api/mail-specialized';
import { openEventStream } from '../../shared/api/specialized-transports';
import { currentRequestContext } from '../../shared/api/request-context';

type Listener = (account?: string) => void;
const streams = new Map<string, { stream: EventSource; listeners: Set<Listener> }>();

/** One scoped stream serves the mailbox list and the app badge. */
export function subscribeMailboxChanges(listener: Listener) {
  const key = JSON.stringify(currentRequestContext());
  let entry = streams.get(key);
  if (!entry) {
    let stream: EventSource;
    try {
      stream = openEventStream(mailEventsUrl());
    } catch {
      return undefined;
    }
    const listeners = new Set<Listener>();
    const receive = (event: Event) => {
      let account: string | undefined;
      if (event instanceof MessageEvent) {
        try {
          const data: unknown = JSON.parse(String(event.data));
          if (data && typeof data === 'object' && 'account' in data && typeof data.account === 'string') account = data.account;
        } catch { return; }
      }
      for (const notify of listeners) notify(account);
    };
    for (const name of ['new_message', 'message_removed', 'flags_changed']) stream.addEventListener(name, receive);
    entry = { stream, listeners };
    streams.set(key, entry);
  }
  entry.listeners.add(listener);
  return () => {
    entry.listeners.delete(listener);
    if (!entry.listeners.size) {
      entry.stream.close();
      streams.delete(key);
    }
  };
}

import { currentRequestContext } from '../../../shared/api/request-context';
import { mailMessageIdentity, type MailIdentityMessage } from '../mailIdentity';
import type { MailTagsContextValue } from './useMailTags';

type Row = MailIdentityMessage & { date?: string | null; sender?: string | null; subject?: string | null };
type Intent = { tag: string; add: boolean };
interface Entry {
  saved?: string[];
  edits: Intent[];
  version: number;
  tail?: Promise<void>;
}

function apply(ids: string[], { tag, add }: Intent) {
  if (!add) return ids.filter(id => id !== tag);
  return ids.includes(tag) ? ids : [...ids, tag];
}

// The API replaces the whole set. Queue intentions, never snapshots that
// could silently reapply a refused label or discard a different label.
export function createTagAssignments(
  scope: string,
  load: (message: MailIdentityMessage) => Promise<string[]>,
  save: MailTagsContextValue['setMessageTags'],
) {
  const entries = new Map<string, Entry>();
  const waiting: (() => void)[] = [];
  let active = 0;
  const deleted = new Set<string>();
  const listeners = new Set<() => void>();
  let snapshot: Record<string, string[]> = {};
  const clean = (ids: string[]) => ids.filter(id => !deleted.has(id));
  function entryFor(key: string) {
    const existing = entries.get(key);
    if (existing) return existing;
    const entry: Entry = { edits: [], version: 0 };
    entries.set(key, entry);
    return entry;
  }
  function publish(keys: string[]) {
    if (!keys.length) return;
    const next = { ...snapshot };
    for (const key of keys) {
      const entry = entryFor(key);
      next[key] = clean(entry.edits.reduce(apply, entry.saved ?? []));
    }
    snapshot = next;
    for (const listener of listeners) listener();
  }
  function beginRead(messages: readonly MailIdentityMessage[]) {
    const reads = messages.map(message => {
      const key = mailMessageIdentity(message);
      const entry = entryFor(key);
      return { key, entry, version: entry.edits.length ? -1 : entry.version };
    });
    return (values: Record<string, string[]>) => {
      const changed: string[] = [];
      for (const { key, entry, version } of reads) {
        const ids = values[key];
        if (version !== entry.version || !ids) continue;
        entry.saved = clean(ids);
        changed.push(key);
      }
      publish(changed);
    };
  }
  function assign(message: Row, tag: string, add: boolean, fallback?: string | null) {
    const key = mailMessageIdentity(message);
    const entry = entryFor(key);
    const edit = { tag, add };
    entry.version++;
    entry.edits.push(edit);
    publish([key]);
    const check = () => {
      if (JSON.stringify(currentRequestContext()) !== scope) throw new Error('Mail scope changed');
    };
    const persist = async () => {
      check();
      // A detached reader may have changed another label since the list loaded.
      entry.saved = clean(await load(message));
      check();
      if (deleted.has(tag) || entry.saved.includes(tag) === add) return;
      const result = await save(message, apply(entry.saved, edit), {
        account_email: message.account || message.account_email || fallback || '',
        date: message.date || '', sender: message.sender || '', subject: message.subject || '',
      });
      entry.saved = clean(result.tag_ids);
    };
    const write = async () => {
      if (active >= 4) await new Promise<void>(resolve => { waiting.push(resolve); });
      else active++;
      try {
        const browser: { readonly locks?: LockManager } | undefined = typeof navigator === 'undefined' ? undefined : navigator;
        if (browser?.locks) await browser.locks.request(JSON.stringify(['mail-tags', scope, key]), persist);
        else await persist();
      } finally {
        const next = waiting.shift();
        if (next) next();
        else active--;
        entry.edits.shift();
        entry.version++;
        if (!entry.edits.length) delete entry.tail;
        publish([key]);
      }
    };
    const done = (entry.tail ?? Promise.resolve()).then(write, write);
    entry.tail = done;
    return done;
  }
  function forget(tag: string) {
    deleted.add(tag);
    publish([...entries.keys()]);
  }
  return {
    assign, beginRead, forget,
    snapshot: () => snapshot,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => { listeners.delete(listener); };
    },
  };
}

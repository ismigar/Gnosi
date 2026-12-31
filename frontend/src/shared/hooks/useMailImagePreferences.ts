import { useState, useSyncExternalStore } from 'react';

import { currentRequestContext, type RequestContext } from '../api/request-context';
import { emitAppEvent, subscribeAppSignal } from '../platform/app-events';
import { subscribeWindowEvent } from '../platform/browser-events';
import { defineStorageKey, readStorage, readStorageResult, stringStorageCodec, writeStorage } from '../platform/browser-storage';
import { useRequestContext } from './useRequestContext';

interface SenderPermission {
  readonly account: string;
  readonly sender: string;
}

interface Preferences {
  readonly automatic: boolean;
  readonly senders: readonly SenderPermission[];
}

const defaults: Preferences = { automatic: false, senders: [] };
const changed = 'gnosi-mail-images-changed';

function preferenceKey({ userId, userEmail, workspaceId, vaultId }: RequestContext) {
  return defineStorageKey('mail.images.v1.' + JSON.stringify([userId, userEmail, workspaceId, vaultId]), stringStorageCodec);
}

function decode(raw: string | undefined): Preferences {
  if (!raw) return defaults;
  try {
    const saved: unknown = JSON.parse(raw);
    if (saved && typeof saved === 'object' && 'automatic' in saved && typeof saved.automatic === 'boolean'
      && 'senders' in saved && Array.isArray(saved.senders)
      && saved.senders.every((item: unknown) => item && typeof item === 'object'
        && 'account' in item && typeof item.account === 'string' && 'sender' in item && typeof item.sender === 'string')) {
      return { automatic: saved.automatic, senders: saved.senders as SenderPermission[] };
    }
  } catch {
    // Invalid settings must never grant permission.
  }
  return defaults;
}

export function subscribeMailImagePreferences(listener: () => void) {
  const local = subscribeAppSignal(changed, listener);
  const external = subscribeWindowEvent('storage', event => {
    if (event.key === null || event.key === preferenceKey(currentRequestContext()).name) listener();
  });
  return () => { local(); external(); };
}

export function useMailImagePreferences() {
  const key = preferenceKey(useRequestContext());
  const raw = useSyncExternalStore(subscribeMailImagePreferences, () => readStorage(key), () => undefined);
  const [failed, setFailed] = useState(false);

  function save(update: (value: Preferences) => Preferences) {
    const previous = readStorageResult(key);
    const success = previous.ok && key.name === preferenceKey(currentRequestContext()).name
      && writeStorage(key, JSON.stringify(update(decode(previous.value))));
    setFailed(!success);
    if (success) emitAppEvent(changed);
    return success;
  }

  return {
    ...decode(raw),
    scope: key.name,
    failed,
    setAutomatic: (automatic: boolean) => save(current => ({ ...current, automatic })),
    setSender: (permission: SenderPermission, allowed: boolean) => save(current => {
      const senders = current.senders.filter(item =>
        item.account !== permission.account || item.sender !== permission.sender);
      return { ...current, senders: allowed ? [...senders, permission] : senders };
    }),
  };
}

export function currentMailImagePreferences() {
  const key = preferenceKey(currentRequestContext());
  return { ...decode(readStorage(key)), scope: key.name };
}

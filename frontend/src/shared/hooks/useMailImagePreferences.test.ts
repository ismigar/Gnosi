import { expect, it, vi } from 'vitest';

import { dispatchWindowEvent } from '../platform/browser-events';
import { currentRequestContext } from '../api/request-context';
import { subscribeMailImagePreferences } from './useMailImagePreferences';

it('keeps already loaded images on unrelated storage writes and clears them on permission changes', () => {
  const { userId, userEmail, workspaceId, vaultId } = currentRequestContext();
  const key = 'mail.images.v1.' + JSON.stringify([userId, userEmail, workspaceId, vaultId]);
  const clear = vi.fn();
  const stop = subscribeMailImagePreferences(clear);
  try {
    dispatchWindowEvent(new StorageEvent('storage', { key: 'i18nextLng' }));
    expect(clear).not.toHaveBeenCalled();
    dispatchWindowEvent(new StorageEvent('storage', { key }));
    expect(clear).toHaveBeenCalledTimes(1);
    dispatchWindowEvent(new StorageEvent('storage', { key: null }));
    expect(clear).toHaveBeenCalledTimes(2);
  } finally { stop(); }
});

import { expect, it, vi } from 'vitest';
import { listenForNotificationClicks, onNotificationClick } from './notificationClicks';

it('retains the click that opens a new window until the shell is ready and consumes it once', () => {
  const previous = window.electronAPI;
  const click = { id: 'notice', actionTarget: { view: 'mail', account: 'mail@example.test', imap_uid: '7' } };
  window.electronAPI = { onNavigateNotification: callback => { callback(click); } };
  const open = vi.fn();
  try {
    listenForNotificationClicks();
    onNotificationClick(open)();
    onNotificationClick(open)();
    expect(open).toHaveBeenCalledExactlyOnceWith(click);
  } finally {
    window.electronAPI = previous;
  }
});

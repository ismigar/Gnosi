import { emitAppEvent, subscribeAppEvent, type NavigateNotificationEventDetail } from '../../shared/platform/app-events';

// Electron may focus a new window before routing and authentication are ready.
let pending: NavigateNotificationEventDetail | undefined;
let ready = false;

export function listenForNotificationClicks() {
  window.electronAPI?.onNavigateNotification?.(detail => {
    if (ready) emitAppEvent('navigate-notification', detail);
    else pending = detail;
  });
}

export function onNotificationClick(open: (detail: NavigateNotificationEventDetail) => void) {
  const unsubscribe = subscribeAppEvent('navigate-notification', open);
  ready = true;
  if (pending) {
    const click = pending;
    pending = undefined;
    open(click);
  }
  return () => {
    ready = false;
    unsubscribe();
  };
}

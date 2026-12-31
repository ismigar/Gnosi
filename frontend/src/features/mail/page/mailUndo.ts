import { createElement } from 'react';
import { currentRequestContext } from '../../../shared/api/request-context';
import { toast } from '../../../shared/notifications/toast';
import { subscribeAppEvent } from '../../../shared/platform/app-events';
import { subscribeKeyboardFallback, subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { MailUndoToast } from './MailUndoToast';

interface UndoOffer {
  readonly order: number;
  readonly label: string;
  readonly undoLabel: string;
  readonly undo: () => void;
  readonly commit?: () => void;
}

interface Entry extends UndoOffer {
  scope: string;
  expires: number;
  dispose: () => void;
}

// Keep pending gestures independent of the Mail route and of one another.
// The latest eligible action owns the button, each operation owns its deadline.
const history: Entry[] = [];
// Countdown controls already have a surface. Share only shortcut ordering.
interface QueuedSend {
  readonly order: number;
  readonly scope: string;
  readonly undo: () => void;
}
const queued = new Set<QueuedSend>();

export function registerSendUndo(order: number, undo: () => void) {
  const entry = { order, undo, scope: JSON.stringify(currentRequestContext()) };
  queued.add(entry);
  stopShortcuts ??= subscribeMailUndo();
  return () => {
    queued.delete(entry);
    releaseShortcuts();
  };
}

function releaseShortcuts() {
  if (!history.length && !queued.size) {
    stopShortcuts?.();
    stopShortcuts = undefined;
  }
}

let stopShortcuts: (() => void) | undefined;

function latest() {
  const scope = JSON.stringify(currentRequestContext());
  return history.find(item => item.scope === scope && item.expires > Date.now());
}

function showLatest() {
  const item = latest();
  if (!item) {
    toast.dismiss('undo-toast');
    return;
  }
  toast(createElement(MailUndoToast, {
    label: item.label,
    onUndo: () => { if (latest() === item) finish(item, true); },
    undoLabel: item.undoLabel,
  }), { id: 'undo-toast', duration: Math.max(1, item.expires - Date.now()) });
}

function finish(item: Entry, undo: boolean) {
  const index = history.indexOf(item);
  if (index < 0) return;
  history.splice(index, 1);
  item.dispose();
  releaseShortcuts();
  if (undo) item.undo();
  else item.commit?.();
  showLatest();
}

export function offerMailUndo(action: UndoOffer) {
  const timer = setTimeout(() => { finish(item, false); }, 8000);
  const close = subscribeWindowEvent('pagehide', () => { finish(item, false); });
  const item: Entry = {
    ...action,
    scope: JSON.stringify(currentRequestContext()),
    expires: Date.now() + 8000,
    dispose: () => { clearTimeout(timer); close(); },
  };
  // The offer outlives the Mail route. Give the active view and its editor
  // first refusal, and release the shortcut with the last outstanding offer.
  stopShortcuts ??= subscribeMailUndo();
  history.push(item);
  history.sort((a, b) => b.order - a.order);
  if (latest() === item) showLatest();
}

function subscribeMailUndo() {
  function handle(event: KeyboardEvent) {
    if (event.defaultPrevented || event.isComposing || event.shiftKey || event.altKey
      || !(event.metaKey || event.ctrlKey) || event.key.toLowerCase() !== 'z') return;
    const element = document.activeElement;
    if (element instanceof HTMLElement && (element.matches('input,textarea,select,[role="textbox"]') || element.isContentEditable)) return;
    const item = latest();
    const scope = JSON.stringify(currentRequestContext());
    const send = [...queued].reverse().find(entry => entry.scope === scope);
    if (send && (!item || send.order > item.order)) {
      event.preventDefault();
      if (!event.repeat) send.undo();
      return;
    }
    if (!item) return;
    event.preventDefault();
    if (!event.repeat) finish(item, true);
  }
  const stop = subscribeKeyboardFallback(handle, 'application');
  const stopFrame = subscribeAppEvent('gnosi-mail-reader-keydown', handle);
  return () => { stop(); stopFrame(); };
}

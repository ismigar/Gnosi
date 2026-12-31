import { hasOpenModal } from '../../shared/hooks/useModalKeyboard';
import { subscribeAppEvent } from '../../shared/platform/app-events';
import { subscribeWindowEvent } from '../../shared/platform/browser-events';

import { readerScrollKeys, scrollReader } from '../../shared/ui/readerScroll';
export { readerScrollKeys };

export function subscribeReaderKeys(close: () => void, detached = false) {
  function handle(event: KeyboardEvent) {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.ctrlKey || event.metaKey
      || hasOpenModal() || document.querySelector('[aria-modal="true"], dialog[open], [role="menu"]')) return;
    if (event.key === 'Escape' && !event.repeat && !event.shiftKey) {
      event.preventDefault();
      close();
      return;
    }
    if (!readerScrollKeys.includes(event.key)) return;
    const active = document.activeElement;
    const pane = active?.closest('[data-role="mail-viewer-scroll"]');
    if (pane && active !== pane && active?.tagName !== 'IFRAME') return;
    const target = pane ?? (active?.matches('.mail-workspace__detail') || (detached && active === document.body)
      ? document.querySelector('[data-role="mail-viewer-scroll"]') : null);
    if (!target) return;
    // The HTML frame expands to its full height. The surrounding thread
    // owns scrolling, even when the frame has keyboard focus.
    scrollReader(target, event);
  }
  const stopWindow = subscribeWindowEvent('keydown', handle);
  const stopFrame = subscribeAppEvent('gnosi-mail-reader-keydown', handle);
  return () => { stopWindow(); stopFrame(); };
}

export function focusMailList() {
  document.querySelector<HTMLElement>('[data-role="mail-list-scroll"]')?.focus({ preventScroll: true });
}

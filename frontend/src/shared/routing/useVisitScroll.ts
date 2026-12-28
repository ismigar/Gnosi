import { useLayoutEffect } from 'react';
import { subscribeElementEvent } from '../platform/browser-events';

/** Only the shell and opt-in reading panes participate. Lists may still be loading on POP. */
export function useVisitScroll(views: Map<string, unknown>) {
  useLayoutEffect(() => {
    const root = document.getElementById('page-content-scroll');
    if (!root) return;
    const offsets = (views.get('scroll') as Map<string, number> | undefined) ?? new Map<string, number>();
    views.set('scroll', offsets);
    const pending = new Map(offsets);
    const observer = new MutationObserver(restore);
    function stop() { pending.clear(); observer.disconnect(); }
    function restore() {
      if (!root) return;
      for (const [pane, top] of pending) {
        const element = pane === 'main' ? root : root.querySelector<HTMLElement>('[data-visit-scroll="' + CSS.escape(pane) + '"]');
        if (!element) continue;
        element.scrollTop = top;
        if (Math.abs(element.scrollTop - top) < 2) pending.delete(pane);
      }
      if (!pending.size) stop();
    }
    root.scrollTop = offsets.get('main') ?? 0;
    if (pending.size) { observer.observe(root, { subtree: true, childList: true }); restore(); }
    const clean = [
      subscribeElementEvent(root, 'wheel', stop, { passive: true }),
      subscribeElementEvent(root, 'pointerdown', stop),
      subscribeElementEvent(root, 'keydown', stop),
      subscribeElementEvent(root, 'scroll', event => {
        if (!(event.target instanceof HTMLElement)) return;
        const pane = event.target === root ? 'main' : event.target.dataset.visitScroll;
        if (pane && !pending.has(pane)) offsets.set(pane, event.target.scrollTop);
      }, true),
    ];
    return () => { stop(); clean.forEach(unsubscribe => { unsubscribe(); }); };
  }, [views]);
}

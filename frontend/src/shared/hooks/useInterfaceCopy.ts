import { useLayoutEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from 'react-hot-toast';
import { subscribeWindowEvent } from '../platform/browser-events';
import { writeClipboardText } from '../platform/clipboard';

const control = 'button, a, label, summary, [role="button"], [role="tab"], [role="menuitem"], [role="option"]';
const named = '[data-gnosi-tooltip], [aria-label], [title], img[alt]';

function interfaceText(target: Element): string {
  // Read labels, never form values. An icon can be several SVG nodes deep.
  const owner = target.closest<HTMLElement>(control);
  const element = target instanceof HTMLElement ? target : owner;
  if (element === document.body || element === document.documentElement) return '';
  if (element instanceof HTMLSelectElement) return element.selectedOptions[0]?.label ?? '';
  if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
    return element.placeholder || element.getAttribute('aria-label') || '';
  }
  // A click in a layout gap must not copy a whole panel or page.
  if (element && (element.matches(control) || !element.querySelector('div, section, article, p, li, table, button, a, input, textarea, select'))) {
    const text = element.innerText.trim();
    if (text) return text;
  }
  const label = target.closest(named) ?? owner;
  return label?.getAttribute('data-gnosi-tooltip') || label?.getAttribute('aria-label')
    || label?.getAttribute('title') || label?.getAttribute('alt') || owner?.innerText.trim() || '';
}

function preferSelectedText(event: KeyboardEvent) {
  if (!(event.metaKey || event.ctrlKey) || event.altKey || event.shiftKey || event.key.toLowerCase() !== 'c') return;
  const selection = window.getSelection();
  if (!selection || selection.isCollapsed || !selection.toString()) return;
  const node = selection.anchorNode;
  const start = node instanceof HTMLElement ? node : node?.parentElement;
  if (start?.isContentEditable || document.activeElement?.matches('input, textarea')) return;
  // Leave the browser's native copy (including formatting) intact.
  event.stopImmediatePropagation();
}

/** Alt+Shift+click copies labels even on drag handles and actions that cannot be selected. */
export function useInterfaceCopy() {
  const { t } = useTranslation();
  useLayoutEffect(() => {
    let copying = false;
    const intercept = (event: MouseEvent) => {
      if (!event.isTrusted || event.button !== 0) return;
      if (event.type === 'pointerdown') {
        copying = event.altKey && event.shiftKey && !event.metaKey && !event.ctrlKey;
      }
      if (!copying || (event.type === 'click' && event.detail === 0)) return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if (event.type === 'click') copying = false;
      if (event.type !== 'pointerdown' || !(event.target instanceof Element)) return;
      const text = interfaceText(event.target);
      const options = { id: 'interface-copy', duration: 1400 };
      // Clipboard feedback is transient and must not enter the notification history.
      const failed = () => toast.error(t('errors.clipboard'), options);
      if (!text) { failed(); return; }
      void writeClipboardText(text).then(() => toast.success(t('common.copied'), options), failed);
    };
    const stop = (['pointerdown', 'mousedown', 'pointerup', 'mouseup', 'click'] as const)
      .map(type => subscribeWindowEvent(type, intercept, true));
    stop.push(subscribeWindowEvent('keydown', preferSelectedText, true));
    return () => { for (const unsubscribe of stop) unsubscribe(); };
  }, [t]);
}

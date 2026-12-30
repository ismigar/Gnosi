import { useCallback, useEffect, useLayoutEffect, useRef, useState, type Dispatch, type RefObject, type SetStateAction } from 'react';

import { hasOpenModal } from '../../../../shared/hooks/useModalKeyboard';
import { subscribeAppEvent } from '../../../../shared/platform/app-events';
import { subscribeWindowEvent } from '../../../../shared/platform/browser-events';
import { mailListMessageIdentity } from './mailListModel';
import type { MailListMessage } from './mailListTypes';

interface MailListNavigationOptions {
  readonly blocked: boolean;
  readonly listRef: RefObject<HTMLDivElement | null>;
  readonly messages: readonly MailListMessage[];
  readonly onSelectMail: (message: MailListMessage) => void;
  readonly onOpenMail?: (message: MailListMessage, listHidden: boolean) => void;
  readonly onAction: (action: 'archive' | 'trash', message: MailListMessage) => void;
  readonly onSelectedAction: (action: 'archive' | 'trash') => void;
  readonly scope: string;
  readonly selectedIds: ReadonlySet<string>;
  readonly selectedMailIdentity?: string;
  readonly setSelectedIds: Dispatch<SetStateAction<Set<string>>>;
}

function blockedByDialog(): boolean {
  return hasOpenModal() || Boolean(document.querySelector('[aria-modal="true"], dialog[open], [role="menu"]'));
}

// Claim shortcuts only from the page background, list and reader. All other
// controls (including summary, tab buttons and custom editors) own their keys.
function readingFocus(element: Element | null): boolean {
  if (!element) return true;
  if (!(element instanceof HTMLElement) || element.isContentEditable
    || element.closest('[role="dialog"], [role="menu"], [contenteditable="true"]')) return false;
  return element.matches('html,body,main,.mail-workspace__detail,[data-mail-index],[data-role="mail-list-scroll"],[data-role="mail-viewer-scroll"],[data-role="mail-viewer-scroll"] iframe');
}

export function useMailListNavigation(options: MailListNavigationOptions) {
  const { listRef, messages, scope, selectedMailIdentity } = options;
  const [focus, setFocus] = useState<{ identity: string; scope: string } | null>(null);
  // The compact layout hides the inactive pane. Move focus after React
  // has made the destination visible, before the next keyboard event.
  const focusAfterSelection = useRef<'list' | 'detail' | null>(null);
  useLayoutEffect(() => {
    const target = focusAfterSelection.current;
    focusAfterSelection.current = null;
    if (target === 'list') listRef.current?.focus({ preventScroll: true });
    if (target === 'detail') {
      listRef.current?.closest('.mail-workspace__content')
        ?.querySelector<HTMLElement>('.mail-workspace__detail')?.focus({ preventScroll: true });
    }
  }, [listRef, selectedMailIdentity]);
  const current = useRef(options);
  const focusedRef = useRef(selectedMailIdentity);
  const pending = useRef<{ identity: string; timer: ReturnType<typeof setTimeout> } | null>(null);
  const cursor = focus?.scope === scope ? focus.identity : selectedMailIdentity;
  const cursorIndex = messages.findIndex(message => mailListMessageIdentity(message) === cursor);
  // A fast action can remove the highlighted row before the reading delay.
  // Resume from the visible selection instead of retaining a missing cursor.
  const focusedIndex = cursorIndex >= 0 ? cursorIndex
    : messages.findIndex(message => mailListMessageIdentity(message) === selectedMailIdentity);
  const focusedIdentity = cursorIndex >= 0 ? cursor : selectedMailIdentity;
  const cancelOpening = useCallback(() => {
    if (pending.current) clearTimeout(pending.current.timer);
    pending.current = null;
  }, []);

  useEffect(() => { current.current = options; });
  useEffect(() => { focusedRef.current = focusedIdentity; }, [focusedIdentity]);
  useEffect(() => cancelOpening, [cancelOpening, scope]);
  useEffect(() => {
    if (options.blocked || (pending.current && !messages.some(message => (
      mailListMessageIdentity(message) === pending.current?.identity
    )))) cancelOpening();
  }, [cancelOpening, messages, options.blocked]);
  useEffect(() => {
    let active = true;
    queueMicrotask(() => {
      if (!selectedMailIdentity && document.activeElement === listRef.current) return;
      if (active && !pending.current) setFocus(selectedMailIdentity ? { identity: selectedMailIdentity, scope } : null);
    });
    return () => { active = false; };
  }, [listRef, scope, selectedMailIdentity]);
  useEffect(() => {
    if (focusedIndex < 0) return;
    listRef.current?.querySelector(`[data-mail-index="${String(focusedIndex)}"]`)
      ?.scrollIntoView({ block: 'nearest' });
  }, [focusedIndex, listRef]);

  const selectMail = useCallback((message: MailListMessage) => {
    cancelOpening();
    const identity = mailListMessageIdentity(message);
    focusedRef.current = identity;
    setFocus({ identity, scope: current.current.scope });
    current.current.onSelectMail(message);
  }, [cancelOpening]);

  const handleKey = useCallback((event: KeyboardEvent) => {
    const state = current.current;
    const separate = event.metaKey && !event.ctrlKey && event.key === 'Enter';
    const archive = event.ctrlKey && event.metaKey && event.key.toLowerCase() === 'a';
    if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey
      || ((event.ctrlKey || event.metaKey) && !archive && !separate) || state.blocked
      || blockedByDialog()) return;
    if (event.key === 'Escape') { cancelOpening(); return; }
    const remove = event.key === 'Delete' || event.key === 'Backspace';
    const active = document.activeElement;
    const checked = active instanceof HTMLInputElement && active.type === 'checkbox'
      && state.listRef.current?.contains(active) && state.selectedIds.size > 0;
    if (!readingFocus(active) && !((remove || archive) && checked)) return;
    const reading = active?.closest('.mail-workspace__detail');
    if (reading && (event.key === 'ArrowDown' || event.key === 'ArrowUp' || event.key === ' ')) return;
    const identity = reading ? state.selectedMailIdentity : focusedRef.current;
    const index = state.messages.findIndex(message => mailListMessageIdentity(message) === identity);
    const message = state.messages[index];
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      if (!state.messages.length) return;
      event.preventDefault();
      const nextIndex = index < 0 ? 0 : Math.max(0, Math.min(
        state.messages.length - 1, index + (event.key === 'ArrowDown' ? 1 : -1),
      ));
      const next = state.messages[nextIndex];
      if (!next) return;
      const identity = mailListMessageIdentity(next);
      if (pending.current?.identity === identity) return;
      cancelOpening();
      focusedRef.current = identity;
      setFocus({ identity, scope: state.scope });
      pending.current = { identity, timer: setTimeout(() => {
        pending.current = null;
        const latest = current.current;
        const target = latest.messages.find(item => mailListMessageIdentity(item) === identity);
        if (target && latest.scope === state.scope && !latest.blocked && !blockedByDialog() && readingFocus(document.activeElement)
          && !document.activeElement?.closest('.mail-workspace__detail')) {
          selectMail(target);
        }
      }, 500) };
    } else if (event.key === ' ' && message) {
      event.preventDefault();
      cancelOpening();
      const identity = mailListMessageIdentity(message);
      state.setSelectedIds(previous => {
        const next = new Set(previous);
        if (next.has(identity)) next.delete(identity); else next.add(identity);
        return next;
      });
    } else if (event.key === 'Enter' && message && !event.repeat) {
      event.preventDefault();
      if (message.source === 'vault') { selectMail(message); return; }
      cancelOpening();
      if (separate && state.onOpenMail) {
        const list = state.listRef.current;
        const hidden = !!list && list.getClientRects().length === 0;
        if (hidden) focusAfterSelection.current = 'list';
        else list?.focus({ preventScroll: true });
        state.onOpenMail(message, hidden);
      } else if (identity !== state.selectedMailIdentity) {
        focusAfterSelection.current = 'detail';
        selectMail(message);
      } else if (!reading) {
        const detail = state.listRef.current?.closest('.mail-workspace__content')
          ?.querySelector<HTMLElement>('.mail-workspace__detail');
        (detail?.querySelector<HTMLElement>('[data-role="mail-viewer-scroll"]') ?? detail)
          ?.focus({ preventScroll: true });
      }
    } else if ((remove || archive) && (state.selectedIds.size > 0 || message)) {
      event.preventDefault();
      if (event.repeat) return;
      cancelOpening();
      const action = archive ? 'archive' : 'trash';
      if (state.selectedIds.size > 0) state.onSelectedAction(action);
      else if (message) {
        const next = state.messages[index + 1] ?? state.messages[index - 1];
        // Keep archive retries on the same message if the provider refuses.
        if (remove && next) {
          const identity = mailListMessageIdentity(next);
          focusedRef.current = identity;
          setFocus({ identity, scope: state.scope });
        }
        state.onAction(action, message);
      }
    }
  }, [cancelOpening, selectMail]);

  useEffect(() => {
    const stopWindow = subscribeWindowEvent('keydown', handleKey);
    const stopReader = subscribeAppEvent('gnosi-mail-reader-keydown', handleKey);
    return () => { stopWindow(); stopReader(); };
  }, [handleKey]);

  useEffect(() => {
    const stopBlur = subscribeWindowEvent('blur', cancelOpening);
    const stopFocus = subscribeWindowEvent('focusin', () => {
      if (!readingFocus(document.activeElement)) cancelOpening();
    });
    const stopPointer = subscribeWindowEvent('pointerdown', event => {
      if (event.target instanceof Node && !listRef.current?.contains(event.target)) cancelOpening();
    });
    return () => { stopBlur(); stopFocus(); stopPointer(); cancelOpening(); };
  }, [cancelOpening, listRef]);

  return { focusedIndex, selectMail };
}

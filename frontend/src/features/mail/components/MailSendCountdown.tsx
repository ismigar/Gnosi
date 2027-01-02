import { Send, Undo2 } from 'lucide-react';
import { useEffect, useId, useLayoutEffect, useRef, useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { ModalPortal } from '../../../shared/ui/ModalPortal';
import type { PendingMailSend } from './delayMailSend';

export function MailSendCountdown({ pending }: { readonly pending: PendingMailSend }) {
  const panel = useRef<HTMLDivElement>(null);
  const title = useId();
  useModalKeyboard({ isOpen: true, containerRef: panel, trapFocus: true, onClose: pending.undo });
  return (
    <ModalPortal>
      <div className="fixed inset-0 flex items-end justify-center bg-black/10 p-4 pb-8">
        <div ref={panel} role="dialog" aria-modal="true" aria-labelledby={title}
          className="flex max-w-full flex-wrap items-center justify-center gap-3 rounded-2xl border border-[var(--border-primary)] bg-[var(--bg-primary)] p-3 text-sm text-[var(--text-primary)] shadow-xl">
          <MailSendControls pending={pending} title={title} />
        </div>
      </div>
    </ModalPortal>
  );
}

export function MailSendControls({ pending, title }: { readonly pending: PendingMailSend; readonly title?: string }) {
  const { t } = useTranslation();
  const undoButton = useRef<HTMLButtonElement>(null);
  // Inline sends hide the editor. Move focus once without trapping it in the countdown.
  useLayoutEffect(() => {
    if (!title) undoButton.current?.focus();
  }, [pending, title]);
  function handleInlineEscape(event: KeyboardEvent<HTMLButtonElement>) {
    if (title || event.key !== 'Escape' || event.defaultPrevented || event.nativeEvent.isComposing
      || event.shiftKey || event.altKey || event.metaKey || event.ctrlKey) return;
    event.preventDefault();
    event.stopPropagation();
    if (!event.repeat) pending.undo();
  }
  const [seconds, setSeconds] = useState(10);
  useEffect(() => {
    const timer = window.setInterval(() => {
      setSeconds(Math.max(1, Math.ceil((pending.deadline - Date.now()) / 1000)));
    }, 250);
    return () => { window.clearInterval(timer); };
  }, [pending]);

  return (
    <>
      <span id={title} className="flex items-center gap-2 px-2 font-medium tabular-nums">
        <Send size={16} aria-hidden="true" />
        <span role="timer">{t('mail.send_countdown', { seconds })}</span>
      </span>
      <div className="flex flex-wrap justify-center gap-2">
        <button type="button" className="inline-flex items-center gap-2 rounded-xl bg-[var(--bg-secondary)] px-4 py-2.5 font-semibold hover:bg-[var(--bg-tertiary)]" onKeyDown={handleInlineEscape} onClick={pending.sendNow}>
          {t('mail.send_now')}
        </button>
        <button type="button" ref={undoButton} data-autofocus={title ? true : undefined} aria-keyshortcuts="Escape"
          onKeyDown={handleInlineEscape} className="inline-flex items-center gap-2 rounded-xl bg-[var(--gnosi-action-bg)] px-4 py-2.5 font-semibold text-white hover:opacity-90"
          onClick={pending.undo}>
          <Undo2 size={16} aria-hidden="true" /> {t('mail.undo_send')}
        </button>
      </div>
    </>
  );
}

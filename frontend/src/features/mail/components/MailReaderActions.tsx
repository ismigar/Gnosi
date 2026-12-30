import { Ellipsis } from 'lucide-react';
import { Children, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { subscribeDocumentEvent } from '../../../shared/platform/browser-events';
import { navigateMailActions } from './navigateMailActions';

interface Props {
  readonly children: ReactNode;
}

export function MailReaderActions({ children }: Props) {
  const { t } = useTranslation();
  const items = Children.toArray(children);
  const area = useRef<HTMLDivElement>(null);
  const unit = useRef<HTMLSpanElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const actions = useRef<HTMLDivElement>(null);
  const actionsId = useId();
  const [expanded, setExpanded] = useState(false);
  const [count, setCount] = useState(0);

  // The slot and the button size depend only on the pane, not on how many
  // actions are currently rendered. Reserve a slot for More only if needed.
  useLayoutEffect(() => {
    const row = area.current;
    const sample = unit.current;
    if (!row || !sample || typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(() => {
      const size = sample.getBoundingClientRect().width;
      if (!size) return;
      const slots = Math.floor(row.getBoundingClientRect().width / size);
      const next = slots >= items.length ? items.length : Math.max(0, slots - 1);
      if (next === count) return;
      if (row.contains(document.activeElement)) {
        const index = Array.from(row.querySelectorAll('.mail-reader__actions button')).indexOf(
          document.activeElement as HTMLButtonElement,
        );
        requestAnimationFrame(() => {
          const direct = row.querySelectorAll<HTMLButtonElement>('.mail-reader__direct button');
          (direct[index] ?? trigger.current ?? direct[0])?.focus({ preventScroll: true });
        });
      }
      setExpanded(false);
      setCount(next);
    });
    observer.observe(row);
    observer.observe(sample);
    return () => { observer.disconnect(); };
  }, [count, items.length]);

  useModalKeyboard({
    isOpen: expanded,
    containerRef: actions,
    trapFocus: true,
    onClose: () => { setExpanded(false); trigger.current?.focus(); },
  });

  useEffect(() => {
    if (!expanded) return;
    const dismissOutside = (event: Event): void => {
      if (event.target instanceof Node && !actions.current?.contains(event.target)
        && !trigger.current?.contains(event.target)) setExpanded(false);
    };
    const stopPointer = subscribeDocumentEvent('pointerdown', dismissOutside);
    const stopFocus = subscribeDocumentEvent('focusin', dismissOutside);
    return () => { stopPointer(); stopFocus(); };
  }, [expanded]);

  return (
    <div className="mail-reader__extras" ref={area}>
      <span aria-hidden="true" className="mail-reader__measure" ref={unit} />
      <div className="mail-reader__actions mail-reader__direct">
        {items.slice(0, count)}
      </div>
      {count < items.length && (
        <div className="mail-reader__disclosure">
          <button
            aria-controls={actionsId}
            aria-expanded={expanded}
            aria-label={t('views_header.more_actions')}
            className="mail-reader__more rounded-xl text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]"
            onClick={() => { setExpanded(!expanded); }}
            ref={trigger}
            title={t('shell.view_more')}
            type="button"
          >
            <Ellipsis size={16} />
          </button>
          <div
            className="mail-reader__actions mail-reader__menu"
            hidden={!expanded}
            id={actionsId}
            onKeyDown={expanded ? navigateMailActions : undefined}
            ref={actions}
            onClickCapture={(event) => {
              if (expanded && event.target instanceof Element && event.target.closest('button')) {
                setExpanded(false);
                trigger.current?.focus();
              }
            }}
          >
            {items.slice(count)}
          </div>
        </div>
      )}
    </div>
  );
}

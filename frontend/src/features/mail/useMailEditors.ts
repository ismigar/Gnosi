import { useCallback, useRef, useState } from 'react';
import { useRequestContext } from '../../shared/hooks/useRequestContext';
import type { PendingMailSend } from './components/delayMailSend';

export interface MailOperation {
  readonly label: string;
  readonly phase: 'queued' | 'sending' | 'saving' | 'discarding' | 'recover' | 'sent';
  readonly pending?: PendingMailSend;
  readonly draftId: () => string | null;
  readonly error?: string;
}

interface Editor<T> {
  readonly id: number;
  readonly data: T;
  readonly operation?: MailOperation;
}

// Keep the original editor mounted, including local Files and rich text.
// Completion belongs to one editor, even if a newer one is already open.
export function useMailEditors<T>(autoRestore = true) {
  const next = useRef(0);
  const scope = JSON.stringify(useRequestContext());
  const [owner, setOwner] = useState(scope);
  const [items, setItems] = useState<readonly Editor<T>[]>([]);
  if (owner !== scope) {
    setOwner(scope);
    setItems([]);
  }
  const open = useCallback((data: T, draftId?: string | null) => {
    const id = ++next.current;
    setItems(previous => {
      if (previous.some(item => !item.operation)) return previous;
      if (draftId && previous.some(item => item.operation?.draftId() === draftId)) return previous;
      return [...previous, { id, data }];
    });
  }, []);
  const closeActive = useCallback(() => {
    setItems(previous => previous.filter(item => item.operation));
  }, []);
  const close = useCallback((id: number) => {
    setItems(previous => previous.filter(item => item.id !== id));
  }, []);
  const update = useCallback((id: number, operation: MailOperation, resume = false) => {
    setItems(previous => {
      const restore = (autoRestore || resume) && operation.phase === 'recover' && !previous.some(item => !item.operation && item.id !== id);
      return previous.map(item => item.id === id ? { ...item, operation: restore ? undefined : operation } : item);
    });
  }, [autoRestore]);

  const active = items.find(item => !item.operation);
  return { items, active, open, closeActive, close, update };
}

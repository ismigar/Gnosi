import { useVisitBlocker } from '../../shared/routing/visits';
import { useEffect } from 'react';
import { subscribeWindowEvent } from '../../shared/platform/browser-events';
import { toast } from '../../shared/notifications/toast';
import { useTranslation } from 'react-i18next';
import type { MailOperation } from './useMailEditors';
import { MailSendControls } from './components/MailSendCountdown';

interface Props {
  readonly busy?: boolean;
  readonly editors: {
    readonly items: readonly { readonly id: number; readonly operation?: MailOperation }[];
    readonly active?: unknown;
    readonly update: (id: number, operation: MailOperation, resume: boolean) => void;
  };
}

export function MailOperations({ editors, busy = false }: Props) {
  const { t } = useTranslation();
  const hasWork = editors.items.some(item => item.operation);
  useVisitBlocker(hasWork, () => { toast(t('mail.finish_operations'), { id: 'mail-pending' }); });
  useEffect(() => {
    if (!hasWork) return undefined;
    // Keep an in-memory editor (including Files) available until its outcome
    // is known. Internal mailbox actions, external links and new tabs stay usable.
    const stopClick = subscribeWindowEvent('click', event => {
      if (event.defaultPrevented || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey
        || !(event.target instanceof Element)) return;
      const link = event.target.closest('a[href]');
      if (!(link instanceof HTMLAnchorElement) || link.target === '_blank'
        || link.hasAttribute('download') || link.origin !== window.location.origin) return;
      event.preventDefault();
      event.stopPropagation();
      toast(t('mail.finish_operations'), { id: 'mail-pending' });
    }, true);
    const stopUnload = subscribeWindowEvent('beforeunload', event => { event.preventDefault(); });
    return () => { stopClick(); stopUnload(); };
  }, [hasWork, t]);
  if (!hasWork) return null;
  return (
    <div className="max-h-[30vh] shrink-0 overflow-auto border-b border-[var(--border-primary)] bg-[var(--bg-secondary)]">
      {editors.items.map(({ id, operation }) => operation && (
        <div key={id} data-mail-operation={operation.phase}
          className="flex flex-wrap items-center gap-2 px-4 py-2 text-sm text-[var(--text-primary)]">
          <strong className="min-w-0 flex-1 truncate" title={operation.label}>{operation.label}</strong>
          {operation.pending ? <MailSendControls pending={operation.pending} /> : (
            <span role="status">{operation.error ?? t(operation.phase === 'sent' ? 'mail.sent_ok' : `mail.operation_${operation.phase}`)}</span>
          )}
          {operation.phase === 'recover' && (
            <button type="button" className="gnosi-button gnosi-button--secondary" disabled={busy || Boolean(editors.active)}
              onClick={() => { editors.update(id, operation, true); }}>{t('mail.resume_message')}</button>
          )}
        </div>
      ))}
    </div>
  );
}

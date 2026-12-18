import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { fetchEditorialRetryStatus, retryEditorialSelection, type EditorialRetryStatus } from '../../../../../shared/api/resource-processing';
import { ResourceEditorialPreview } from '../../../../literature/records/process-resource/ResourceEditorialPreview';
import { BusySpinner } from '../../../../../shared/ui/loading/ActivityIndicator';

export function ResumeEditorialSelection({ resource, source, onUpdated }: {
  readonly resource: string; readonly source: string; readonly onUpdated: () => void;
}) {
  const { t } = useTranslation();
  const [status, setStatus] = useState<EditorialRetryStatus | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState(false);
  const [indexUpdated, setIndexUpdated] = useState(false);
  const previous = useRef<EditorialRetryStatus | null>(null);
  const notify = useRef(onUpdated);
  useEffect(() => { notify.current = onUpdated; }, [onUpdated]);
  const running = Boolean(status?.running);
  useEffect(() => {
    const controller = new AbortController();
    async function read() {
      try {
        const next = await fetchEditorialRetryStatus(resource, source, controller.signal);
        if (controller.signal.aborted) return;
        const prior = previous.current;
        previous.current = next;
        setStatus(next);
        setError(false);
        if (prior?.running && (next.completed !== prior.completed || !next.running)) notify.current();
        if (prior?.running && next.completed > prior.completed) setIndexUpdated(true);
      } catch {
        if (!controller.signal.aborted) setError(true);
      }
    }
    void read();
    const timer = running ? window.setInterval(() => { void read(); }, 2500) : undefined;
    return () => { controller.abort(); if (timer !== undefined) window.clearInterval(timer); };
  }, [resource, source, running]);
  async function begin() {
    setStarting(true);
    setError(false);
    try {
      const next = await retryEditorialSelection(resource, source);
      previous.current = next;
      setStatus(next);
    } catch {
      setError(true);
    } finally {
      setStarting(false);
    }
  }
  if (!status || (!status.available && !status.running && !error && !status.error && !indexUpdated)) return null;
  const blocked = status.error === 'editorial_retry_note_changed' || status.error === 'editorial_retry_source_changed';
  return <section className="vault-page-overview px-16 pb-2 space-y-2 text-sm" aria-label={t('llm_wiki.editorial_retry_title')}>
    {starting || status.running
      ? <p role="status" className="flex items-center gap-2"><BusySpinner size={14} />
        {t('llm_wiki.editorial_retry_working', { count: status.remaining })}</p>
      : <>
        {status.available && !blocked && <button type="button" className="px-3 py-2 rounded-md border border-[var(--border-primary)] font-bold"
          onClick={() => { void begin(); }}>{t('llm_wiki.editorial_retry_title')}</button>}
        {status.available && !blocked && <p className="text-[var(--text-secondary)]">{t('llm_wiki.editorial_retry_help')}</p>}
      </>}
    {blocked ? <p role="status">{t('llm_wiki.editorial_retry_changed')}</p>
      : (error || status.error) && <p role="alert">{t('llm_wiki.editorial_retry_error')}</p>}
    {indexUpdated && !running && <p role="status">{t('llm_wiki.editorial_retry_refresh_index')}</p>}
    {status.available && !status.running && !starting && <ResourceEditorialPreview resourceId={resource} tableId={source} />}
  </section>;
}

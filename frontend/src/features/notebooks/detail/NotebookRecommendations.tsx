import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { GnosiApiError } from '../../../shared/api/errors';
import {
  importLiteratureWorks, recommendNotebookWorks, type LiteratureRecommendations,
} from '../../../shared/api/literature';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';

type Feedback =
  | { kind: 'rate_limited'; waitSeconds?: number }
  | { kind: 'unavailable' | 'search_error' | 'import_error' };

function searchFeedback(error: unknown): Feedback {
  if (!(error instanceof GnosiApiError)) return { kind: 'search_error' };
  const payload = error.payload;
  const detail = payload && typeof payload === 'object' && 'detail' in payload ? payload.detail : payload;
  const typed = detail && typeof detail === 'object' && 'code' in detail && detail.code === 'notebook_recommendations_rate_limited';
  // Older backends flatten the provider's 429 into a 502 with this exact detail.
  const legacy = error.status === 502 && detail === 'The repository rate limit was reached.';
  if (typed || legacy || error.status === 429) {
    const bodySeconds = detail && typeof detail === 'object' && 'retry_after_seconds' in detail
      ? detail.retry_after_seconds : undefined;
    const header = error.response.headers.get('Retry-After')?.trim() ?? '';
    const candidate = typeof bodySeconds === 'number' ? bodySeconds : /^[0-9]+$/u.test(header) ? Number(header) : undefined;
    if (typeof candidate === 'number' && Number.isFinite(candidate) && candidate > 0) {
      return { kind: 'rate_limited', waitSeconds: Math.min(86_400, Math.ceil(candidate)) };
    }
    return { kind: 'rate_limited' };
  }
  return { kind: error.status >= 500 ? 'unavailable' : 'search_error' };
}

export function NotebookRecommendations({ notebookId, onImport }: {
  notebookId: string;
  onImport: () => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [result, setResult] = useState<LiteratureRecommendations | null>(null);
  const [busy, setBusy] = useState<'search' | 'import' | null>(null);
  const [feedback, setFeedback] = useState<Feedback | null>(null);

  async function search() {
    setBusy('search');
    setFeedback(null);
    try {
      setResult(await recommendNotebookWorks(notebookId));
    } catch (error) {
      setFeedback(searchFeedback(error));
    } finally {
      setBusy(null);
    }
  }

  async function add(work: LiteratureRecommendations['works'][number]) {
    setBusy('import');
    setFeedback(null);
    try {
      await importLiteratureWorks([work], undefined, notebookId);
      setResult((previous) => previous ? {
        ...previous, works: previous.works.filter((item) => item.id !== work.id),
      } : null);
      await onImport();
    } catch {
      setFeedback({ kind: 'import_error' });
    } finally {
      setBusy(null);
    }
  }

  const searchFailed = feedback !== null && feedback.kind !== 'import_error';
  let message = '';
  switch (feedback?.kind) {
    case 'rate_limited':
      message = feedback.waitSeconds === undefined
        ? t('notebooks.recommendations_rate_limited')
        : t('notebooks.recommendations_rate_limited_wait', { count: feedback.waitSeconds });
      break;
    case 'unavailable':
      message = t('notebooks.recommendations_unavailable');
      break;
    case 'search_error':
      message = t('notebooks.recommendations_error');
      break;
    case 'import_error':
      message = t('notebooks.recommendations_import_error');
      break;
  }

  return (
    <details className="notebook-ungrouped-section">
      <summary>{t('notebooks.recommendations_title')}</summary>
      <p>{t('notebooks.recommendations_scope')}</p>
      <button type="button" className="btn-gnosi-secondary" disabled={busy !== null} onClick={() => void search()}>
        {busy === 'search'
          ? <LoadingIndicator>{t('notebooks.recommendations_searching')}</LoadingIndicator>
          : searchFailed ? t('notebooks.recommendations_retry') : t('notebooks.recommendations_find')}
      </button>
      {message && <p role="alert">{message}</p>}
      {result?.works.length ? <ul>{result.works.map((work) => (
        <li key={work.id}>
          {work.title}{work.year ? ` · ${String(work.year)}` : ''}
          <button type="button" className="btn-gnosi-secondary" disabled={busy !== null} onClick={() => void add(work)}>
            {t('common.add')}
          </button>
        </li>
      ))}</ul> : result && !searchFailed && busy !== 'search' && (
        <p role="status">{t('notebooks.recommendations_empty')}</p>
      )}
    </details>
  );
}

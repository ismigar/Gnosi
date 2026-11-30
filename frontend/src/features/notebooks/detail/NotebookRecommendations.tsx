import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { apiErrorDetail } from '../../../shared/api/errors';
import {
  importLiteratureWorks, recommendNotebookWorks, type LiteratureRecommendations,
} from '../../../shared/api/literature';

export function NotebookRecommendations({ notebookId, onImport }: {
  notebookId: string;
  onImport: () => Promise<unknown>;
}) {
  const { t } = useTranslation();
  const [result, setResult] = useState<LiteratureRecommendations | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function search() {
    setBusy(true);
    setError('');
    try {
      setResult(await recommendNotebookWorks(notebookId));
    } catch (error) {
      setError(apiErrorDetail(error, t('notebooks.recommendations_error')));
    } finally {
      setBusy(false);
    }
  }

  async function add(work: LiteratureRecommendations['works'][number]) {
    setBusy(true);
    setError('');
    try {
      await importLiteratureWorks([work], undefined, notebookId);
      setResult((previous) => previous ? {
        ...previous, works: previous.works.filter((item) => item.id !== work.id),
      } : null);
      await onImport();
    } catch (error) {
      setError(apiErrorDetail(error, t('notebooks.recommendations_error')));
    } finally {
      setBusy(false);
    }
  }

  return (
    <details className="notebook-ungrouped-section">
      <summary>{t('notebooks.recommendations_title')}</summary>
      <p>{t('notebooks.recommendations_scope')}</p>
      <button type="button" className="btn-gnosi-secondary" disabled={busy} onClick={() => void search()}>
        {t(busy ? 'common.loading' : 'notebooks.recommendations_find')}
      </button>
      {error && <p role="alert">{error}</p>}
      {result && (result.works.length ? <ul>{result.works.map((work) => (
        <li key={work.id}>
          {work.title}{work.year ? ` · ${String(work.year)}` : ''}
          <button type="button" className="btn-gnosi-secondary" disabled={busy} onClick={() => void add(work)}>
            {t('common.add')}
          </button>
        </li>
      ))}</ul> : <p>{t('notebooks.recommendations_empty')}</p>)}
    </details>
  );
}

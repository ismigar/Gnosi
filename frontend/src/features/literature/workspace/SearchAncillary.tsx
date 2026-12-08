import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { useContext, type RefObject } from 'react';
import { AuthContext } from '../../../shared/auth/auth-context';
import { useActiveVaultId } from '../../../shared/hooks/useActiveVaultId';
import {
  Eye,
  FilePlus2,

  Plus,
  } from 'lucide-react';

import { authorLine } from './literatureModel';
import { AiProposal } from './SearchControls';
import { SearchHistory } from './SearchHistory';
import { searchHistoryStorageKey } from './searchHistoryArchive';
import type { LiteratureSearchController } from './useLiteratureSearch';
import type { ManualKind, Translate } from './literatureTypes';

interface SearchAncillaryProps {
  readonly controller: LiteratureSearchController;
  readonly language: string;
  readonly queryInputRef: RefObject<HTMLInputElement | null>;
  readonly t: Translate;
}

export function SearchAncillary({
  controller,
  language,
  queryInputRef,
  t,
}: SearchAncillaryProps) {
  const { actions, setters, state } = controller;
  const manualWork = state.manualWork;
  const vaultId = useActiveVaultId();
  const userId = useContext(AuthContext)?.user?.id ?? null;
  const historyStorage = searchHistoryStorageKey(vaultId, userId);
  return (
    <>
      {state.showHistory && (
        <SearchHistory key={historyStorage.name} storage={historyStorage}
          searches={state.searchHistory} status={state.historyStatus} activeId={state.searchResult?.id}
          onRefresh={() => { void actions.loadSearchHistory(); }}
          onOpen={actions.openSearch} t={t} />
      )}
      {state.aiProposal && (
        <AiProposal
          language={language}
          onClose={() => { setters.setAiProposal(null); }}
          onSearch={(nextQuery) => {
            setters.setQuery(nextQuery);
            setters.setSourceQueries({});
            void actions.executeSearch(nextQuery);
          }}
          onUseQuery={(nextQuery) => {
            setters.setQuery(nextQuery);
            setters.setSourceQueries({});
            setters.setAiProposal(null);
            queryInputRef.current?.focus();
          }}
          onUseSourceQuery={(nextQuery) => { setters.setSourceQueries((current) => ({
            ...current,
            [state.aiProposal?.result.source_id ?? '']: nextQuery,
          })); }}
          proposal={state.aiProposal}
          t={t}
        />
      )}
      <details className="literature-manual-capture">
        <summary>{t('literature.manual.title')}</summary>
        <p>{t('literature.manual.help')}</p>
        <form onSubmit={(event) => void actions.captureManualWork(event)}>
          <select
            aria-label={t('literature.manual.kind')}
            onChange={(event) => { setters.setManualKind(event.target.value as ManualKind); }}
            value={state.manualKind}
          >
            {(['auto', 'doi', 'pmid', 'arxiv', 'isbn', 'url'] as const).map((kind) => (
              <option key={kind} value={kind}>{t(`literature.manual.kind_${kind}`)}</option>
            ))}
          </select>
          <input
            aria-label={t('literature.manual.value')}
            onChange={(event) => { setters.setManualValue(event.target.value); }}
            placeholder={t('literature.manual.placeholder')}
            value={state.manualValue}
          />
          <button
            className="btn-gnosi-secondary"
            disabled={!state.manualValue.trim() || state.busy === 'manual'}
            type="submit"
          >
            {state.busy === 'manual'
              ? <BusySpinner size={14} />
              : <Plus size={14} />}
            {' '}{t('literature.manual.preview')}
          </button>
        </form>
        {manualWork && (
          <article>
            <div>
              <strong>{manualWork.title}</strong>
              <small>
                {authorLine(manualWork)} {manualWork.year
                  ? `· ${String(manualWork.year)}`
                  : ''}
              </small>
            </div>
            <div>
              <button
                className="btn-gnosi btn-gnosi-secondary"
                onClick={() => { setters.setPreview(manualWork); }}
                type="button"
              >
                <Eye size={14} /> {t('literature.result.view')}
              </button>
              <button
                className="btn-gnosi btn-gnosi-primary"
                disabled={manualWork.in_resources}
                onClick={() => void actions.importWorks([manualWork])}
                type="button"
              >
                <FilePlus2 size={14} />
                {' '}{manualWork.in_resources
                  ? t('literature.result.already_added')
                  : t('literature.result.add')}
              </button>
            </div>
          </article>
        )}
      </details>
    </>
  );
}

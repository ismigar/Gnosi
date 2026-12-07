import { useRef, useState } from 'react';
import { Archive, ArchiveRestore } from 'lucide-react';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { readStorage, readStorageResult, writeStorage } from '../../../shared/platform/browser-storage';
import { TERMINAL_SEARCH_STATES } from './literatureModel';
import {
  searchHistoryStorageKey,
  splitSearchHistory,
  updateSearchHistoryArchive,
  type SearchHistoryEntry,
} from './searchHistoryArchive';
import type { Translate } from './literatureTypes';

interface SearchHistoryProps {
  readonly storage: ReturnType<typeof searchHistoryStorageKey>;
  readonly searches: readonly SearchHistoryEntry[];
  readonly activeId?: string;
  readonly onRefresh: () => void;
  readonly onOpen: (id: string) => void;
  readonly t: Translate;
}

export function SearchHistory({ storage, searches, activeId, onRefresh, onOpen, t }: SearchHistoryProps) {
  const [saved, setSaved] = useState(() => readStorage(storage) ?? []);
  const [showArchived, setShowArchived] = useState(false);
  const [notice, setNotice] = useState('');
  const archiveViewRef = useRef<HTMLButtonElement>(null);
  const { active, archived } = splitSearchHistory(searches, saved);
  const current = showArchived ? archived : active;
  const eligible = current.filter((entry) => TERMINAL_SEARCH_STATES.has(entry.state));

  function change(entries: readonly SearchHistoryEntry[], archive: boolean) {
    const persisted = readStorageResult(storage);
    if (!persisted.ok) {
      setNotice(t('literature.search.archive_error'));
      return;
    }
    const next = updateSearchHistoryArchive(persisted.value ?? [], entries, archive);
    if (!writeStorage(storage, next)) {
      setNotice(t('literature.search.archive_error'));
      return;
    }
    archiveViewRef.current?.focus();
    setSaved(next);
    setNotice(t(archive ? 'literature.search.archive_saved' : 'literature.search.archive_restored', { count: entries.length }));
  }

  return (
    <div className="literature-search-history">
      <header>
        <strong>{t(showArchived ? 'literature.search.archive_title' : 'literature.search.history')}</strong>
        <div className="literature-search-history__actions">
          <button type="button" className="literature-link-button" ref={archiveViewRef}
            aria-pressed={showArchived}
            onClick={() => { setShowArchived(!showArchived); setNotice(''); }}>
            {showArchived ? t('literature.search.archive_back') : t('literature.search.archive_show', { count: archived.length })}
          </button>
          {eligible.length > 0 && (
            <button type="button" className="literature-link-button" onClick={() => { change(eligible, !showArchived); }}>
              {showArchived ? t('literature.search.archive_restore_all') : t('literature.search.archive_all')}
            </button>
          )}
          {!showArchived && <RefreshButton label={t('literature.search.refresh_history')} onClick={onRefresh} />}
        </div>
      </header>
      {notice && <p className="literature-search-history__notice" role="status">{notice}</p>}
      {current.length === 0 && (
        <p className="literature-search-history__notice">
          {t(showArchived ? 'literature.search.archive_empty' : 'literature.search.no_history')}
        </p>
      )}
      {current.map((item) => {
        const actionLabel = t(showArchived ? 'literature.search.archive_restore_one' : 'literature.search.archive_one', { query: item.query ?? '' });
        const ActionIcon = showArchived ? ArchiveRestore : Archive;
        return (
          <div className={`literature-search-history__row${activeId === item.id ? ' is-active' : ''}`} key={item.id}>
            <button className="literature-search-history__open" onClick={() => { onOpen(item.id); }} type="button">
              <span>{item.query}</span>
              <small>
                {t(`literature.search.state.${item.state}`)} ·{' '}
                {t('literature.search.result_count', { count: item.result_count ?? 0 })}
              </small>
            </button>
            {TERMINAL_SEARCH_STATES.has(item.state) && (
              <button type="button" className="literature-link-button literature-search-history__entry-action"
                aria-label={actionLabel} title={actionLabel} onClick={() => { change([item], !showArchived); }}>
                <ActionIcon size={16} aria-hidden="true" />
              </button>
            )}
          </div>
        );
      })}
    </div>
  );
}

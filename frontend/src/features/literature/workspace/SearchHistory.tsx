import { BusySpinner, LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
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
import type { SearchHistoryStatus } from './useSearchHistory';
import type { Translate } from './literatureTypes';

interface SearchHistoryProps {
  readonly storage: ReturnType<typeof searchHistoryStorageKey>;
  readonly searches: readonly SearchHistoryEntry[];
  readonly activeId?: string;
  readonly status: SearchHistoryStatus;
  readonly onRefresh: () => void;
  readonly onOpen: (id: string) => Promise<void>;
  readonly t: Translate;
}

export function SearchHistory({ storage, searches, status, activeId, onRefresh, onOpen, t }: SearchHistoryProps) {
  const [saved, setSaved] = useState(() => readStorage(storage) ?? []);
  const [showArchived, setShowArchived] = useState(false);
  const [notice, setNotice] = useState('');
  const [openingId, setOpeningId] = useState<string>();
  const pendingOpen = useRef<{ id: string } | null>(null);
  const archiveViewRef = useRef<HTMLButtonElement>(null);
  const { active, archived } = splitSearchHistory(searches, saved);
  const current = showArchived ? archived : active;
  const loading = status === 'idle' || status === 'loading';
  const eligible = current.filter((entry) => TERMINAL_SEARCH_STATES.has(entry.state));

  async function open(id: string) {
    if (pendingOpen.current?.id === id) return;
    const pending = { id };
    pendingOpen.current = pending;
    setOpeningId(id);
    setNotice('');
    try {
      await onOpen(id);
    } catch {
      if (pendingOpen.current === pending) setNotice(t('literature.search.load_error'));
    } finally {
      if (pendingOpen.current === pending) {
        pendingOpen.current = null;
        setOpeningId(undefined);
      }
    }
  }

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
          {(!showArchived || status === 'error') && <RefreshButton label={t('literature.search.refresh_history')} loading={loading} onClick={onRefresh} />}
        </div>
      </header>
      <p className="sr-only" role="status">{openingId ? t('literature.search.opening_history') : ''}</p>
      {notice && <p className="literature-search-history__notice" role="status">{notice}</p>}
      {loading && <p className="literature-search-history__notice"><LoadingIndicator>{t('literature.search.loading_history')}</LoadingIndicator></p>}
      {status === 'error' && <p className="literature-search-history__notice" role="alert">{t('literature.search.history_load_error')}</p>}
      {current.length === 0 && status === 'loaded' && (
        <p className="literature-search-history__notice">
          {t(showArchived ? 'literature.search.archive_empty' : 'literature.search.no_history')}
        </p>
      )}
      {current.map((item) => {
        const actionLabel = t(showArchived ? 'literature.search.archive_restore_one' : 'literature.search.archive_one', { query: item.query ?? '' });
        const ActionIcon = showArchived ? ArchiveRestore : Archive;
        const opening = openingId === item.id;
        return (
          <div className={`literature-search-history__row${activeId === item.id ? ' is-active' : ''}`} key={item.id}>
            <button className="literature-search-history__open" aria-busy={opening || undefined}
              onClick={() => { void open(item.id); }} type="button">
              <span>{item.query}</span>
              {opening ? (
                <small className="literature-search-history__opening" aria-hidden="true">
                  <BusySpinner size={13} /> {t('literature.search.opening_history')}
                </small>
              ) : (
                <small>
                  {t(`literature.search.state.${item.state}`)} ·{' '}
                  {t('literature.search.result_count', { count: item.result_count ?? 0 })}
                </small>
              )}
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

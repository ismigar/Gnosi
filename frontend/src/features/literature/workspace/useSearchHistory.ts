import { useCallback, useEffect, useRef, useState } from 'react';
import { fetchLiteratureSearches } from '../../../shared/api/literature';
import { asSearch, type LiteratureSearchView } from './literatureTypes';

export type SearchHistoryStatus = 'idle' | 'loading' | 'loaded' | 'error';

export function useSearchHistory(visible: boolean) {
  const [searchHistory, setSearchHistory] = useState<readonly LiteratureSearchView[]>([]);
  const [historyStatus, setHistoryStatus] = useState<SearchHistoryStatus>('idle');
  const pending = useRef<Promise<void> | null>(null);

  const loadSearchHistory = useCallback(() => {
    if (pending.current) return pending.current;
    setHistoryStatus('loading');
    const request = Promise.resolve().then(() => fetchLiteratureSearches(50)).then(
      (searches) => { setSearchHistory(searches.map(asSearch)); setHistoryStatus('loaded'); },
    ).catch(() => { setHistoryStatus('error'); }).finally(() => { pending.current = null; });
    pending.current = request;
    return request;
  }, []);

  useEffect(() => {
    if (visible) void Promise.resolve().then(loadSearchHistory);
  }, [visible, loadSearchHistory]);

  return { searchHistory, historyStatus, loadSearchHistory };
}

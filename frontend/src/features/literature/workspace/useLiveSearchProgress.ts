import { useCallback, useEffect, useRef } from 'react';
import type { RefObject } from 'react';

import { apiErrorDetail } from '../../../shared/api/errors';
import { fetchLiteratureSearch } from '../../../shared/api/literature';
import { openEventStream, supportsEventStreams } from '../../../shared/api/specialized-transports';
import {
  SEARCH_EVENTS,
  SEARCH_PAGE_SIZE,
  TERMINAL_SEARCH_STATES,
} from './literatureModel';
import { asSearch, type LiteratureSearchView, type Translate } from './literatureTypes';

interface UseLiveSearchProgressOptions {
  readonly loadSearchHistory: () => Promise<void>;
  readonly resultOffsetRef: RefObject<number>;
  readonly setError: (message: string) => void;
  readonly setSearchResult: (next: LiteratureSearchView | null) => void;
  readonly t: Translate;
}

export function useLiveSearchProgress({
  loadSearchHistory,
  resultOffsetRef,
  setError,
  setSearchResult,
  t,
}: UseLiveSearchProgressOptions) {
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const eventSourceRef = useRef<EventSource | null>(null);
  const eventCursorRef = useRef(0);
  const refreshFailuresRef = useRef(0);
  const refreshInFlightRef = useRef<string | null>(null);
  const refreshQueuedRef = useRef(false);
  const refreshGenerationRef = useRef(0);

  const stopProgress = useCallback(() => {
    refreshGenerationRef.current += 1;
    refreshInFlightRef.current = null;
    refreshQueuedRef.current = false;
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
  }, []);

  const resetProgressState = useCallback(() => {
    stopProgress();
    refreshFailuresRef.current = 0;
    eventCursorRef.current = 0;
  }, [stopProgress]);

  useEffect(() => () => { stopProgress(); }, [stopProgress]);

  const refreshSearch = useCallback(async (
    searchId: string,
    offset = resultOffsetRef.current,
    options: { reportError?: boolean } = {},
  ): Promise<LiteratureSearchView | null> => {
    const generation = refreshGenerationRef.current;
    try {
      const nextSearch = asSearch(
        await fetchLiteratureSearch(searchId, offset, SEARCH_PAGE_SIZE),
      );
      if (refreshGenerationRef.current !== generation) {
        return null;
      }
      refreshFailuresRef.current = 0;
      setError('');
      setSearchResult(nextSearch);
      if (TERMINAL_SEARCH_STATES.has(nextSearch.state)) {
        stopProgress();
        void loadSearchHistory();
      }
      return nextSearch;
    } catch (requestError) {
      if (refreshGenerationRef.current !== generation) {
        return null;
      }
      refreshFailuresRef.current += 1;
      if (options.reportError || refreshFailuresRef.current >= 2) {
        setError(apiErrorDetail(requestError, t('literature.search.refresh_error')));
      }
      if (refreshFailuresRef.current >= 3) {
        stopProgress();
      }
      return null;
    }
  }, [loadSearchHistory, resultOffsetRef, setError, setSearchResult, stopProgress, t]);

  const scheduleLiveRefresh = useCallback((searchId: string) => {
    const generation = refreshGenerationRef.current;
    if (refreshInFlightRef.current === searchId) {
      refreshQueuedRef.current = true;
      return;
    }
    refreshInFlightRef.current = searchId;
    const consumeQueued = (): boolean => {
      if (refreshGenerationRef.current !== generation || refreshInFlightRef.current !== searchId) {
        return false;
      }
      const queued = refreshQueuedRef.current;
      refreshQueuedRef.current = false;
      return queued;
    };
    void (async () => {
      try {
        do {
          refreshQueuedRef.current = false;
          const loaded = await refreshSearch(searchId);
          if (
            refreshGenerationRef.current !== generation
            || refreshInFlightRef.current !== searchId
          ) {
            break;
          }
          const isActive = Boolean(eventSourceRef.current || pollRef.current);
          const isTerminal = loaded ? TERMINAL_SEARCH_STATES.has(loaded.state) : false;
          if (!isActive || isTerminal) {
            refreshQueuedRef.current = false;
            break;
          }
        } while (consumeQueued());
      } finally {
        if (
          refreshGenerationRef.current === generation
          && refreshInFlightRef.current === searchId
        ) {
          refreshInFlightRef.current = null;
        }
      }
    })();
  }, [refreshSearch]);

  const startPolling = useCallback((searchId: string) => {
    if (pollRef.current) clearInterval(pollRef.current);
    pollRef.current = setInterval(() => { scheduleLiveRefresh(searchId); }, 1_500);
  }, [scheduleLiveRefresh]);

  const followSearch = useCallback((searchId: string) => {
    stopProgress();
    if (!supportsEventStreams()) {
      startPolling(searchId);
      return;
    }
    const stream = openEventStream(
      `/api/vault/literature/searches/${encodeURIComponent(searchId)}/events?after=${eventCursorRef.current.toString()}`,
    );
    eventSourceRef.current = stream;
    SEARCH_EVENTS.forEach((eventName) => { stream.addEventListener(eventName, (event) => {
      const sequence = event instanceof MessageEvent ? Number(event.lastEventId || 0) : 0;
      if (sequence > eventCursorRef.current) eventCursorRef.current = sequence;
      scheduleLiveRefresh(searchId);
    }); });
    stream.onerror = () => {
      if (eventSourceRef.current === stream) {
        stream.close();
        eventSourceRef.current = null;
        startPolling(searchId);
      }
    };
  }, [scheduleLiveRefresh, startPolling, stopProgress]);

  return {
    followSearch,
    refreshSearch,
    resetProgressState,
    stopProgress,
  };
}

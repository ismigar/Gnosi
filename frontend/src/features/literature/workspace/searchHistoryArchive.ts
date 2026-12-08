import { defineStorageKey, jsonStorageCodec } from '../../../shared/platform/browser-storage';
import { TERMINAL_SEARCH_STATES } from './literatureModel';

export interface SearchHistoryEntry {
  readonly id: string;
  readonly query?: string;
  readonly state: string;
  readonly result_count?: number;
}

export interface ArchivedSearchEntry extends SearchHistoryEntry {
  readonly archived: boolean;
}

function isArchiveEntry(value: unknown): value is ArchivedSearchEntry {
  return typeof value === 'object' && value !== null
    && 'id' in value && typeof value.id === 'string' && value.id.length > 0
    && 'state' in value && typeof value.state === 'string' && TERMINAL_SEARCH_STATES.has(value.state)
    && 'archived' in value && typeof value.archived === 'boolean'
    && (!('query' in value) || typeof value.query === 'string')
    && (!('result_count' in value) || (typeof value.result_count === 'number' && Number.isFinite(value.result_count)));
}

export function searchHistoryStorageKey(vaultId: string, userId: string | null) {
  return defineStorageKey(
    'gnosi:literature-search-history:v1:' + JSON.stringify([vaultId, userId]),
    jsonStorageCodec<readonly ArchivedSearchEntry[]>(
      (value): value is readonly ArchivedSearchEntry[] => Array.isArray(value) && value.every(isArchiveEntry),
    ),
  );
}

export function splitSearchHistory(
  recent: readonly SearchHistoryEntry[],
  saved: readonly ArchivedSearchEntry[],
) {
  const hidden = new Set(saved.filter((entry) => entry.archived).map((entry) => entry.id));
  const recentIds = new Set(recent.map((entry) => entry.id));
  return {
    active: [
      ...recent.filter((entry) => !hidden.has(entry.id) || !TERMINAL_SEARCH_STATES.has(entry.state)),
      ...saved.filter((entry) => !entry.archived && !recentIds.has(entry.id)),
    ],
    archived: saved.filter((entry) => entry.archived),
  };
}

export function updateSearchHistoryArchive(
  saved: readonly ArchivedSearchEntry[],
  entries: readonly SearchHistoryEntry[],
  archived: boolean,
): readonly ArchivedSearchEntry[] {
  const changed = entries.filter((entry) => TERMINAL_SEARCH_STATES.has(entry.state));
  const next = new Map(saved.map((entry) => [entry.id, entry]));
  for (const { id, query, result_count, state } of changed) {
    if (!archived && !next.get(id)?.archived) continue;
    next.set(id, { id, query, result_count, state, archived });
  }
  return [...next.values()];
}

import { describe, expect, it } from 'vitest';
import {
  searchHistoryStorageKey,
  splitSearchHistory,
  updateSearchHistoryArchive,
} from './searchHistoryArchive';

const finished = { id: 'old', query: 'older item', result_count: 42, state: 'completed' };
const active = { id: 'running', query: 'running item', state: 'running' };

describe('recoverable search history', () => {
  it('only archives terminal entries and recovers results that have aged out of the recent list', () => {
    const saved = updateSearchHistoryArchive([], [finished, active], true);
    expect(splitSearchHistory([active], saved)).toEqual({
      active: [active], archived: [{ ...finished, archived: true }],
    });
    const recovered = updateSearchHistoryArchive(saved, [finished], false);
    expect(splitSearchHistory([active], recovered).active.map((entry) => entry.id)).toEqual(['running', 'old']);
    expect(splitSearchHistory([finished, active], recovered).active).toEqual([finished, active]);
  });

  it('isolates the archive by vault and account without duplicate entries', () => {
    const keys = [searchHistoryStorageKey('vault', 'person'), searchHistoryStorageKey('vault', 'other'),
      searchHistoryStorageKey('other', 'person'), searchHistoryStorageKey('vault', null)];
    expect(new Set(keys.map((key) => key.name)).size).toBe(4);
    expect(updateSearchHistoryArchive([], [finished, finished], true)).toHaveLength(1);
    expect(updateSearchHistoryArchive([], [finished], false)).toEqual([]);
  });
});

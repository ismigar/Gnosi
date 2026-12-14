import { describe, expect, it, vi } from 'vitest';

import { getActiveVaultId } from '../../../shared/api/vault-context';
import { readerPosition } from './zoteroReaderPosition';

vi.mock('../../../shared/api/vault-context', () => ({
  getActiveVaultId: vi.fn(() => 'one'),
  getActiveVaultSlug: () => 'main',
}));

describe('reader positions', () => {
  it.each([
    ['epub', { cfi: '/6/2!/4', cfiElementOffset: 32 }],
    ['snapshot', { scrollYPercent: 42 }],
  ] as const)('keeps only the %s position in its own vault', (kind, state) => {
    const src = '/api/vault/library/book.' + kind;
    readerPosition(src, kind).save({ ...state, savedPageMapping: 'large', scale: 3 });
    vi.mocked(getActiveVaultId).mockReturnValueOnce('two');
    expect(readerPosition(src, kind).initialOptions()).toEqual({});
    expect(readerPosition(src, kind).initialOptions()).toEqual({ primaryViewState: state });
  });
});

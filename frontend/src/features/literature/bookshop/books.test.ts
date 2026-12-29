import { afterEach, expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { acquireBook, type Edition, type Offer, type ShelfBook } from '../../../shared/api/bookshop';
import { fetchVaultPage, patchVaultPage, type VaultPage } from '../../../shared/api/vaults';
import { groupBooks, matches, offerLink, registerEdition, setWish, wishes } from './books';

vi.mock('../../../shared/api/bookshop', () => ({ acquireBook: vi.fn() }));
vi.mock('../../../shared/api/vaults', () => ({ fetchVaultPage: vi.fn(), patchVaultPage: vi.fn() }));
const scope = currentRequestContext();
const apple: Offer = { title: 'Núvol', author: 'A Writer', source: 'Apple Books', code: '123',
    price: 4.99, ebook: true, year: '2025', isbn: '' };
const google: Offer = { ...apple, author: 'Writer, A', source: 'Google Books', code: 'a1', price: 0 };
const edition: Edition = { title: apple.title, author: apple.author, vendor: 'Amazon', format: 'Kindle', code: '', year: '2024', isbn: '' };
const book: ShelfBook = { id: 'one', title: 'Nuvol', author: 'A Writer', isbn: '0306406152', apple: '', editions: [] };

afterEach(() => {
    vi.resetAllMocks();
    setWish(scope, [apple, google], false);
});

it('compares offers without conflating authors and keeps zero prices', () => {
    const other = { ...google, code: 'b2', author: 'Other' };
    expect(groupBooks([apple, google, other, apple])).toEqual([[google, apple], [other]]);
    expect(matches([other], book)).toBe(false);
    expect(matches([google], book)).toBe(true);
    expect(matches([{ ...other, isbn: '9780306406157' }], book)).toBe(true);
    expect(offerLink(apple)).toBe('https://books.apple.com/es/book/id123');
});

it('persists wishes per scope without retaining stale prices', () => {
    setWish(scope, [apple, google], true);
    expect(wishes(scope).map(o => o.price)).toEqual([null, null]);
    expect(wishes({ ...scope, vaultId: 'other' })).toEqual([]);
    expect(() => setWish({ ...scope, userId: 'other' }, [apple], true)).toThrow();
    expect(setWish(scope, [google], false)).toEqual([]);
});

it('preserves prior editions and uses the current ETag only in the intended table', async () => {
    vi.mocked(acquireBook).mockResolvedValue(book);
    const previous = { ...edition, year: '2022' };
    const page: VaultPage = { id: 'one', etag: 'r1', title: book.title, folder: '', content: '', resolved_table_id: 'refs',
        metadata: { bookshop_editions: [previous] } };
    vi.mocked(fetchVaultPage).mockResolvedValueOnce(page).mockResolvedValueOnce({ ...page, resolved_table_id: 'other' });
    await registerEdition(scope, 'refs', edition);
    expect(patchVaultPage).toHaveBeenCalledWith('one', { expected_etag: 'r1',
        metadata: { bookshop_editions: [previous, edition] } }, expect.objectContaining({ context: scope }));
    await expect(registerEdition(scope, 'refs', edition)).rejects.toThrow();
    vi.mocked(acquireBook).mockResolvedValue({ ...book, editions: [edition] });
    await registerEdition(scope, 'refs', edition);
    expect(patchVaultPage).toHaveBeenCalledTimes(1);
});

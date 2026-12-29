import { afterEach, expect, it } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { removeStorage, writeStorage } from '../../../shared/platform/browser-storage';
import { conflicts, destination, readShops, saveShops, selectedCatalogues, shopsKey, shortcutDestinations, type Shop } from './sources';

const scope = currentRequestContext();
const web: Shop = { enabled: true, name: 'Books', kind: 'web', template: 'https://books.example.org/?q={query}' };
const catalogue: Shop = { enabled: true, name: 'Google Books', kind: 'catalogue' };

afterEach(() => { removeStorage(shopsKey(scope)); });

it('keeps preferences local to the requesting user, workspace and vault and preserves order', () => {
    expect(readShops(scope)).toEqual([]);
    const list: Shop[] = [web, { ...catalogue, enabled: false }, { ...catalogue, name: 'Open Library' }];
    expect(saveShops(scope, list)).toBe(true);
    expect(readShops(scope)).toEqual(list);
    expect(selectedCatalogues(readShops(scope))).toEqual(['Open Library']);
    for (const other of [{ userId: 'other' }, { workspaceId: 'other' }, { vaultId: 'other' }]) {
        expect(readShops({ ...scope, ...other })).toEqual([]);
        expect(() => saveShops({ ...scope, ...other }, list)).toThrow();
    }
    expect(saveShops(scope, [])).toBe(true);
    expect(readShops(scope)).toEqual([]);
});

it('fails closed on unknown catalogues and malformed or ambiguous preferences', () => {
    for (const invalid of ['{', '[null]', JSON.stringify([{ ...catalogue, name: 'Unknown' }]),
        JSON.stringify([catalogue, catalogue]), JSON.stringify([{ ...web, template: 'http://example.org' }])]) {
        writeStorage(shopsKey(scope), invalid);
        expect(readShops(scope)).toEqual([]);
    }
    expect(conflicts([web], { ...web, name: 'Other' })).toBe(true);
    expect(conflicts([web], { ...web, name: 'BOOKS', template: 'https://example.org' })).toBe(true);
});

it('encodes values as data and leaves the destination fixed', () => {
    const url = destination('https://books.example.org/{titol}?q={query}&a={autor}&i={isbn}', 'La vall & el mar',
        { title: 'A/B', author: 'A + B #?', isbn: '9780140328721' });
    expect(url?.href).toBe('https://books.example.org/A%2FB?q=La%20vall%20%26%20el%20mar&a=A%20%2B%20B%20%23%3F&i=9780140328721');
    expect(destination('https://example.org/', 'private')?.href).toBe('https://example.org/');
    for (const template of ['javascript:alert(1)', 'http://books.example.org', 'https://{query}.example.org',
        'https://a:b@example.org/', 'https://example.org?q={unknown}', 'https://example.org\\@test.com']) {
        expect(destination(template, 'text')).toBeNull();
    }
});

it('uses each distinct edition with the requested fields even when the cheapest has no ISBN', () => {
    const book = { title: 'La vall', author: 'A. Riu', isbn: '' };
    const editions = ['', '9780140328721', '9780306406157', '9780140328721'].map(isbn => ({ ...book, isbn }));
    const template = 'https://example.org/books/{isbn}';
    expect(shortcutDestinations(template, editions).map(link => link.url.href)).toEqual([
        'https://example.org/books/9780140328721', 'https://example.org/books/9780306406157',
    ]);
    expect(shortcutDestinations(template, [book])).toEqual([]);
    expect(shortcutDestinations('https://example.org/?author={autor}', [{ ...book, author: ' ' }])).toEqual([]);
    expect(shortcutDestinations('https://example.org/?t={titol}', editions)).toHaveLength(1);
    expect(shortcutDestinations(template, 'text lliure')[0]?.url.href).toBe('https://example.org/books/text%20lliure');
});

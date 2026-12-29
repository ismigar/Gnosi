import { acquireBook, type Edition, type Offer, type ShelfBook } from '../../../shared/api/bookshop';
import type { RequestContext } from '../../../shared/api/request-context';
import { fetchVaultPage, patchVaultPage } from '../../../shared/api/vaults';
import { defineStorageKey, readStorage, stringStorageCodec, writeStorage } from '../../../shared/platform/browser-storage';
import { identity } from '../records/appleReadingSync';
import { assertLiteraturePdfScope } from '../workspace/literaturePdf';

export function normalize(text: string) {
    return text.normalize('NFKD').toLowerCase().replace(/[^\p{L}\p{N}]/gu, '');
}

export function workKey(book: Pick<Offer, 'title' | 'author'>) {
    return JSON.stringify([normalize(book.title), book.author.split(/[\s,;]+/u).map(normalize).filter(Boolean).sort()]);
}

export function isbnKey(value: string) {
    const clean = value.toUpperCase().replace(/[\s-]/gu, '');
    if (!/^\d{9}[\dX]$/u.test(clean)) return clean;
    const prefix = '978' + clean.slice(0, 9);
    let sum = 0;
    for (let i = 0; i < prefix.length; i++) sum += Number(prefix[i]) * (i % 2 ? 3 : 1);
    return prefix + String((10 - sum % 10) % 10);
}

export function groupBooks(offers: Offer[]) {
    const groups = new Map<string, Offer[]>();
    for (const offer of offers) {
        const key = offer.author ? workKey(offer) : offer.source + offer.code;
        const group = groups.get(key) ?? [];
        if (!group.some(row => row.code === offer.code && row.source === offer.source)) group.push(offer);
        groups.set(key, group);
    }
    return [...groups.values()].map(group => group.sort((a, b) => (a.price ?? Infinity) - (b.price ?? Infinity)));
}

export function matches(offers: Offer[], book: ShelfBook) {
    return offers.some(o => (o.source === 'Apple Books' && o.code === book.apple)
        || book.editions.some(e => e.code && o.source === e.vendor && o.code === e.code)
        || [book, ...book.editions].some(item => (o.isbn && isbnKey(item.isbn) === isbnKey(o.isbn))
            || (o.author && workKey(o) === workKey(item))));
}

export function offerLink(o: Offer) {
    const id = encodeURIComponent(o.code);
    if (o.source === 'Apple Books') return 'https://books.apple.com/es/book/id' + id;
    if (o.source === 'Google Books') return 'https://play.google.com/store/books/details?id=' + id;
    return 'https://openlibrary.org/works/' + id;
}

function wishKey(scope: RequestContext) {
    return defineStorageKey('gnosi.bookshop.wishes:' + identity(scope), stringStorageCodec);
}

function validOffer(item: unknown): item is Offer {
    if (!item || typeof item !== 'object') return false;
    const o: Record<string, unknown> = { ...item };
    return [o.author, o.title, o.isbn, o.year].every(v => typeof v === 'string')
        && typeof o.code === 'string' && /^[a-zA-Z0-9_-]{1,80}$/u.test(o.code)
        && typeof o.ebook === 'boolean' && o.price === null
        && (o.source === 'Apple Books' || o.source === 'Open Library' || o.source === 'Google Books');
}

export function wishes(scope: RequestContext): Offer[] {
    try {
        const data: unknown = JSON.parse(readStorage(wishKey(scope)) ?? '[]');
        return Array.isArray(data) ? data.filter(validOffer) : [];
    } catch { return []; }
}

export function setWish(scope: RequestContext, group: Offer[], add: boolean) {
    assertLiteraturePdfScope(scope);
    const list = wishes(scope).filter(row => !group.some(o => (o.source === row.source && o.code === row.code)
        || (o.author && workKey(row) === workKey(o))));
    if (add) list.push(...group.map(row => ({ ...row, price: null })));
    if (!writeStorage(wishKey(scope), JSON.stringify(list))) throw new Error('Storage unavailable');
    return list;
}

export function sameEdition(saved: unknown, edition: Edition) {
    if (!saved || typeof saved !== 'object') return false;
    const entry: Record<string, unknown> = { ...saved };
    return entry.vendor === edition.vendor && entry.format === edition.format
        && (edition.code ? entry.code === edition.code : entry.isbn === edition.isbn && entry.year === edition.year);
}

export async function registerEdition(scope: RequestContext, table: string, edition: Edition) {
    assertLiteraturePdfScope(scope);
    const book = await acquireBook(table, edition, scope);
    assertLiteraturePdfScope(scope);
    if (book.editions.some(e => sameEdition(e, edition))) return book;
    const page = await fetchVaultPage(book.id, undefined, scope);
    assertLiteraturePdfScope(scope);
    const stored: unknown = page.metadata.bookshop_editions ?? [];
    if (!Array.isArray(stored) || !page.etag || page.id !== book.id
        || page.resolved_table_id !== table || page.metadata.is_template) throw new Error('Changed target');
    const previous: unknown[] = stored;
    if (!previous.some((row: unknown) => sameEdition(row, edition))) {
        await patchVaultPage(book.id, { expected_etag: page.etag, metadata: { bookshop_editions: [...previous, edition] } },
            { context: scope, allowLocalSession: true });
    }
    return { ...book, editions: [...book.editions, edition] };
}

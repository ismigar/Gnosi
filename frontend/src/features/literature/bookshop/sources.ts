import type { Offer } from '../../../shared/api/bookshop';
import type { RequestContext } from '../../../shared/api/request-context';
import { defineStorageKey, readStorage, stringStorageCodec, writeStorage } from '../../../shared/platform/browser-storage';
import { identity } from '../records/appleReadingSync';
import { assertLiteraturePdfScope } from '../workspace/literaturePdf';

export const catalogues: Offer['source'][] = ['Apple Books', 'Google Books', 'Open Library'];
export type Shop = { kind: 'web'; name: string; template: string; enabled: boolean }
    | { kind: 'catalogue'; name: Offer['source']; enabled: boolean };

const token = /\{(query|titol|autor|isbn)\}/gu;
const unsafe = /[\p{Cc}\p{Cf}]/u;

type BookFields = Pick<Offer, 'title' | 'author' | 'isbn'>;

export function destination(template: string, query: string, book?: BookFields) {
    if (template.length > 2000 || unsafe.test(template) || /[\\\s]/u.test(template)
        || !/^https:\/\/[^/?#@{}%]+(?:[/?#]|$)/iu.test(template) || /[{}]/u.test(template.replace(token, ''))) return null;
    const values: Record<string, string> = {
        query, titol: book ? book.title : query, autor: book ? book.author : query, isbn: book ? book.isbn : query,
    };
    if (book && [...template.matchAll(token)].some(([, key]) => !values[key ?? '']?.trim())) return null;
    try {
        const url = new URL(template.replace(token, (_, key: string) => encodeURIComponent(values[key] ?? '')));
        return url.protocol === 'https:' && url.hostname && !url.username && !url.password ? url : null;
    } catch { return null; }
}

export function shortcutDestinations(template: string, target: string | readonly BookFields[]) {
    if (typeof target === 'string') {
        const url = destination(template, target);
        return url ? [{ url, isbn: '' }] : [];
    }
    const links = new Map<string, { url: URL; isbn: string }>();
    for (const book of target) {
        const query = book.isbn || [book.title, book.author].join(' ').trim();
        const url = destination(template, query, book);
        if (url && !links.has(url.href)) links.set(url.href, { url, isbn: book.isbn });
    }
    return [...links.values()];
}

function valid(value: unknown): value is Shop {
    if (!value || typeof value !== 'object') return false;
    const data: Record<string, unknown> = { ...value };
    if (typeof data.enabled !== 'boolean' || typeof data.name !== 'string' || !data.name.trim()
        || data.name.length > 80 || unsafe.test(data.name)) return false;
    if (data.kind === 'catalogue') return catalogues.some(name => name === data.name);
    return data.kind === 'web' && typeof data.template === 'string' && Boolean(destination(data.template, 'test'));
}

export function conflicts(shops: Shop[], next: Shop) {
    return shops.some(shop => shop.name.toLowerCase() === next.name.toLowerCase()
        || (next.kind === 'web' && shop.kind === 'web' && shop.template === next.template));
}

export function shopsKey(scope: RequestContext) {
    return defineStorageKey('gnosi.bookshop.sources.v1:' + identity(scope), stringStorageCodec);
}

export function readShops(scope: RequestContext): Shop[] {
    try {
        const rows: unknown = JSON.parse(readStorage(shopsKey(scope)) ?? '[]');
        if (!Array.isArray(rows) || !rows.every(valid)) return [];
        const list: Shop[] = [];
        for (const shop of rows) {
            if (conflicts(list, shop)) return [];
            list.push(shop);
        }
        return list;
    } catch { return []; }
}

export function saveShops(scope: RequestContext, list: Shop[]) {
    assertLiteraturePdfScope(scope);
    return list.every(valid) && writeStorage(shopsKey(scope), JSON.stringify(list));
}

export function selectedCatalogues(list: Shop[]) {
    return list.flatMap(shop => shop.enabled && shop.kind === 'catalogue' ? [shop.name] : []);
}

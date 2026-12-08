import type { Dispatch, SetStateAction } from 'react';
import { isRecord } from './readers';
import type { Page } from './types';

interface CatalogProjection {
    readonly pages: readonly Page[];
    readonly globalIndex: Record<string, string>;
}

/** Compare projected JSON, treating record key order as insignificant. */
function sameProjection(a: unknown, b: unknown): boolean {
    if (Object.is(a, b)) return true;
    if (Array.isArray(a) || Array.isArray(b)) {
        return Array.isArray(a) && Array.isArray(b) && a.length === b.length
            && a.every((value, i) => sameProjection(value, b[i]));
    }
    if (!isRecord(a) || !isRecord(b)) return false;
    const keys = Object.keys(a);
    return keys.length === Object.keys(b).length
        && keys.every(key => Object.hasOwn(b, key) && sameProjection(a[key], b[key]));
}

/** Share the same duplicate resolution for comparisons and application. */
export function deduplicateCatalogPages(pages: readonly Page[]): Page[] {
    const byId = new Map<string, Page>();
    for (const page of pages) {
        if (!page.id) continue;
        const previous = byId.get(page.id);
        if (!previous || (page.last_modified || '') > (previous.last_modified || '')) {
            byId.set(page.id, page);
        }
    }
    return [...byId.values()];
}

/** Polls check remote state, but only changed projections touch React state. */
export function applyExternalCatalog(
    current: CatalogProjection,
    incoming: CatalogProjection,
    syncPages: (pages: readonly Page[]) => void,
    setGlobalIndex: Dispatch<SetStateAction<Record<string, string>>>,
): void {
    const pages = deduplicateCatalogPages(incoming.pages);
    const pagesChanged = !sameProjection(current.pages, pages);
    if (pagesChanged) syncPages(pages);
    // syncPages can also queue a title-index merge. Reconcile against
    // the latest committed index, with the fetched index still authoritative.
    if (pagesChanged || !sameProjection(current.globalIndex, incoming.globalIndex)) {
        setGlobalIndex(previous => sameProjection(previous, incoming.globalIndex)
            ? previous : incoming.globalIndex);
    }
}

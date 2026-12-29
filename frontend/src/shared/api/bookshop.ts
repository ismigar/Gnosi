import type { components } from '../../generated/openapi';
import { apiClient } from './client';
import { unwrapApiResult } from './errors';
import { requestContextHeaders, type RequestContext } from './request-context';

export type Offer = components['schemas']['BookOffer'];
export type Edition = components['schemas']['Edition'];
export type ShelfBook = components['schemas']['ShelfBook'];
export type Shelf = components['schemas']['Shelf'];
export type BookSearch = components['schemas']['BookSearch'];

export async function searchBooks(query: string, sources: Offer['source'][], context: RequestContext, signal: AbortSignal) {
    return unwrapApiResult<BookSearch, unknown>(await apiClient.POST('/api/vault/literature/bookshop/search', {
        headers: requestContextHeaders(context), signal, body: { query, sources },
    }));
}

export async function libraryBooks(context: RequestContext, signal: AbortSignal) {
    return unwrapApiResult<Shelf, unknown>(await apiClient.GET('/api/vault/bookshop/shelf', {
        headers: requestContextHeaders(context), signal,
    }));
}

export async function acquireBook(tableId: string, edition: Edition, context: RequestContext) {
    return unwrapApiResult<ShelfBook, unknown>(await apiClient.POST('/api/vault/bookshop/acquisitions', {
        headers: requestContextHeaders(context), body: { edition, table_id: tableId },
    }));
}

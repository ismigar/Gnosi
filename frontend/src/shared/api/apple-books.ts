import type { components } from '../../generated/openapi';
import { apiClient } from './client';
import { unwrapApiResult } from './errors';
import { requestContextHeaders, type RequestContext } from './request-context';

export type AppleBook = components['schemas']['BookResult'];
export type BooksSelection = components['schemas']['BooksSelection'];

export async function appleBooks(body: BooksSelection, context: RequestContext, signal?: AbortSignal) {
    return unwrapApiResult<AppleBook[], unknown>(
        await apiClient.POST('/api/vault/apple-books', { body, headers: requestContextHeaders(context), signal }),
    );
}

export type AppleReading = components['schemas']['ReadingSnapshot'];
export type ReadingResult = components['schemas']['ReadingResponse'];

export async function readAppleBook(body: components['schemas']['ReadingRequest'], context: RequestContext) {
    return unwrapApiResult<ReadingResult, unknown>(
        await apiClient.POST('/api/vault/apple-books/reading', { body, headers: requestContextHeaders(context) }),
    );
}

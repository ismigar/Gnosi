import type { Middleware } from 'openapi-fetch';

import {
  emitAppEvent,
  type PageEtagConflictEventDetail,
} from '../platform/app-events';


export type { PageEtagConflictEventDetail } from '../platform/app-events';


type JsonObject = Record<string, unknown>;


interface EtagConflictDetail {
  readonly current_etag?: string;
  readonly error: 'etag_mismatch' | 'etag_mismatch_force';
  readonly expected_etag?: string;
  readonly message?: string;
}


const conflictByPage = new Map<string, EtagConflictDetail>();
const etagByPage = new Map<string, string>();
// Only reads started before a write, conflict or explicit reset become stale.
const readEpochs = new Map<string, symbol>();
const readEpoch = new WeakMap<Request, symbol>();
const PAGE_PATH_PATTERNS = [
  /^\/api\/vault\/pages\/([^/]+)\/?$/,
  /^\/api\/v1\/vaults\/[^/]+\/knowledge\/pages\/([^/]+)\/?$/,
] as const;


function asJsonObject(value: unknown): JsonObject | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as JsonObject
    : null;
}


function pageIdFromUrl(url: string): string | null {
  let pathname: string;
  try {
    pathname = new URL(url, 'http://localhost').pathname;
  } catch {
    return null;
  }

  for (const pattern of PAGE_PATH_PATTERNS) {
    const encodedPageId = pathname.match(pattern)?.[1];
    if (!encodedPageId) continue;
    try {
      return decodeURIComponent(encodedPageId);
    } catch {
      return encodedPageId;
    }
  }
  return null;
}


function isPageMutation(request: Request): boolean {
  return request.method === 'PATCH' || request.method === 'PUT';
}


async function requestJson(request: Request): Promise<JsonObject | null> {
  if (!request.headers.get('content-type')?.toLowerCase().includes('json')) {
    return null;
  }
  try {
    return asJsonObject(await request.clone().json());
  } catch {
    return null;
  }
}


async function responseJson(response: Response): Promise<JsonObject | null> {
  try {
    return asJsonObject(await response.clone().json());
  } catch {
    return null;
  }
}


function requestWithJson(request: Request, body: JsonObject): Request {
  const headers = new Headers(request.headers);
  if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  return new Request(request, {
    body: JSON.stringify(body),
    headers,
  });
}


function conflictResponse(detail: EtagConflictDetail): Response {
  return Response.json(
    { detail },
    { status: 409, statusText: 'Conflict' },
  );
}


function responseEtag(payload: JsonObject | null): string | null {
  const etag = payload?.etag;
  return typeof etag === 'string' && etag ? etag : null;
}


function etagConflict(payload: JsonObject | null): EtagConflictDetail | null {
  const detail = asJsonObject(payload?.detail);
  if (!detail) return null;
  const error = detail.error;
  if (error !== 'etag_mismatch' && error !== 'etag_mismatch_force') return null;
  return {
    current_etag:
      typeof detail.current_etag === 'string' ? detail.current_etag : undefined,
    error,
    expected_etag:
      typeof detail.expected_etag === 'string' ? detail.expected_etag : undefined,
    message: typeof detail.message === 'string' ? detail.message : undefined,
  };
}


function dispatchPreviewInvalidation(pageId: string): void {
  emitAppEvent('gnosi:invalidatePreview', { pageId });
}


function dispatchConflict(
  pageId: string,
  detail: EtagConflictDetail,
  request: Request,
): void {
  const eventDetail: PageEtagConflictEventDetail = {
    currentEtag: detail.current_etag,
    expectedEtag: detail.expected_etag,
    message: detail.message,
    originalRequest: request,
    pageId,
  };
  emitAppEvent('pageEtagConflict', eventDetail);
}


async function prepareMutation(request: Request, pageId: string): Promise<Request | Response> {
  const body = await requestJson(request);
  if (!body) return request;

  const pendingConflict = conflictByPage.get(pageId);
  const isExplicitResolution = Boolean(body.force) || 'expected_etag' in body;
  if (pendingConflict && !isExplicitResolution) {
    dispatchConflict(pageId, pendingConflict, request);
    return conflictResponse(pendingConflict);
  }

  const etag = etagByPage.get(pageId);
  if (!etag || isExplicitResolution) return request;
  return requestWithJson(request, { ...body, expected_etag: etag });
}


export const pageEtagMiddleware: Middleware = {
  async onRequest({ request }) {
    if (!isPageMutation(request)) {
      const pageId = pageIdFromUrl(request.url);
      if (pageId && request.method === 'GET') {
        const epoch = readEpochs.get(pageId) ?? Symbol();
        readEpochs.set(pageId, epoch);
        readEpoch.set(request, epoch);
      }
      return request;
    }
    const pageId = pageIdFromUrl(request.url);
    return pageId ? prepareMutation(request, pageId) : request;
  },

  async onResponse({ request, response }) {
    const pageId = pageIdFromUrl(request.url);
    if (!pageId) return undefined;

    const payload = await responseJson(response);
    if (response.ok) {
      if (request.method === 'GET' && readEpoch.get(request) !== readEpochs.get(pageId)) return undefined;
      if (isPageMutation(request)) readEpochs.delete(pageId);
      const etag = responseEtag(payload);
      if (etag) etagByPage.set(pageId, etag);
      conflictByPage.delete(pageId);
      if (isPageMutation(request)) dispatchPreviewInvalidation(pageId);
      return undefined;
    }

    const conflict = etagConflict(payload);
    if (!conflict || !isPageMutation(request)) return undefined;
    readEpochs.delete(pageId);
    if (conflict.current_etag) etagByPage.set(pageId, conflict.current_etag);
    conflictByPage.set(pageId, conflict);
    dispatchConflict(pageId, conflict, request);
    return undefined;
  },
};


export function clearPageEtag(pageId: string): void {
  if (!pageId) return;
  readEpochs.delete(pageId);
  conflictByPage.delete(pageId);
  etagByPage.delete(pageId);
}


/** Adopt a mutation's version together with its matching editor content. */
export function adoptPageEtag(pageId: string, etag: string | null): void {
  if (!pageId || !etag) return;
  readEpochs.delete(pageId);
  conflictByPage.delete(pageId);
  etagByPage.set(pageId, etag);
}


export function getCachedPageEtag(pageId: string): string | null {
  return etagByPage.get(pageId) ?? null;
}

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type RefObject,
} from 'react';

import { localReading } from './localReading';
import { readerPosition } from './zoteroReaderPosition';
import { logError } from '../../../shared/notifications/notifyError';
import { transportFetch } from '../../../shared/api/transports';
import { canonicalDocumentSource } from '../../../shared/resources/documentSourceIdentity';
import { subscribeAppSignal, type DocumentLocationEventDetail } from '../../../shared/platform/app-events';
import {
  currentBrowserOrigin,
  openBrowserWindow,
  postWindowMessage,
  subscribeWindowEvent,
} from '../../../shared/platform/browser-events';
import { subscribeReaderTabKeys } from '../../../shared/platform/document-tab-keys';
import {
  fetchPersistedAnnotations,
  persistDeleteAnnotations,
  persistSaveAnnotations,
  type AnnotationPersistenceState,
} from './zoteroReaderPersistence';
import {
  isUnknownArray,
  isUnknownRecord,
  toFilesystemPath,
  type ZoteroAnnotation,
} from './zoteroReaderModel';

interface ZoteroReaderControllerOptions {
  readonly direction: 'ltr' | 'rtl';
  readonly kind: string;
  readonly language: string;
  readonly location: DocumentLocationEventDetail | null;
  readonly loadErrorMessage: string;
  readonly moreToolsLabel: string;
  readonly noSourceMessage: string;
  readonly rawSrc: string;
}

interface SourceValue<T> {
  readonly source: string;
  readonly value: T;
}

export interface ZoteroReaderController {
  readonly error: string | null;
  readonly iframeRef: RefObject<HTMLIFrameElement | null>;
  readonly openExternal: () => Promise<void>;
  readonly readerReady: boolean;
}

function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError';
}

function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  if (typeof error === 'string') return error;
  if (typeof error === 'number' || typeof error === 'boolean') return String(error);
  return 'Unknown error';
}

async function registerLocalFile(rawSrc: string): Promise<string> {
  const response = await transportFetch('/api/vault/local-file/register', {
    body: JSON.stringify({ file_path: toFilesystemPath(rawSrc) }),
    headers: { 'Content-Type': 'application/json' },
    method: 'POST',
  });
  if (!response.ok) {
    const detail = await response.text().catch(() => '');
    throw new Error(`Could not open the PDF: ${detail || `HTTP ${String(response.status)}`}`);
  }
  const data: unknown = await response.json();
  if (!isUnknownRecord(data) || typeof data.url !== 'string') {
    throw new Error('Could not open the PDF: invalid registration response');
  }
  return data.url;
}

export async function openReaderDocumentExternally(rawSrc: string): Promise<void> {
  if (!rawSrc) return;
  const scopedLibrary = /^\/api\/v1\/vaults\/[^/]+\/knowledge\/library\//;
  const query = (rawSrc.split('#')[0] ?? rawSrc).split('?')[1];
  const vaultSelectors = new URLSearchParams(query).getAll('vault');
  // The host opener accepts the legacy Library route. Validate the active
  // vault with the shared identity resolver, but preserve escaped filenames.
  const path = scopedLibrary.test(rawSrc) && vaultSelectors.length <= 1
    && canonicalDocumentSource(rawSrc) !== rawSrc
    ? (rawSrc.split(/[?#]/)[0] ?? rawSrc).replace(scopedLibrary, '/api/vault/library/')
    : rawSrc;
  // The backend resolves served routes, local paths and escaped file URLs.
  const response = await transportFetch('/api/vault/open-local-path', {
    body: JSON.stringify({ path }),
    headers: { 'Content-Type': 'application/json' },
    method: 'POST',
  });
  if (!response.ok) throw new Error(`HTTP ${String(response.status)}`);
}

export function useZoteroReaderController({
  direction,
  kind,
  language,
  location,
  loadErrorMessage,
  moreToolsLabel,
  noSourceMessage,
  rawSrc,
}: ZoteroReaderControllerOptions): ZoteroReaderController {
  const alias = useRef<{ source: string; previous: string } | undefined>(undefined);
  const position = useCallback(() => readerPosition(alias.current?.source ?? rawSrc, kind), [rawSrc, kind]);
  const iframeRef = useRef<HTMLIFrameElement>(null);
  useEffect(() => {
    const frame = iframeRef.current;
    return frame ? subscribeReaderTabKeys(frame) : undefined;
  }, [rawSrc]);
  const hostReadyRef = useRef(false);
  const initSentRef = useRef(false);
  const locationRef = useRef<DocumentLocationEventDetail | null>(location);
  const imported = useRef<Awaited<ReturnType<typeof localReading>>>(undefined);
  const annotationsRef = useRef<ZoteroAnnotation[]>([]);
  const idMapRef = useRef(new Map<string, number>());
  const persistenceState = useMemo<AnnotationPersistenceState>(() => ({
    annotations: annotationsRef,
    idMap: idMapRef,
  }), []);
  const [registration, setRegistration] = useState<SourceValue<{
    readonly error: string | null;
    readonly url: string | null;
  }> | null>(null);
  const [annotationsSource, setAnnotationsSource] = useState<string | null>(null);
  const [readySource, setReadySource] = useState<string | null>(null);
  const [readerError, setReaderError] = useState<SourceValue<string> | null>(null);
  const isServed = /^https?:\/\//i.test(rawSrc) || rawSrc.startsWith('/api/');
  const pdfUrl = isServed
    ? rawSrc
    : registration?.source === rawSrc ? registration.value.url : null;
  const annotationsLoaded = Boolean(rawSrc) && annotationsSource === rawSrc;
  const readerReady = Boolean(rawSrc) && readySource === rawSrc;
  const error = !rawSrc
    ? noSourceMessage
    : readerError?.source === rawSrc
      ? readerError.value
      : registration?.source === rawSrc ? registration.value.error : null;

  const postToReader = useCallback((message: Readonly<Record<string, unknown>>) => {
    const iframeWindow = iframeRef.current?.contentWindow;
    if (iframeWindow) postWindowMessage(iframeWindow, message, currentBrowserOrigin());
  }, []);

  const loadAnnotations = useCallback((signal?: AbortSignal) => (
    fetchPersistedAnnotations(alias.current?.source ?? rawSrc, signal, persistenceState)
  ), [persistenceState, rawSrc]);

  const saveAnnotations = useCallback(async (values: readonly unknown[]) => {
    await persistSaveAnnotations(values, alias.current?.source ?? rawSrc, persistenceState, postToReader);
  }, [persistenceState, postToReader, rawSrc]);

  const deleteAnnotations = useCallback(async (values: readonly unknown[]) => {
    await persistDeleteAnnotations(values, persistenceState);
  }, [persistenceState]);

  useEffect(() => {
    if (!rawSrc || isServed) return;
    let cancelled = false;
    void registerLocalFile(rawSrc)
      .then((url) => {
        if (!cancelled) setRegistration({ source: rawSrc, value: { error: null, url } });
      })
      .catch((registrationError: unknown) => {
        if (!cancelled) {
          setRegistration({
            source: rawSrc,
            value: { error: errorMessage(registrationError), url: null },
          });
        }
      });
    return () => {
      cancelled = true;
    };
  }, [isServed, rawSrc]);

  useEffect(() => {
    annotationsRef.current = [];
    idMapRef.current = new Map();
    hostReadyRef.current = false;
    initSentRef.current = false;
    if (!rawSrc) return;
    const controller = new AbortController();
    imported.current = undefined;
    alias.current = undefined;
    const reading = localReading(rawSrc, controller.signal, (source, previous) => {
      if (!controller.signal.aborted) alias.current = { source, previous };
    }).then(value => {
      if (!controller.signal.aborted) imported.current = value;
    }).catch(() => undefined);
    // A legacy link and the current file must use the same annotation URI.
    const resolved = kind === 'epub' ? reading : Promise.resolve();
    void Promise.allSettled([reading, resolved.then(async () => {
      if (!controller.signal.aborted) await loadAnnotations(controller.signal);
    }).catch((loadError: unknown) => {
      if (!isAbortError(loadError)) logError('zotero-reader.load-annotations', loadError);
    })]).finally(() => {
      if (!controller.signal.aborted) setAnnotationsSource(rawSrc);
    });
    return () => {
      controller.abort();
    };
  }, [kind, loadAnnotations, rawSrc]);

  useEffect(() => {
    if (!rawSrc || readerReady || error) return undefined;
    const timeout = window.setTimeout(() => {
      if (!hostReadyRef.current) {
        setReaderError({
          source: rawSrc,
          value: loadErrorMessage,
        });
      }
    }, 12000);
    return () => { window.clearTimeout(timeout); };
  }, [error, loadErrorMessage, rawSrc, readerReady]);

  useEffect(() => {
    locationRef.current = location;
  }, [location]);

  const sendInitIfReady = useCallback(() => {
    if (
      initSentRef.current
      || !hostReadyRef.current
      || !pdfUrl
      || !annotationsLoaded
    ) return;
    const iframeWindow = iframeRef.current?.contentWindow;
    if (!iframeWindow) return;
    initSentRef.current = true;
    postWindowMessage(iframeWindow, {
      payload: {
        imported: imported.current,
        annotations: annotationsRef.current,
        direction,
        kind,
        language,
        location: locationRef.current,
        moreToolsLabel,
        options: {
          authorName: 'User',
          readOnly: false,
          ...(!locationRef.current && position().initialOptions(alias.current?.previous)),
        },
        pdfUrl,
      },
      target: 'zotero-reader',
      type: 'init',
    }, currentBrowserOrigin());
  }, [annotationsLoaded, direction, kind, language, moreToolsLabel, pdfUrl, position]);

  useEffect(() => {
    sendInitIfReady();
  }, [sendInitIfReady]);

  useEffect(() => {
    if (!location || !readerReady) return;
    const iframeWindow = iframeRef.current?.contentWindow;
    if (!iframeWindow) return;
    postWindowMessage(iframeWindow, {
      location,
      target: 'zotero-reader',
      type: 'navigate',
    }, currentBrowserOrigin());
  }, [location, readerReady]);

  const [annotationRevision, setAnnotationRevision] = useState(0);
  useEffect(() => subscribeAppSignal('resource-annotations-updated', () => {
    setAnnotationRevision(value => value + 1);
  }), []);

  useEffect(() => {
    if (!readerReady || (!location && !annotationRevision)) return;
    const iframeWindow = iframeRef.current?.contentWindow;
    if (!iframeWindow) return;
    const controller = new AbortController();
    void loadAnnotations(controller.signal)
      .then((annotations) => {
        if (controller.signal.aborted || !annotations) return;
        postWindowMessage(iframeWindow, {
          annotations,
          target: 'zotero-reader',
          type: 'set-annotations',
        }, currentBrowserOrigin());
      })
      .catch((refreshError: unknown) => {
        if (!isAbortError(refreshError)) {
          logError('zotero-reader.refresh-annotations', refreshError);
        }
      });
    return () => {
      controller.abort();
    };
  }, [annotationRevision, loadAnnotations, location, readerReady]);

  useEffect(() => subscribeWindowEvent('message', (event) => {
    if (event.origin !== currentBrowserOrigin()) return;
    if (!iframeRef.current || event.source !== iframeRef.current.contentWindow) return;
    if (!isUnknownRecord(event.data) || event.data.source !== 'zotero-reader') return;
    const messageType = event.data.type;
    if (messageType === 'host-ready') {
      hostReadyRef.current = true;
      sendInitIfReady();
    } else if (messageType === 'ready') {
      setReadySource(rawSrc);
    } else if (messageType === 'view-state' && initSentRef.current && event.data.primary === true) {
      position().save(event.data.state);
    } else if (messageType === 'error') {
      setReaderError({
        source: rawSrc,
        value: typeof event.data.message === 'string' ? event.data.message : 'Reader error',
      });
    } else if (messageType === 'save-annotations') {
      void saveAnnotations(isUnknownArray(event.data.annotations) ? event.data.annotations : []);
    } else if (messageType === 'delete-annotations') {
      void deleteAnnotations(isUnknownArray(event.data.ids) ? event.data.ids : []);
    } else if (messageType === 'open-link' && typeof event.data.url === 'string') {
      openBrowserWindow(event.data.url, '_blank', 'noopener,noreferrer');
    }
  }), [deleteAnnotations, position, rawSrc, saveAnnotations, sendInitIfReady]);

  const openExternal = useCallback(
    () => openReaderDocumentExternally(alias.current?.source ?? rawSrc),
    [rawSrc],
  );

  return {
    error,
    iframeRef,
    openExternal,
    readerReady,
  };
}

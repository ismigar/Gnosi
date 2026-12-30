import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { emitAppEvent } from '../../../shared/platform/app-events';
import * as browserEvents from '../../../shared/platform/browser-events';
import { toServedAssetUrl } from '../../../shared/resources/fileResourcePaths';
import { ZoteroReaderTab } from './ZoteroReaderTab';

interface ReactTestGlobal {
  IS_REACT_ACT_ENVIRONMENT?: boolean;
}

const reactTestGlobal = globalThis as typeof globalThis & ReactTestGlobal;
const mocks = vi.hoisted(() => ({
  transportFetch: vi.fn<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>(),
}));

function isUnknownRecord(value: unknown): value is Readonly<Record<string, unknown>> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    i18n: { language: 'ca' },
    t: (key: string, fallback?: unknown): string => {
      if (typeof fallback === 'string') return fallback;
      if (!isUnknownRecord(fallback)) return key;
      const defaultValue = fallback.defaultValue;
      return typeof defaultValue === 'string' ? defaultValue : key;
    },
  }),
}));

vi.mock('../../../shared/i18n/locales/registry', () => ({
  getLocaleMeta: () => ({ direction: 'ltr' }),
}));

vi.mock('../../../shared/citations/zoteroLocale', () => ({
  uiLangToZoteroLocale: () => 'ca-AD',
}));

vi.mock('../../../shared/api/transports', () => ({
  transportFetch: mocks.transportFetch,
}));

vi.mock('../../../shared/api/vault-context', () => ({
  ACTIVE_VAULT_ID_KEY: 'gnosi_active_vault',
  getActiveVaultId: () => 'vault-1',
  getActiveVaultSlug: () => 'principal',
  setActiveVaultCookie: vi.fn(),
}));

vi.mock('../../../shared/notifications/notifyError', () => ({ logError: vi.fn() }));
vi.mock('../../../shared/notifications/toast', () => ({ toast: { error: vi.fn() } }));

let container: HTMLDivElement | null = null;
let root: Root | null = null;

beforeAll(() => {
  reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  mocks.transportFetch.mockReset();
  mocks.transportFetch.mockImplementation((input) => {
    const url = typeof input === 'string'
      ? input
      : input instanceof URL ? input.toString() : input.url;
    if (url === '/api/vault/local-file/register') {
      return Promise.resolve(Response.json({ url: '/api/vault/local-file/token-1' }));
    }
    if (url.startsWith('/api/vault/pdf-annotations?')) {
      return Promise.resolve(Response.json([]));
    }
    if (url === '/api/vault/open-local-path') {
      return Promise.resolve(new Response(null, { status: 204 }));
    }
    return Promise.resolve(new Response(null, { status: 404 }));
  });
});

async function renderReader(
  props: React.ComponentProps<typeof ZoteroReaderTab>,
): Promise<HTMLDivElement> {
  const nextContainer = document.createElement('div');
  document.body.appendChild(nextContainer);
  container = nextContainer;
  root = createRoot(nextContainer);
  await act(async () => {
    root?.render(<ZoteroReaderTab {...props} />);
    await Promise.resolve();
    await Promise.resolve();
  });
  return nextContainer;
}

function readerFrame(rendered: HTMLElement): HTMLIFrameElement {
  const frame = rendered.querySelector('iframe');
  if (!(frame instanceof HTMLIFrameElement)) throw new Error('Expected reader iframe');
  if (!frame.contentWindow) throw new Error('Expected iframe window');
  return frame;
}

async function sendReaderMessage(
  frame: HTMLIFrameElement,
  data: Readonly<Record<string, unknown>>,
): Promise<void> {
  await act(async () => {
    browserEvents.dispatchWindowEvent(new MessageEvent('message', {
      data: { source: 'zotero-reader', ...data },
      origin: browserEvents.currentBrowserOrigin(),
      source: frame.contentWindow,
    }));
    await Promise.resolve();
  });
}

afterEach(() => {
  const mountedRoot = root;
  if (mountedRoot) {
    act(() => {
      mountedRoot.unmount();
    });
  }
  container?.remove();
  container = null;
  root = null;
});

describe('ZoteroReaderTab', () => {
  it('resumes the primary page on reopen and gives citation targets priority', async () => {
    const src = '/api/vault/library/resume.pdf';
    const post = vi.spyOn(browserEvents, 'postWindowMessage').mockImplementation(() => undefined);
    async function open(source: string, page?: string) {
      act(() => { root?.unmount(); });
      container?.remove();
      const frame = readerFrame(await renderReader({
        src: source, location: page ? { pageNumber: page } : null,
      }));
      await sendReaderMessage(frame, { type: 'host-ready' });
      await sendReaderMessage(frame, { type: 'ready' });
      return frame;
    }
    const first = await open(src);
    const change = { type: 'view-state', primary: true, state: { pageIndex: 16 } };
    await sendReaderMessage(first, change);
    await sendReaderMessage(first, { ...change, primary: false, state: { pageIndex: 3 } });
    await sendReaderMessage(first, { ...change, state: { pageIndex: -1 } });
    await open('/api/vault/library/other.pdf');
    await open(src, '4');
    const resumed = await open(toServedAssetUrl(src));
    await sendReaderMessage(resumed, { ...change, state: { pageIndex: 0 } });
    await open(src);
    const defaults = { authorName: 'User', readOnly: false };
    const inits = post.mock.calls.map(([, message]) => message)
      .filter(message => isUnknownRecord(message) && message.type === 'init');
    expect(inits).toMatchObject([
      { payload: { options: defaults } },
      { payload: { options: defaults } },
      { payload: { location: { pageNumber: '4' }, options: defaults } },
      { payload: { options: { primaryViewState: { pageIndex: 16 } } } },
      { payload: { options: { primaryViewState: { pageIndex: 0 } } } },
    ]);
    for (const init of inits.slice(0, 3)) {
      expect(init).not.toHaveProperty('payload.options.primaryViewState');
    }
  });

  it.each([
    '/api/vault/library/Research/Anàlisi de la religio\u0301.pdf',
    '/api/vault/library/Research/An%C3%A0lisi%20de%20la%20religio%CC%81.pdf',
    'file:///Users/test/Library/Research/An%C3%A0lisi%20%2520%20%231.pdf',
    '/Users/test/Library/Research/Anàlisi %20 #1.pdf',
    '/api/v1/vaults/another/knowledge/library/Book.pdf',
    '/api/v1/vaults/principal/knowledge/library/Book.pdf?revision=2',
    '/api/v1/vaults/principal/knowledge/library/Book.pdf?vault=vault-1&vault=another',
    '/api/v1/vaults/principal/knowledge/library/Book.pdf?vault=&vault=another',
    '/api/v1/vaults/principal/knowledge/library/Book.pdf?vault=another',
  ])('opens the original document source with the system app (%s)', async (src) => {
    const rendered = await renderReader({ src });
    const button = rendered.querySelector('button[title="Open with the system app"]');
    if (!(button instanceof HTMLButtonElement)) throw new Error('Expected external open button');

    await act(async () => {
      button.click();
      await Promise.resolve();
    });

    const calls = mocks.transportFetch.mock.calls.filter(
      ([input]) => input === '/api/vault/open-local-path',
    );
    expect(calls).toHaveLength(1);
    expect(calls[0]?.[1]).toMatchObject({
      body: JSON.stringify({ path: src }),
      method: 'POST',
    });
  });

  it.each([
    '/api/vault/library/Research/Anàlisi de la religio\u0301.pdf',
    '/api/vault/library/Research/An%C3%A0lisi%20%2520%20%231.pdf',
  ])('opens the attachment after active-vault routing (%s)', async (source) => {
    const src = toServedAssetUrl(source);
    expect(src).toContain('/api/v1/vaults/principal/knowledge/library/');
    const rendered = await renderReader({ src });
    const button = rendered.querySelector('button[title="Open with the system app"]');
    if (!(button instanceof HTMLButtonElement)) throw new Error('Expected external open button');
    await act(async () => {
      button.click();
      await Promise.resolve();
    });
    const call = mocks.transportFetch.mock.calls.find(
      ([input]) => input === '/api/vault/open-local-path',
    );
    expect(call?.[1]).toMatchObject({ body: JSON.stringify({ path: source }), method: 'POST' });
  });

  it('shows the preserved fallback when no document source exists', async () => {
    const rendered = await renderReader({ src: '' });

    expect(rendered.textContent).toContain('There is no PDF to display');
    expect(rendered.querySelector('iframe')).toBeNull();
  });

  it('registers a local EPUB and initializes once after host readiness', async () => {
    const rendered = await renderReader({
      location: { pageNumber: '5' },
      src: 'file:///Users/test/Library/Book.epub',
    });
    const frame = readerFrame(rendered);
    const frameWindow = frame.contentWindow;
    if (!frameWindow) throw new Error('Expected iframe window');
    const postMessage = vi.spyOn(browserEvents, 'postWindowMessage')
      .mockImplementation(() => undefined);

    await sendReaderMessage(frame, { type: 'host-ready' });
    await sendReaderMessage(frame, { type: 'host-ready' });

    const registrationCall = mocks.transportFetch.mock.calls.find(
      ([input]) => input === '/api/vault/local-file/register',
    );
    expect(registrationCall?.[1]?.method).toBe('POST');
    expect(postMessage).toHaveBeenCalledTimes(1);
    expect(postMessage.mock.calls[0]?.[0]).toBe(frameWindow);
    expect(postMessage.mock.calls[0]?.[1]).toEqual({
      payload: {
        annotations: [],
        direction: 'ltr',
        kind: 'epub',
        language: 'ca-AD',
        location: { pageNumber: '5' },
        moreToolsLabel: 'More reader tools',
        options: { authorName: 'User', readOnly: false },
        pdfUrl: '/api/vault/local-file/token-1',
      },
      target: 'zotero-reader',
      type: 'init',
    });
    expect(postMessage.mock.calls[0]?.[2]).toBe(browserEvents.currentBrowserOrigin());
  });

  it('shows newly published annotations without navigating an open book', async () => {
    const rendered = await renderReader({ src: '/api/vault/library/paper.pdf' });
    const frame = readerFrame(rendered);
    await sendReaderMessage(frame, { type: 'host-ready' });
    await sendReaderMessage(frame, { type: 'ready' });
    const postMessage = vi.spyOn(browserEvents, 'postWindowMessage')
      .mockImplementation(() => undefined);
    mocks.transportFetch.mockImplementation(() => Promise.resolve(Response.json([{ id: 8, page: 3 }])));
    await act(async () => {
      emitAppEvent('resource-annotations-updated');
      await Promise.resolve();
    });
    expect(postMessage.mock.calls.map(([, message]) => message)).toEqual([{
      annotations: [expect.objectContaining({ id: 'gnosi:8', pageLabel: '3' })],
      target: 'zotero-reader',
      type: 'set-annotations',
    }]);
  });

  it('navigates an already ready reader and refreshes its annotations', async () => {
    const rendered = await renderReader({ src: '/api/vault/library/paper.pdf' });
    const frame = readerFrame(rendered);
    const frameWindow = frame.contentWindow;
    if (!frameWindow) throw new Error('Expected iframe window');
    const postMessage = vi.spyOn(browserEvents, 'postWindowMessage')
      .mockImplementation(() => undefined);
    await sendReaderMessage(frame, { type: 'host-ready' });
    await sendReaderMessage(frame, { type: 'ready' });
    postMessage.mockClear();

    await act(async () => {
      root?.render(
        <ZoteroReaderTab
          location={{ highlightText: 'Evidence', pageNumber: '8' }}
          src="/api/vault/library/paper.pdf"
        />,
      );
      await Promise.resolve();
      await Promise.resolve();
    });

    const messages = postMessage.mock.calls.map(([, message]) => message);
    expect(messages).toContainEqual({
      location: { highlightText: 'Evidence', pageNumber: '8' },
      target: 'zotero-reader',
      type: 'navigate',
    });
    expect(messages).toContainEqual({
      annotations: [],
      target: 'zotero-reader',
      type: 'set-annotations',
    });
  });
});

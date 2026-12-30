import { afterEach, describe, expect, it, vi } from 'vitest';

import host from './zotero-host.html?raw';

interface ReaderOptions {
  sidebarOpen?: boolean;
  onOpenContextMenu: (params: { itemGroups: unknown[][] }) => void;
  onToggleSidebar: (open: boolean) => void;
}

const frame = document.createElement('iframe');

afterEach(() => {
  frame.remove();
});

async function loadReader(narrow: boolean, kind = 'pdf') {
  document.body.append(frame);
  const readerWindow = frame.contentWindow;
  const doc = frame.contentDocument;
  if (!readerWindow || !doc) throw new Error('Missing host frame');
  const layout = Object.assign(new EventTarget(), { matches: narrow });
  const toggleSidebar = vi.fn();
  const createReader = vi.fn((_options: ReaderOptions) => ({ toggleSidebar }));
  Object.assign(readerWindow, {
    createReader,
    fetch: () => Promise.resolve(new Response('test document')),
    matchMedia: () => layout,
  });
  // Mount the host in an isolated frame, with the third-party bundle replaced
  // by the stub above. Only Gnosi's inline bridge needs to execute here.
  const markup = new DOMParser().parseFromString(host, 'text/html');
  const bridge = doc.createElement('script');
  bridge.textContent = markup.querySelector('script:not([src])')?.textContent ?? '';
  markup.querySelectorAll('script').forEach(script => { script.remove(); });
  doc.body.replaceChildren(...markup.body.children, bridge);
  readerWindow.dispatchEvent(new MessageEvent('message', {
    source: readerWindow.parent,
    origin: readerWindow.location.origin,
    data: {
      target: 'zotero-reader',
      type: 'init',
      payload: { kind, moreToolsLabel: 'More reader tools', pdfUrl: '/book' },
    },
  }));
  await vi.waitFor(() => { expect(createReader).toHaveBeenCalledOnce(); });
  const options = createReader.mock.calls[0]?.[0];
  if (!options) throw new Error('Missing reader options');
  function resize(compact: boolean) {
    layout.matches = compact;
    layout.dispatchEvent(new Event('change'));
  }
  return { doc, options, resize, toggleSidebar };
}

describe('Zotero PDF host', () => {
  it('starts folded in a narrow frame and remembers manual changes for each layout', async () => {
    const { options, resize, toggleSidebar } = await loadReader(true);
    expect(options.sidebarOpen).toBe(false);
    options.onToggleSidebar(true);
    resize(false);
    expect(toggleSidebar).toHaveBeenLastCalledWith(true);
    options.onToggleSidebar(false);
    resize(true);
    expect(toggleSidebar).toHaveBeenLastCalledWith(true);
    resize(false);
    expect(toggleSidebar).toHaveBeenLastCalledWith(false);
  });

  it('keeps desktop annotations open and dismisses expanded tools with Escape or a resize', async () => {
    const { doc, options, resize } = await loadReader(false);
    expect(options.sidebarOpen).toBe(true);
    resize(true);
    const tools = doc.querySelector<HTMLButtonElement>('button[aria-label="More reader tools"]');
    if (!tools) throw new Error('Missing reader tools');
    tools.click();
    expect(tools.getAttribute('aria-expanded')).toBe('true');
    doc.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    expect(tools.getAttribute('aria-expanded')).toBe('false');
    tools.click();
    resize(false);
    expect(tools.getAttribute('aria-expanded')).toBe('false');
  });

  it('dismisses the palette on an outside pointer press without requiring a mouse event', async () => {
    const { doc, options } = await loadReader(true);
    const menu = doc.getElementById('gnosi-ctx-menu');
    if (!menu) throw new Error('Missing context menu');
    options.onOpenContextMenu({ itemGroups: [] });
    menu.dispatchEvent(new Event('pointerdown', { bubbles: true }));
    expect(menu.classList.contains('hidden')).toBe(false);
    doc.body.dispatchEvent(new Event('pointerdown', { bubbles: true }));
    expect(menu.classList.contains('hidden')).toBe(true);
  });

  it('leaves other reader types on the native layout', async () => {
    const { options, resize, toggleSidebar } = await loadReader(true, 'epub');
    expect(options.sidebarOpen).toBeUndefined();
    resize(false);
    expect(toggleSidebar).not.toHaveBeenCalled();
  });
});

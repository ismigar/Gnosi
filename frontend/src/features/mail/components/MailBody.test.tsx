import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import { MailBody } from './MailBody';
import { MAIL_DARK_BODY_EVENT, MAIL_DARK_BODY_KEY } from './mailViewerModel';
import { emitAppEvent } from '../../../shared/platform/app-events';
import {
  defineStorageKey, listStorageKeyNames, removeStorage, stringStorageCodec, writeStorage,
} from '../../../shared/platform/browser-storage';
import { VAULT_ID_STORAGE_KEY } from '../../../shared/api/request-context';

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));


let container: HTMLDivElement;
let root: Root;

async function settleIframe(): Promise<void> {
  await act(async () => {
    await new Promise<void>((resolve) => { setTimeout(resolve, 0); });
  });
}

beforeAll(() => {
  const testGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
  };
  testGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  removeStorage(MAIL_DARK_BODY_KEY);
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => { root.unmount(); });
  container.remove();
  vi.restoreAllMocks();
  for (const name of listStorageKeyNames('local', 'mail.images.v1.')) {
    removeStorage(defineStorageKey(name, stringStorageCodec));
  }
  removeStorage(VAULT_ID_STORAGE_KEY);
  removeStorage(MAIL_DARK_BODY_KEY);
});


describe('MailBody', () => {
  function openNewsletter(email: string) {
    act(() => {
      root.render(<MailBody
        email={email}
        messageId="m1"
        folder="INBOX"
        imageContext={{ sender: 'ada@example.test', manualOnly: false }}
        bodyHtml={'<img src="https://images.example.test/logo.png">'}
      />);
    });
  }

  function remember() {
    const button = Array.from(container.querySelectorAll('button')).find(item => item.textContent === 'mail.images_always');
    expect(button).toBeDefined();
    act(() => { button?.click(); });
  }

  it('limits remembered images to the receiving account and active vault', () => {
    openNewsletter('First@example.test');
    remember();
    expect(container.textContent).not.toContain('mail.images_load');
    openNewsletter('second@example.test');
    expect(container.textContent).toContain('mail.images_load');
    openNewsletter('first@example.test');
    expect(container.textContent).not.toContain('mail.images_load');
    writeStorage(VAULT_ID_STORAGE_KEY, 'another-vault');
    openNewsletter('first@example.test');
    expect(container.textContent).toContain('mail.images_load');
  });

  it('reports a storage failure without granting a persistent permission', () => {
    openNewsletter('first@example.test');
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => { throw new Error('Storage unavailable'); });
    remember();
    expect(container.querySelector('[role=alert]')?.textContent).toBe('mail.images_save_failed');
    expect(container.textContent).toContain('mail.images_load');
  });

  it('renders plain text as text and links only escaped URLs', () => {
    act(() => { root.render(<MailBody bodyText={'<script>unsafe()</script> https://example.test'} />); });
    expect(container.querySelector('script')).toBeNull();
    expect(container.textContent).toContain('<script>unsafe()</script>');
    expect(container.querySelector('a')?.href).toBe('https://example.test/');
    expect(container.querySelector('a')?.rel).toBe('noopener noreferrer');
  });

  it('keeps remote HTML sandboxed and rewrites inline images', async () => {
    act(() => {
      root.render(<MailBody bodyHtml={'<script>unsafe()</script><img src="cid:logo" onerror="unsafe()">'} email="ada@example.test" folder="Sent" messageId="message-1" />);
    });
    await settleIframe();
    const iframe = container.querySelector('iframe');
    expect(iframe?.getAttribute('sandbox')).toBe('allow-same-origin allow-popups');
    expect(iframe?.srcdoc).not.toContain('<script>');
    expect(iframe?.srcdoc).not.toContain('onerror');
    expect(iframe?.srcdoc).toContain('/api/mail/messages/message-1/cid/logo');
    expect(iframe?.srcdoc).toContain('folder=Sent');
    expect(iframe?.srcdoc).toContain('referrerpolicy="no-referrer"');
    expect(iframe?.srcdoc).toContain('loading="eager"');
  });

  it('fits sender layout after srcdoc parsing finishes, including late tables', () => {
    const fixture = document.createElement('iframe');
    document.body.append(fixture);
    const message = fixture.contentDocument;
    if (!message) throw new Error('Missing fixture document');
    let readyState: DocumentReadyState = 'loading';
    Object.defineProperty(message, 'readyState', { configurable: true, get: () => readyState });
    vi.spyOn(HTMLIFrameElement.prototype, 'contentDocument', 'get').mockReturnValue(message);
    try {
      act(() => { root.render(<MailBody bodyHtml="<table><tr><td>Newsletter</td></tr></table>" />); });
      // Browsers can expose a partially parsed body before all sender layout
      // declarations are present. Finishing the parse retains that same body.
      message.body.insertAdjacentHTML('beforeend', '<table style="width:100%;max-width:160px"><tr><td>Newsletter</td></tr></table>');
      const table = message.querySelector('table');
      if (!table) throw new Error('Missing fixture table');
      expect(table.style.getPropertyValue('--gnosi-mail-max-width')).toBe('');
      readyState = 'interactive';
      act(() => { message.dispatchEvent(new Event('DOMContentLoaded')); });
      expect(table.style.getPropertyValue('--gnosi-mail-max-width')).toBe('160px');
    } finally {
      fixture.remove();
    }
  });

  it('promotes script-dependent deferred images without overriding the sender canvas', async () => {
    act(() => {
      root.render(<MailBody bodyHtml={'<style>body{background:#000}</style><img data-src="https://images.example.test/logo.png">'} />);
    });
    await settleIframe();
    const source = container.querySelector('iframe')?.srcdoc || '';
    expect(source).toContain('src="https://images.example.test/logo.png"');
    expect(source).toContain('data-gnosi-remote-image="pending"');
    expect(source).not.toContain('background: #fff !important');
    expect(source.indexOf('background: #fff;'))
      .toBeLessThan(source.indexOf('body{background:#000}'));
  });

  it('follows the app theme in an open message and respects stored overrides', async () => {
    const classes = document.documentElement.classList;
    const original = classes.contains('dark');
    const expectTheme = (theme: string) => {
      expect(container.querySelector('iframe')?.srcdoc).toContain(`data-gnosi-mail-theme="${theme}"`);
    };
    try {
      classes.add('dark');
      act(() => { root.render(<MailBody bodyHtml="<p>Hello</p>" />); });
      await settleIframe();
      expectTheme('dark');
      classes.remove('dark');
      await settleIframe();
      expectTheme('light');
      classes.add('dark');
      await settleIframe();
      expectTheme('dark');
      act(() => {
        writeStorage(MAIL_DARK_BODY_KEY, '0');
        emitAppEvent(MAIL_DARK_BODY_EVENT);
      });
      expectTheme('light');
      act(() => {
        removeStorage(MAIL_DARK_BODY_KEY);
        emitAppEvent(MAIL_DARK_BODY_EVENT);
      });
      expectTheme('dark');
    } finally {
      classes.toggle('dark', original);
      await settleIframe();
    }
  });

  it('updates the isolated canvas when the mail theme changes', async () => {
    act(() => { root.render(<MailBody bodyHtml="<p>Hello</p>" />); });
    await settleIframe();
    expect(container.querySelector('iframe')?.srcdoc).toContain('background: #fff');
    act(() => {
      writeStorage(MAIL_DARK_BODY_KEY, '1');
      emitAppEvent(MAIL_DARK_BODY_EVENT);
    });
    await settleIframe();
    const darkSource = container.querySelector('iframe')?.srcdoc || '';
    expect(darkSource).toContain('background: #1a1a1a');
    expect(darkSource).toContain('color: #e6e6e6');
  });

  it('keeps a styled HTML fragment on the sender canvas with a dark reader preference', async () => {
    writeStorage(MAIL_DARK_BODY_KEY, '1');
    act(() => {
      root.render(<MailBody bodyHtml={'<div style="background:#fff;color:#000"><h2>Nested content</h2></div>'} />);
    });
    await settleIframe();

    const source = container.querySelector('iframe')?.srcdoc || '';
    const document = new DOMParser().parseFromString(source, 'text/html');
    const theme = document.querySelector<HTMLStyleElement>(
      'style[data-gnosi-mail-theme="true"]',
    );
    expect(source).toContain('data-gnosi-mail-theme="light"');
    expect(document.querySelector('div')?.style.backgroundColor).toBe('rgb(255, 255, 255)');
    expect(theme?.textContent).not.toContain('background-color: transparent !important');
  });

  it('keeps the remote-image fallback readable in the light canvas', async () => {
    act(() => {
      root.render(<MailBody bodyHtml={'<img alt="Fixture chart" height="180" width="320" src="https://images.example.test/chart.png">'} />);
    });
    await settleIframe();
    const source = container.querySelector('iframe')?.srcdoc || '';
    expect(source).toContain('color: #334155');
    expect(source).toContain('background: #f5f6f8');
    expect(source).not.toContain('https://images.example.test/chart.png');
  });
});

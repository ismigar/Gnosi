import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import type { MailMessage } from '../../../shared/api/mail';
import { observeMailRemovals } from '../mailChanges';
import MailViewer from './MailViewer';


const mocks = vi.hoisted(() => ({
  extractEntities: vi.fn<typeof import('../../../shared/api/mail').extractMailEntities>(),
  fetchMessage: vi.fn<typeof import('../../../shared/api/mail').fetchMailMessage>(),
  fetchThread: vi.fn<typeof import('../../../shared/api/mail').fetchMailThread>(),
  getTags: vi.fn<() => Promise<string[]>>(),
  logError: vi.fn(),
  markRead: vi.fn<typeof import('../../../shared/api/mail').markMailRead>(),
  folders: vi.fn<typeof import('../../../shared/api/mail').fetchMailFolders>(),
  move: vi.fn<typeof import('../../../shared/api/mail').moveMailMessage>(),
  toastError: vi.fn(),
}));

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, fallback?: unknown): string => (
      typeof fallback === 'string' ? fallback : key
    ),
  }),
}));
vi.mock('./MailPdfViewer', () => ({ MailPdfViewer: () => null }));
vi.mock('../../../shared/notifications/notifyError', () => ({
  logError: mocks.logError,
}));
vi.mock('../../../shared/notifications/toast', () => ({
  toast: { error: mocks.toastError, success: vi.fn() },
}));
vi.mock('../hooks/useMailTags', () => ({
  useMailTags: () => ({
    messageTags: {}, getMessageTags: mocks.getTags,
    tags: [],
  }),
}));
vi.mock('../../../shared/api/mail', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../../shared/api/mail')>(),
  extractMailEntities: mocks.extractEntities,
  fetchMailMessage: mocks.fetchMessage,
  fetchMailThread: mocks.fetchThread,
  markMailRead: mocks.markRead,
  fetchMailFolders: mocks.folders,
  moveMailMessage: mocks.move,
}));


let container: HTMLDivElement;
let root: Root;

function message(id: string, extra: Partial<MailMessage> = {}): MailMessage {
  return {
    account: 'reader@example.test',
    body_text: 'Message body',
    date: '2026-09-03',
    has_attachments: false,
    id,
    imap_folder: 'INBOX',
    imap_uid: '42',
    is_read: true,
    is_starred: false,
    recipient: 'reader@example.test',
    sender: 'Fixture <sender@example.test>',
    subject: `Subject ${id}`,
    thread_id: id,
    timestamp: 0,
    ...extra,
  };
}

function action(title: string): HTMLButtonElement {
  const button = [...container.querySelectorAll('button')]
    .find((item) => item.title === title);
  if (!button) throw new Error(`Missing mail action: ${title}`);
  return button;
}

beforeAll(() => {
  const testGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
  };
  testGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  vi.clearAllMocks();
  mocks.fetchThread.mockResolvedValue({ messages: [] });
  mocks.getTags.mockResolvedValue([]);
  mocks.markRead.mockResolvedValue({ status: 'success' });
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => { root.unmount(); });
  container.remove();
});


describe('MailViewer preview resilience', () => {
  it('advances before the destination confirms and restores a refused move', async () => {
    const mail = message('imap_42', { source: 'imap' });
    const moved = vi.fn();
    const events: string[] = [];
    let reject!: (error: Error) => void;
    mocks.fetchMessage.mockResolvedValue(mail);
    mocks.folders.mockResolvedValue({ folders: [{ name: 'Projects', type: 'Custom' }] });
    mocks.move.mockImplementationOnce(() => new Promise((_resolve, fail) => { reject = fail; }));
    const stop = observeMailRemovals(({ message: target }, state) => events.push(target.id + state));
    try {
      await act(async () => {
        root.render(<MailViewer mail={mail} account={{ email: 'reader@example.test' }} onMoved={moved} />);
        await Promise.resolve();
      });
      act(() => { action('Move to folder').click(); });
      await vi.waitFor(async () => {
        await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); });
        expect(document.querySelector('.mail-popup__row')?.textContent).toContain('Projects');
      });
      act(() => { document.querySelector<HTMLButtonElement>('.mail-popup__row')?.click(); });
      expect(events).toEqual(['imap_42pending']);
      expect(moved).not.toHaveBeenCalled();
      await act(async () => { reject(new Error('Refused')); await Promise.resolve(); });
      expect(events).toEqual(['imap_42pending', 'imap_42failed']);
      expect(moved).not.toHaveBeenCalled();
    } finally {
      stop();
    }
  });

  it('removes immediately before folder discovery and rolls back a refusal', async () => {
    const mail = message('imap_42', { source: 'imap' });
    const moved = vi.fn();
    const events: string[] = [];
    let release!: () => void;
    const pending = new Promise<void>(resolve => { release = resolve; });
    mocks.fetchMessage.mockResolvedValue(mail);
    mocks.folders.mockImplementationOnce(async () => {
      await pending;
      return { folders: [{ name: 'Junk', type: 'Spam' }] };
    });
    mocks.move.mockRejectedValueOnce(new Error('Refused'));
    const stop = observeMailRemovals(({ message: target }, state) => events.push(target.id + state));
    try {
      await act(async () => {
        root.render(<MailViewer mail={mail} account={{ email: 'reader@example.test' }} onMoved={moved} />);
        await Promise.resolve();
      });
      act(() => { action('Mark as spam').click(); });
      const before = [...events];
      expect(moved).not.toHaveBeenCalled();
      expect(mocks.move).not.toHaveBeenCalled();
      await act(async () => { release(); await pending; });
      expect(before).toEqual(['imap_42pending']);
      expect(events).toEqual(['imap_42pending', 'imap_42failed']);
      expect(moved).not.toHaveBeenCalled();
    } finally {
      stop();
    }
  });

  it.each([
    ['INBOX', 'Received', 'Mark as spam', 'INBOX.Junk'],
    ['INBOX.Junk', 'Spam', 'Not spam (Move to inbox)', 'INBOX'],
  ])('moves the displayed IMAP message from %s', async (folder, type, title, target) => {
    const mail = message('imap_42', { source: 'imap', imap_folder: folder, type });
    const moved = vi.fn();
    mocks.fetchMessage.mockResolvedValue(mail);
    mocks.folders.mockResolvedValue({ folders: [{ name: 'INBOX.Junk', type: 'Spam' }] });
    mocks.move.mockResolvedValue({ status: 'success' });
    await act(async () => {
      root.render(<MailViewer mail={mail} account={{ email: 'reader@example.test' }} onMoved={moved} />);
      await Promise.resolve();
    });
    await act(async () => { action(title).click(); await Promise.resolve(); });
    expect(mocks.move).toHaveBeenCalledWith('imap_42', mail.account, {
      imap_folder: folder, imap_uid: '42', target_folder: target,
    });
    expect(moved).toHaveBeenCalledWith(expect.objectContaining({ id: mail.id }));
  });

  it.each([
    ['Spam', 'Junk'],
    ['SPAM', 'SPAM'],
  ])('uses the reader destination with Junk and %s and stays open on failure', async (name, target) => {
    const mail = message('imap_42', { source: 'imap' });
    const moved = vi.fn();
    mocks.fetchMessage.mockResolvedValue(mail);
    mocks.folders.mockResolvedValue({ folders: [{ name: 'Junk', type: 'Spam' }, { name, type: 'Spam' }] });
    mocks.move.mockRejectedValueOnce(new Error('Move rejected'));
    await act(async () => {
      root.render(<MailViewer mail={mail} account={{ email: 'reader@example.test' }} onMoved={moved} />);
      await Promise.resolve();
    });
    await act(async () => { action('Mark as spam').click(); await Promise.resolve(); });
    expect(mocks.move).toHaveBeenCalledWith(mail.id, mail.account, expect.objectContaining({ target_folder: target }));
    expect(moved).not.toHaveBeenCalled();
    expect(mocks.toastError).toHaveBeenCalledWith('mail.error_updating');
    expect(action('Mark as spam').disabled).toBe(false);
  });

  it.each(['imap_102', 'imap_42'])('opens the latest sent message across folders with id %s', async (sentId) => {
    const account = { email: 'reader@example.test' };
    const selected = message('imap_42', { source: 'imap', thread_id: 'imap_42' });
    const received = message('imap_101', {
      source: 'imap', imap_folder: '[Gmail]/All Mail', imap_uid: '101',
      thread_id: '123', timestamp: 1, body_text: null,
    });
    const sent = message(sentId, {
      source: 'imap', imap_folder: '[Gmail]/All Mail', imap_uid: sentId.slice(5),
      thread_id: '123', timestamp: 2, body_text: null,
      sender: account.email, type: 'Sent',
    });
    mocks.fetchMessage.mockImplementation((id, query) => Promise.resolve(query?.folder === 'INBOX'
      ? { ...selected, thread_id: '123' }
      : id === sent.id ? { ...sent, body_text: 'My latest sent reply' }
        : { ...received, body_text: 'Earlier received message' }));
    mocks.fetchThread.mockResolvedValue({ messages: [received, sent] });
    await act(async () => {
      root.render(<MailViewer account={account} mail={selected} />);
      await Promise.resolve();
    });
    expect(mocks.fetchThread).toHaveBeenCalledWith('123', account.email, expect.any(AbortSignal));
    expect(container.textContent).toContain('My latest sent reply');
    expect(container.textContent).toContain('sent');
    expect(mocks.fetchMessage).toHaveBeenCalledWith(sent.id, {
      email: account.email, folder: '[Gmail]/All Mail',
    }, expect.any(AbortSignal));
    const earlier = [...container.querySelectorAll('button')]
      .find(button => button.textContent.includes('Fixture'));
    expect(earlier).toBeDefined();
    await act(async () => { earlier?.click(); await Promise.resolve(); });
    expect(container.textContent).toContain('Earlier received message');
  });

  it('keeps the preview usable when explicit analysis is unavailable', async () => {
    let rejectAnalysis: (error: Error) => void = () => undefined;
    mocks.fetchMessage.mockResolvedValue(message('analysis-unavailable'));
    mocks.extractEntities.mockImplementationOnce(() => new Promise((_resolve, reject) => {
      rejectAnalysis = reject;
    }));
    await act(async () => {
      root.render(<MailViewer mail={message('analysis-unavailable')} />);
      await Promise.resolve();
    });

    await act(async () => {
      action('Smart analysis').click();
      await Promise.resolve();
    });
    expect(container.textContent).toContain('Message body');
    expect(action('Smart analysis').disabled).toBe(true);

    await act(async () => {
      rejectAnalysis(new Error('synthetic provider unavailable'));
      await Promise.resolve();
    });

    expect(container.textContent).toContain('Message body');
    expect(container.querySelector(
      '[data-mail-analysis-status="temporarily_unavailable"]',
    )).not.toBeNull();
    expect(action('Smart analysis').disabled).toBe(false);
    expect(mocks.logError).not.toHaveBeenCalled();
    expect(mocks.toastError).not.toHaveBeenCalled();
  });

  it('uses hydrated message identity for inline images in aggregate mail', async () => {
    const selected = message('inline-image', {
      account: null,
      body_text: null,
      imap_folder: null,
      snippet: 'Synthetic preview',
    });
    mocks.fetchMessage.mockResolvedValue(message('inline-image', {
      account: 'hydrated@example.test',
      body_html: '<img alt="Inline logo" src="cid:logo">',
      imap_folder: 'Archive',
    }));
    await act(async () => {
      root.render(<MailViewer account={null} mail={selected} />);
      await Promise.resolve();
    });

    await vi.waitFor(() => {
      expect(container.querySelector('iframe')).not.toBeNull();
    });
    const source = container.querySelector('iframe')?.srcdoc || '';
    expect(source).toContain('/api/mail/messages/inline-image/cid/logo');
    expect(source).toContain('email=hydrated%40example.test');
    expect(source).toContain('folder=Archive');
    expect(source).toContain('data-gnosi-local-image="pending"');
  });
});

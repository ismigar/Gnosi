import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import type { MailMessage } from '../../../shared/api/mail';
import { MailSubmissionError } from '../../../shared/api/mail-specialized';
import MailViewer from './MailViewer';
import type { MailViewerProps } from './mailViewerTypes';


const mocks = vi.hoisted(() => ({
  archive: vi.fn<typeof import('../../../shared/api/mail').archiveMailMessage>(),
  deleteDraft: vi.fn<typeof import('../../../shared/api/mail').deleteMailDraft>(),
  extractEntities: vi.fn<typeof import('../../../shared/api/mail').extractMailEntities>(),
  fetchMessage: vi.fn<typeof import('../../../shared/api/mail').fetchMailMessage>(),
  fetchThread: vi.fn<typeof import('../../../shared/api/mail').fetchMailThread>(),
  getTags: vi.fn<() => Promise<string[]>>(),
  markRead: vi.fn<typeof import('../../../shared/api/mail').markMailRead>(),
  trash: vi.fn<typeof import('../../../shared/api/mail').trashMailMessage>(),
  react: vi.fn<typeof import('../../../shared/api/mail-specialized').replyMailMultipart>(),
  toastError: vi.fn(),
  toastSuccess: vi.fn(),
  t: (key: string, fallback?: unknown): string => typeof fallback === 'string' ? fallback : key,
}));

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: mocks.t }) }));
vi.mock('./MailPdfViewer', () => ({ MailPdfViewer: () => null }));
vi.mock('../../../shared/notifications/toast', () => ({
  toast: { error: mocks.toastError, success: mocks.toastSuccess },
}));
vi.mock('../hooks/useMailTags', () => ({
  useMailTags: () => ({
    messageTags: {}, getMessageTags: mocks.getTags,
    tags: [],
  }),
}));
vi.mock('../../../shared/api/mail-specialized', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../../shared/api/mail-specialized')>(),
  replyMailMultipart: mocks.react,
}));
vi.mock('../../../shared/api/mail', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../../shared/api/mail')>(),
  archiveMailMessage: mocks.archive,
  deleteMailDraft: mocks.deleteDraft,
  extractMailEntities: mocks.extractEntities,
  fetchMailMessage: mocks.fetchMessage,
  fetchMailThread: mocks.fetchThread,
  markMailRead: mocks.markRead,
  trashMailMessage: mocks.trash,
}));


let container: HTMLDivElement;
let root: Root;
const account = { email: 'reader@example.test' };

function message(id: string, extra: Partial<MailMessage> = {}): MailMessage {
  return {
    account: account.email,
    body_text: 'Message body',
    date: '2026-08-30',
    has_attachments: false,
    id,
    imap_folder: 'INBOX',
    imap_uid: '42',
    is_read: true,
    is_starred: false,
    recipient: account.email,
    sender: 'Ada <ada@example.test>',
    subject: `Subject ${id}`,
    thread_id: id,
    timestamp: 0,
    ...extra,
  };
}

async function render(props: MailViewerProps): Promise<void> {
  await act(async () => {
    root.render(<MailViewer account={account} {...props} />);
    await Promise.resolve();
  });
}

function action(title: string): HTMLButtonElement {
  const button = [...container.querySelectorAll('button')].find((item) => item.title === title);
  if (!button) throw new Error(`Missing mail action: ${title}`);
  return button;
}

async function runSmartAnalysis(): Promise<void> {
  await act(async () => {
    action('Smart analysis').click();
    await Promise.resolve();
  });
}

beforeAll(() => {
  const testGlobal = globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT?: boolean };
  testGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
  vi.clearAllMocks();
  mocks.extractEntities.mockResolvedValue({ contacts: [], events: [] });
  mocks.fetchThread.mockResolvedValue({ messages: [] });
  mocks.getTags.mockResolvedValue([]);
  mocks.markRead.mockResolvedValue({ status: 'success' });
  mocks.archive.mockResolvedValue({ status: 'success' });
  mocks.trash.mockResolvedValue({ status: 'success' });
  mocks.deleteDraft.mockResolvedValue({ status: 'success' });
  container = document.createElement('div');
  document.body.append(container);
  root = createRoot(container);
});

afterEach(() => {
  act(() => { root.unmount(); });
  container.remove();
});


function analysisContact() {
  return { company: '', email: 'ada@example.test', name: 'Ada Lovelace', notes: '', phone: '' };
}

describe('MailViewer', () => {
  it.each([
    'reader@example.test', 'a@example.test, b@example.test', 'Ada', 'Ada <a@example.test> <b@example.test>',
    'a@example.test, Bob <bob@example.test>', 'Alice <a@example.test>, Bob <bob@example.test>',
  ])(
    'does not offer a reaction for an ambiguous or own sender %s', async (sender) => {
      const mail = message('imap_42', { sender });
      mocks.fetchMessage.mockResolvedValue(mail);
      await render({ mail });
      expect(container.textContent).toContain('Message body');
      expect(container.querySelector('button[aria-label="mail.react"]')).toBeNull();
      expect(mocks.react).not.toHaveBeenCalled();
    },
  );

  it.each([
    '"Support @ Company" <support@example.test>',
    'Support @ Company <support@example.test>',
    'ada@example.test <ada@example.test>',
    'Ben <subreader@example.test>',
  ])('recognizes a single received mailbox in %s', async (sender) => {
    const mail = message('imap_42', { sender, type: 'Received', source: 'imap' });
    mocks.fetchMessage.mockResolvedValue(mail);
    await render({ mail });
    expect(action('mail.react').disabled).toBe(false);
  });

  it.each([true, false])('keeps a reaction across delayed thread headers (pending %s)', async (pending) => {
    const mail = message('imap_42', {
      source: 'imap', gm_thrid: '3847', thread_id: '3847', internet_message_id: 'item@example.test',
    });
    const copy = { ...mail, id: 'imap_94', imap_uid: '94', imap_folder: '[Gmail]/All Mail' };
    let loadThread!: () => void;
    let confirm!: () => void;
    mocks.fetchMessage.mockResolvedValue(mail);
    mocks.fetchThread.mockReturnValueOnce(new Promise(resolve => {
      loadThread = () => { resolve({ messages: [copy] }); };
    }));
    mocks.react.mockReturnValueOnce(new Promise(resolve => {
      confirm = () => { resolve({ status: 'success' }); };
    }));
    await render({ mail });
    act(() => { action('mail.react').click(); });
    const like = document.querySelector<HTMLButtonElement>('.mail-reaction button[aria-label="mail.reaction_like"]');
    if (!like) throw new Error('Reaction menu missing');
    await act(async () => {
      like.click();
      if (!pending) confirm();
      await Promise.resolve();
    });
    await act(async () => { loadThread(); await Promise.resolve(); });
    expect(action(pending ? 'mail.react' : 'mail.reaction_sent').disabled).toBe(true);
    if (pending) await act(async () => { confirm(); await Promise.resolve(); });
    expect(action('mail.reaction_sent').disabled).toBe(true);
    expect(mocks.react).toHaveBeenCalledTimes(1);
    expect(mocks.react).toHaveBeenCalledWith('imap_42', account.email, 'INBOX', expect.any(FormData));
  });

  it('sends a single direct reaction and reports ambiguous delivery without automatic retry', async () => {
    const mail = message('imap_42', { sender: 'Example, Ada <ada@example.test>' });
    mocks.fetchMessage.mockResolvedValue(mail);
    mocks.react.mockRejectedValueOnce(new MailSubmissionError('unknown'));
    await render({ mail });
    act(() => { action('mail.react').click(); });
    const heart = document.querySelector<HTMLButtonElement>('.mail-reaction button[aria-label="mail.reaction_heart"]');
    if (!heart) throw new Error('Reaction menu missing');
    expect(mocks.react).not.toHaveBeenCalled();
    await act(async () => {
      heart.click();
      heart.click();
      await Promise.resolve();
    });
    expect(mocks.react).toHaveBeenCalledTimes(1);
    expect(mocks.react).toHaveBeenCalledWith('imap_42', account.email, 'INBOX', expect.any(FormData));
    expect(mocks.react.mock.calls[0]?.[3].get('to')).toBe('ada@example.test');
    expect(mocks.toastError).toHaveBeenCalledWith('mail.reaction_unknown');
    expect(mocks.toastSuccess).not.toHaveBeenCalled();
    expect(action('mail.react').disabled).toBe(false);
  });

  it('dismisses the extra actions on Escape and delegates the selected action', async () => {
    const mail = message('actions');
    mocks.fetchMessage.mockResolvedValue(mail);
    await render({ mail });
    const more = container.querySelector<HTMLButtonElement>('button[aria-label="views_header.more_actions"]');
    if (!more) throw new Error('Missing more actions button');
    act(() => { more.click(); });
    expect(more.getAttribute('aria-expanded')).toBe('true');
    act(() => {
      action('Smart analysis').focus();
      document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
    });
    expect(more.getAttribute('aria-expanded')).toBe('false');
    expect(document.activeElement).toBe(more);
    act(() => { more.click(); });
    await runSmartAnalysis();
    expect(mocks.extractEntities).toHaveBeenCalledTimes(1);
    expect(more.getAttribute('aria-expanded')).toBe('false');
  });

  it('renders the selected summary while the local detail request is pending', async () => {
    let resolveDetail: (value: MailMessage) => void = () => undefined;
    mocks.fetchMessage.mockImplementationOnce(() => new Promise((resolve) => {
      resolveDetail = resolve;
    }));
    await render({ mail: message('pending', { body_text: null, snippet: 'Synthetic preview' }) });
    expect(container.textContent).toContain('Subject pending');
    expect(container.textContent).toContain('Synthetic preview');
    expect(container.textContent).not.toContain('mail.loading');
    await act(async () => {
      resolveDetail(message('pending'));
      await Promise.resolve();
    });
  });

  it('marks the loaded folder read without reloading the same message', async () => {
    const selected = message('one', { imap_folder: undefined, is_read: false });
    mocks.fetchMessage.mockResolvedValue(message('one', { imap_folder: 'Inbox/Personal', is_read: false }));
    const onMailRead = vi.fn();
    await render({ mail: selected, onMailRead });
    expect(container.textContent).toContain('Subject one');
    expect(mocks.fetchMessage).toHaveBeenCalledTimes(1);
    expect(mocks.markRead).toHaveBeenCalledWith('one', account.email, 'Inbox/Personal');
    expect(onMailRead).toHaveBeenCalledWith(expect.objectContaining({ account: account.email, id: 'one' }));
    expect(mocks.extractEntities).not.toHaveBeenCalled();
  });

  it('runs smart analysis only after the explicit toolbar action', async () => {
    mocks.fetchMessage.mockResolvedValue(message('analysis'));
    await render({ mail: message('analysis') });
    expect(mocks.extractEntities).not.toHaveBeenCalled();

    await runSmartAnalysis();
    expect(mocks.extractEntities).toHaveBeenCalledWith('Message body', {
      attachments: [],
      recipients: [account.email],
      sender: 'Ada <ada@example.test>',
    }, expect.any(AbortSignal));
    expect(container.querySelector('[data-mail-analysis-status="no_entities"]'))
      .not.toBeNull();
  });

  it('cancels analysis when the same raw id changes account scope', async () => {
    let analysisSignal: AbortSignal | undefined;
    mocks.fetchMessage.mockImplementation((id) => Promise.resolve(message(id)));
    mocks.extractEntities.mockImplementation((_context, _metadata, signal) => {
      analysisSignal = signal;
      return new Promise(() => undefined);
    });
    await render({ mail: message('shared-analysis') });
    await runSmartAnalysis();
    expect(analysisSignal?.aborted).toBe(false);
    await render({ mail: message('shared-analysis', {
      account: 'other@example.test',
    }) });
    expect(analysisSignal?.aborted).toBe(true);
    expect(mocks.toastError).not.toHaveBeenCalled();
  });

  it('distinguishes every actionable analysis failure without automatic toasts', async () => {
    mocks.fetchMessage.mockResolvedValue(message('analysis-status'));
    await render({ mail: message('analysis-status') });
    expect(mocks.extractEntities).not.toHaveBeenCalled();
    expect(container.querySelector('[data-mail-analysis-status]')).toBeNull();
    for (const reason of [
      'not_configured', 'disabled', 'timeout', 'credentials', 'quota',
      'temporarily_unavailable', 'invalid_response', 'internal_error',
    ] as const) {
      mocks.extractEntities.mockResolvedValueOnce({
        analysis_reason: reason,
        contacts: [], events: [], error: reason, status: 'degraded',
      });
      await runSmartAnalysis();
      expect(container.querySelector(`[data-mail-analysis-status="${reason}"]`))
        .not.toBeNull();
    }
    expect(mocks.toastError).not.toHaveBeenCalled();
  });

  it('shows deterministic local results only after manual provider failure', async () => {
    mocks.fetchMessage.mockResolvedValue(message('local-analysis'));
    mocks.extractEntities.mockResolvedValue({
      contacts: [analysisContact()],
      analysis_reason: 'timeout',
      events: [],
      degraded_reason: 'providers_failed',
      local_analysis: {
        attachments: [],
        dates: [],
        indicators: [],
        participants: [],
        summary: {
          confidence: 1,
          kind: 'summary',
          label: 'extractive_summary',
          origin: 'message_body',
          value: 'Message body',
        },
        tasks: [],
      },
      provider: 'local_deterministic',
      provider_attempts: [{ provider: 'fixture', status: 'timeout' }],
      result_source: 'local',
      status: 'complete',
    });
    await render({ mail: message('local-analysis') });
    expect(mocks.extractEntities).not.toHaveBeenCalled();

    await runSmartAnalysis();

    expect(container.querySelector('[data-mail-analysis-status="results"]'))
      .not.toBeNull();
    expect(container.textContent)
      .toContain('Analyzed locally from explicit message content');
    expect(container.textContent).toContain('Ada Lovelace');
    expect(container.textContent).toContain('Message body');
    expect(container.textContent).not.toContain('fixture: timeout');
    expect(container.textContent).toContain('Try online analysis');
    expect(container.querySelector('[data-mail-analysis-provenance="local"]'))
      .not.toBeNull();
    expect(container.querySelector('[data-mail-analysis-degradation="timeout"]'))
      .not.toBeNull();
    expect([action('Smart analysis').disabled, mocks.toastError.mock.calls]).toEqual([false, []]);
    expect(mocks.toastSuccess).not.toHaveBeenCalled();
  });

  it('shows literal local results when no AI provider is configured', async () => {
    mocks.fetchMessage.mockResolvedValue(message('local-without-provider'));
    mocks.extractEntities.mockResolvedValue({
      contacts: [analysisContact()],
      analysis_reason: 'not_configured',
      events: [],
      provider: 'local_deterministic',
      result_source: 'local',
    });
    await render({ mail: message('local-without-provider') });

    await runSmartAnalysis();

    expect(container.querySelector('[data-mail-analysis-status="results"]'))
      .not.toBeNull();
    expect(container.textContent).toContain('Ada Lovelace');
    expect(container.querySelector('[data-mail-analysis-status="not_configured"]'))
      .toBeNull();
    expect(mocks.toastError).not.toHaveBeenCalled();
  });
  it('keeps previous valid results when every provider fails on retry', async () => {
    mocks.fetchMessage.mockResolvedValue(message('preserve-analysis'));
    mocks.extractEntities
      .mockResolvedValueOnce({
        contacts: [analysisContact()],
        events: [],
        provider: 'fixture',
        result_source: 'provider',
        status: 'complete',
      })
      .mockResolvedValueOnce({
        analysis_reason: 'timeout',
        contacts: [analysisContact()],
        degraded_reason: 'providers_failed',
        events: [],
        local_analysis: {
          attachments: [],
          dates: [],
          indicators: [],
          participants: [],
          summary: {
            confidence: 1,
            kind: 'summary',
            label: 'extractive_summary',
            origin: 'message_body',
            value: 'Message body',
          },
          tasks: [],
        },
        provider: 'previous_valid',
        provider_attempts: [{ provider: 'fixture', status: 'timeout' }],
        result_source: 'previous_valid',
        status: 'complete',
      });
    await render({ mail: message('preserve-analysis') });

    await runSmartAnalysis();
    expect(container.textContent).toContain('Ada Lovelace');

    await runSmartAnalysis();

    expect(container.textContent).toContain('Ada Lovelace');
    expect(container.textContent).not.toContain('fixture: timeout');
    expect(container.textContent).toContain('previous valid analysis for this exact message');
    expect(container.querySelector('[data-mail-analysis-source="previous_valid"]'))
      .not.toBeNull();
    expect(container.querySelector('[data-mail-analysis-status="results"]'))
      .not.toBeNull();
    expect(container.querySelector('[data-mail-analysis-provenance="previous"]'))
      .not.toBeNull();
    expect(container.querySelector('[data-mail-analysis-degradation="timeout"]')).not.toBeNull();
    expect([action('Smart analysis').disabled, mocks.toastError.mock.calls]).toEqual([false, []]);
    expect(mocks.markRead).not.toHaveBeenCalled();
  });

  it('recovers from a degraded timeout on a later manual retry', async () => {
    mocks.fetchMessage.mockResolvedValue(message('analysis-recovery'));
    mocks.extractEntities
      .mockResolvedValueOnce({
        contacts: [],
        analysis_reason: 'timeout',
        degraded_reason: 'providers_failed',
        events: [],
        local_analysis: {
          attachments: [], dates: [], indicators: [], participants: [],
          summary: {
            confidence: 1, kind: 'summary', label: 'extractive_summary',
            origin: 'message_body', value: 'Message body',
          },
          tasks: [],
        },
        provider: 'local_deterministic',
        provider_attempts: [{ provider: 'fixture', status: 'timeout' }],
        result_source: 'local',
        status: 'complete',
      })
      .mockResolvedValueOnce({
        contacts: [],
        events: [{
          description: '', end: '2026-09-03T11:00:00', location: '',
          start: '2026-09-03T10:00:00', title: 'Explicit review',
        }],
        provider: 'fixture',
        provider_attempts: [{ provider: 'fixture', status: 'success' }],
        status: 'complete',
      });
    await render({ mail: message('analysis-recovery') });

    await runSmartAnalysis();
    expect(container.querySelector('[data-mail-analysis-status="results"]'))
      .not.toBeNull();

    await runSmartAnalysis();

    expect(container.querySelector('[data-mail-analysis-status="results"]'))
      .not.toBeNull();
    expect(container.textContent).toContain('Explicit review');
  });

  it('shows an actionable error only when deterministic local processing also fails', async () => {
    mocks.fetchMessage.mockResolvedValue(message('local-analysis-failure'));
    mocks.extractEntities.mockResolvedValue({
      contacts: [],
      analysis_reason: 'internal_error',
      degraded_reason: 'providers_failed',
      error: 'internal_error',
      events: [],
      provider: 'local_deterministic',
      result_source: 'local',
      status: 'degraded',
    });
    await render({ mail: message('local-analysis-failure') });

    await runSmartAnalysis();

    expect(container.querySelector('[data-mail-analysis-status="internal_error"]')).not.toBeNull();
    expect(container.textContent).toContain('Message body');
    expect(container.textContent).toContain('Try again; if it persists');
    expect(mocks.toastError).not.toHaveBeenCalled();
  });

  it('waits for the selected detail before fetching its complete thread', async () => {
    let resolveDetail: ((value: MailMessage) => void) | undefined;
    mocks.fetchMessage.mockImplementation(() => new Promise<MailMessage>((resolve) => {
      resolveDetail = resolve;
    }));
    const selected = message('thread-message', { thread_id: 'thread' });
    await render({ mail: selected });
    expect(mocks.fetchThread).not.toHaveBeenCalled();

    await act(async () => {
      resolveDetail?.(selected);
      await Promise.resolve();
      await Promise.resolve();
    });
    expect(mocks.fetchThread).toHaveBeenCalledWith(
      'thread',
      account.email,
      expect.any(AbortSignal),
    );
  });

  it('ignores a late message after selection has changed', async () => {
    let resolveFirst: ((value: MailMessage) => void) | undefined;
    mocks.fetchMessage.mockImplementation((id) => id === 'first'
      ? new Promise<MailMessage>((resolve) => { resolveFirst = resolve; })
      : Promise.resolve(message('second')));
    await render({ mail: message('first') });
    const firstSignal = mocks.fetchMessage.mock.calls[0]?.[2];
    await render({ mail: message('second') });
    expect(firstSignal?.aborted).toBe(true);
    await act(async () => {
      resolveFirst?.(message('first', { is_read: false }));
      await Promise.resolve();
    });
    expect(container.textContent).toContain('Subject second');
    expect(container.textContent).not.toContain('Subject first');
    expect(mocks.markRead).not.toHaveBeenCalled();
  });

  it('preserves reply-all fields and the exact archive undo payload', async () => {
    const selected = message('reply');
    mocks.fetchMessage.mockResolvedValue(selected);
    const onCompose = vi.fn();
    const onActionDone = vi.fn();
    await render({ mail: selected, onCompose, onActionDone });
    act(() => { action('mail.reply_all_title').click(); });
    expect(onCompose).toHaveBeenCalledWith(expect.objectContaining({
      initialCc: account.email,
      initialSubject: 'Re: Subject reply',
      initialTo: 'Ada <ada@example.test>',
      mode: 'reply_all',
      replyToMessageId: 'reply',
      sourceFolder: 'INBOX',
    }));
    await act(async () => {
      action('mail.archive_action').click();
      await Promise.resolve();
    });
    expect(onActionDone).toHaveBeenCalledWith('reply', 'archive', account.email, {
      imap_folder: 'INBOX', imap_uid: '42',
    }, expect.objectContaining({ account: account.email, id: 'reply' }));
  });

  it('deletes vault drafts through the draft endpoint without IMAP trash', async () => {
    const selected = message('draft', { source: 'vault' });
    mocks.fetchMessage.mockResolvedValue(selected);
    const onActionDone = vi.fn();
    await render({ mail: selected, onActionDone });
    await act(async () => {
      action('mail.delete_action').click();
      await Promise.resolve();
    });
    expect(mocks.deleteDraft).toHaveBeenCalledWith('draft');
    expect(mocks.trash).not.toHaveBeenCalled();
    expect(onActionDone).toHaveBeenCalledWith('draft', 'delete_draft', account.email, {},
      expect.objectContaining({ account: account.email, id: 'draft' }));
  });
});

import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, vi } from 'vitest';

import type { MailMessage } from '../../../shared/api/mail';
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

export { account, action, container, message, mocks, render, runSmartAnalysis };

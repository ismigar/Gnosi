import { afterEach, expect, it, vi } from 'vitest';
import { fetchIntegrations } from '../../shared/api/integrations';
import { fetchMailMessage, fetchMailMessages, type MailMessage } from '../../shared/api/mail';
import { queryClient } from '../../shared/api/query-client';
import { currentRequestContext } from '../../shared/api/request-context';
import { writeStorage, removeStorage } from '../../shared/platform/browser-storage';
import { hiddenAccountsKey } from './page/mailboxQueries';
import { prepareInbox, createMailQueue } from './startupInbox';

const events = vi.hoisted(() => ({ receive: () => { /* inactive */ } }));
vi.mock('./mailEvents', () => ({
  subscribeMailboxChanges: (receive: () => void) => { events.receive = receive; return vi.fn(); },
}));
vi.mock('./components/MailViewer', () => ({ default: () => null }));
vi.mock('../../shared/api/integrations', () => ({ fetchIntegrations: vi.fn() }));
vi.mock('../../shared/api/mail', () => ({ fetchMailMessages: vi.fn(), fetchMailMessage: vi.fn() }));

const account = 'visible@example.test';
const rows: MailMessage[] = Array.from({ length: 14 }, (_, i) => ({
  account, id: 'imap_' + String(i + 1), type: 'Received', source: 'imap', imap_folder: 'INBOX',
  imap_uid: String(i + 1), thread_id: 'thread-' + String(i), timestamp: 500 - i, subject: 'Subject',
  internet_message_id: String(i) + '@test', sender: 'ada@example.test', recipient: account,
  is_read: false, is_starred: false, has_attachments: false, date: '2026-12-30',
}));
function findMessage(id: string) {
  const match = rows.find(row => row.id === id);
  if (!match) throw new Error('Unknown fixture ' + id);
  return match;
}
const first = findMessage('imap_1');
let owner = new AbortController();
afterEach(() => {
  owner.abort();
  owner = new AbortController();
  removeStorage(hiddenAccountsKey);
  queryClient.clear();
  vi.useRealTimers();
  vi.resetAllMocks();
});

async function start(extra: { email: string }[] = []) {
  vi.useFakeTimers();
  writeStorage(hiddenAccountsKey, ['hidden@example.test']);
  vi.mocked(fetchIntegrations).mockResolvedValue({ mail_accounts: [
    { email: 'hidden@example.test' }, { email: 'off@example.test', enabled: false }, { email: account }, ...extra,
  ] });
  vi.mocked(fetchMailMessages).mockResolvedValue({ messages: [...rows].reverse(), total: rows.length, next_page_token: null });
  await prepareInbox(currentRequestContext(), owner.signal, () => !owner.signal.aborted);
  await vi.advanceTimersByTimeAsync(0);
}

it('shares exactly the first ten sorted, eligible bodies with the correct mailbox once', async () => {
  const read = vi.mocked(fetchMailMessage);
  read.mockImplementation(id => Promise.resolve(findMessage(id)));
  await start();
  expect(fetchMailMessages).toHaveBeenCalledTimes(1);
  expect(vi.mocked(fetchMailMessages).mock.calls[0]?.[0]).toMatchObject({ email: account, folder: 'INBOX' });
  expect(read.mock.calls.map(([id]) => id)).toEqual(rows.slice(0, 10).map(row => row.id));
  const list = createMailQueue();
  const controller = new AbortController();
  expect(list.claim(['other@example.test'], controller.signal)).toBeUndefined();
  expect(list.claim([account], controller.signal)?.has(account)).toBe(true);
  expect(list.claim([account], controller.signal)).toBeUndefined();
  owner.abort();
  expect(await list.ahead.take(first)?.result).toEqual(rows[0]);
  list.ahead.clear();
});

it('limits outstanding bodies, debounces mailbox changes and abandons them on scope exit', async () => {
  const read = vi.mocked(fetchMailMessage).mockImplementation(() => new Promise(() => undefined));
  await start();
  expect(read).toHaveBeenCalledTimes(3);
  events.receive();
  events.receive();
  await vi.advanceTimersByTimeAsync(500);
  expect(fetchMailMessages).toHaveBeenCalledTimes(2);
  owner.abort();
  expect(read.mock.calls.every(([, , signal]) => signal?.aborted)).toBe(true);
  expect(createMailQueue().claim([account], new AbortController().signal)).toBeUndefined();
});

it('lets the reader take a pending body without another fetch', async () => {
  let resolve!: (row: MailMessage) => void;
  vi.mocked(fetchMailMessage).mockImplementation(id => new Promise(done => {
    if (id === rows[0]?.id) resolve = done;
  }));
  await start();
  const list = createMailQueue();
  list.claim([account], new AbortController().signal);
  const pending = list.ahead.take(first);
  resolve(first);
  expect(await pending?.result).toEqual(rows[0]);
  expect(vi.mocked(fetchMailMessage).mock.calls.filter(([id]) => id === rows[0]?.id)).toHaveLength(1);
  list.ahead.clear();
});

it('starts on the visible account while another account is stalled', async () => {
  vi.mocked(fetchMailMessages).mockImplementationOnce(() => Promise.resolve({ messages: rows, total: rows.length, next_page_token: null }))
    .mockImplementationOnce(() => new Promise(() => undefined));
  const read = vi.mocked(fetchMailMessage).mockRejectedValue(new Error('offline'));
  await start([{ email: 'waiting@example.test' }]);
  await vi.advanceTimersByTimeAsync(300);
  expect(read).toHaveBeenCalledTimes(10);
});

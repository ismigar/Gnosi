import { afterEach, expect, it, vi } from 'vitest';
import { fetchIntegrations } from '../../shared/api/integrations';
import { fetchMailMessage, fetchMailMessages, fetchMailThread, type MailMessage } from '../../shared/api/mail';
import { fetchRemoteMailImage } from '../../shared/api/mail-specialized';
import { queryClient } from '../../shared/api/query-client';
import { currentRequestContext } from '../../shared/api/request-context';
import { writeStorage, removeStorage } from '../../shared/platform/browser-storage';
import { createMailImageWarnings, messageImageContext } from './components/mailImagePolicy';
import { hiddenAccountsKey } from './page/mailboxQueries';
import { prepareInbox, createMailQueue } from './startupInbox';

const settings = vi.hoisted(() => ({
  automatic: false,
  changed: () => { /* inactive */ },
}));
vi.mock('../../shared/hooks/useMailImagePreferences', () => ({
  currentMailImagePreferences: () => ({
    scope: 'startup-test', automatic: settings.automatic,
    senders: settings.automatic ? [] : [{ account: 'visible@example.test', sender: 'ada@example.test' }],
  }),
  subscribeMailImagePreferences: (receive: () => void) => {
    settings.changed = receive;
    return vi.fn();
  },
}));
vi.mock('../../shared/api/mail-specialized', () => ({ fetchRemoteMailImage: vi.fn() }));

const events = vi.hoisted(() => ({ receive: () => { /* inactive */ } }));
vi.mock('./mailEvents', () => ({
  subscribeMailboxChanges: (receive: () => void) => { events.receive = receive; return vi.fn(); },
}));
vi.mock('./components/MailViewer', () => ({ default: () => null }));
vi.mock('../../shared/api/integrations', () => ({ fetchIntegrations: vi.fn() }));
vi.mock('../../shared/api/mail', () => ({ fetchMailMessages: vi.fn(), fetchMailMessage: vi.fn(), fetchMailThread: vi.fn() }));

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
  settings.automatic = false;
  vi.unstubAllGlobals();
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

function newsletter(id: string) {
  return { ...findMessage(id), body_html: '<img src="https://images.example.test/' + id + '.png">' };
}

function withImages(automatic = true) {
  settings.automatic = automatic;
  vi.stubGlobal('createImageBitmap', () => Promise.resolve({ close: vi.fn() }));
  vi.mocked(fetchMailMessage).mockImplementation(id => Promise.resolve(newsletter(id)));
  vi.mocked(fetchMailThread).mockImplementation(thread => Promise.resolve({
    messages: rows.filter(row => row.thread_id === thread),
  }));
  return vi.mocked(fetchRemoteMailImage).mockResolvedValue(new Blob(['image']));
}

it('warms the sorted ten at launch without sender exceptions and reuses the bytes only in the matching inbox', async () => {
  const fetch = withImages();
  await start();
  expect(fetch.mock.calls.map(([url]) => url).sort()).toEqual(
    rows.slice(0, 10).map(row => 'https://images.example.test/' + row.id + '.png').sort());
  const list = createMailQueue(createMailImageWarnings());
  const controller = new AbortController();
  const previous = list.imageCache;
  expect(list.claim(['other@example.test'], controller.signal)).toBeUndefined();
  expect(list.imageCache).toBe(previous);
  expect(list.claim([account], controller.signal)?.has(account)).toBe(true);
  owner.abort();
  // Fresh summary objects on mounting the list must not cause another
  // download or another speculative thread request for a cached image.
  list.ahead.prepare(rows.slice(0, 11).map(row => ({ ...row })), currentRequestContext(), list.warm);
  await vi.advanceTimersByTimeAsync(0);
  expect(fetch).toHaveBeenCalledTimes(10);
  expect(fetchMailThread).toHaveBeenCalledTimes(10);
  list.ahead.clear();
});

it('does not contact senders on Home if only a per-sender permission is set', async () => {
  const fetch = withImages(false);
  await start();
  expect(fetchMailMessage).toHaveBeenCalledTimes(10);
  expect(fetchMailThread).not.toHaveBeenCalled();
  expect(fetch).not.toHaveBeenCalled();
});

it('preserves junk warnings from aliases across handoff and ignores failed or unrelated threads', async () => {
  const fetch = withImages();
  vi.mocked(fetchMailThread).mockResolvedValueOnce({ messages: [{
    ...first, id: 'imap_91', imap_uid: '91', imap_folder: '[Gmail]/Spam',
  }] }).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce({ messages: [first] });
  await start();
  expect(fetch).toHaveBeenCalledTimes(7);
  const warnings = createMailImageWarnings();
  const mail = createMailQueue(warnings);
  mail.claim([account], new AbortController().signal);
  expect(messageImageContext(first, first, { imageWarnings: warnings.forAccount(first) }).manualOnly).toBe(true);
  mail.ahead.clear();
});

it.each(['disabled', 'expired', 'refresh'])('cancels the image queue when %s', async reason => {
  const fetch = withImages().mockImplementation(() => new Promise(() => undefined));
  await start();
  expect(fetch).toHaveBeenCalledTimes(3);
  if (reason === 'disabled') {
    settings.automatic = false;
    settings.changed();
  } else if (reason === 'refresh') events.receive();
  else await vi.advanceTimersByTimeAsync(60_000);
  expect(fetch.mock.calls.every(([, signal]) => signal?.aborted)).toBe(true);
  if (reason === 'expired') expect(createMailQueue().claim([account], new AbortController().signal)).toBeUndefined();
});

it('waits for the combined inbox order before fetching images from a partial list', async () => {
  const fetch = withImages();
  let resolve!: (value: Awaited<ReturnType<typeof fetchMailMessages>>) => void;
  vi.mocked(fetchMailMessages).mockResolvedValueOnce({ messages: rows, total: rows.length, next_page_token: null })
    .mockImplementationOnce(() => new Promise(done => { resolve = done; }));
  await start([{ email: 'waiting@example.test' }]);
  await vi.advanceTimersByTimeAsync(300);
  expect(fetchMailMessage).toHaveBeenCalledTimes(10);
  expect(fetch).not.toHaveBeenCalled();
  resolve({ messages: [], total: 0, next_page_token: null });
  await vi.advanceTimersByTimeAsync(0);
  expect(fetch).toHaveBeenCalledTimes(10);
});

it('reuses unchanged images across mailbox notifications and fetches only the new arrival', async () => {
  const fetch = withImages();
  await start();
  expect(fetch).toHaveBeenCalledTimes(10);
  events.receive();
  await vi.advanceTimersByTimeAsync(450);
  expect(fetch).toHaveBeenCalledTimes(10);
  vi.mocked(fetchMailMessages).mockResolvedValueOnce({
    messages: [{ ...findMessage('imap_11'), timestamp: 900 }, ...rows.slice(0, 10)], total: 11, next_page_token: null,
  });
  events.receive();
  await vi.advanceTimersByTimeAsync(450);
  expect(fetch).toHaveBeenCalledTimes(11);
  expect(fetch.mock.calls.at(-1)?.[0]).toContain('/imap_11.png');
});

it.each(['startup', 'list'])('keeps new junk evidence from the %s during a pending thread handoff', async source => {
  const fetch = withImages();
  const alias = { ...first, id: 'imap_42', imap_uid: '42', imap_folder: '[Gmail]/Spam' };
  let reply!: (result: Awaited<ReturnType<typeof fetchMailThread>>) => void;
  vi.mocked(fetchMailThread).mockImplementationOnce(() => new Promise(resolve => { reply = resolve; }));
  vi.mocked(fetchMailMessages).mockResolvedValueOnce({ messages: [first], total: 1, next_page_token: null });
  await start();
  expect(fetchMailThread).toHaveBeenCalledTimes(1);
  const warnings = createMailImageWarnings();
  const list = createMailQueue(warnings);
  const changed = vi.fn();
  const unsubscribe = warnings.subscribe(first, changed);
  list.claim([account], new AbortController().signal);
  if (source === 'list') warnings.remember([alias]);
  reply({ messages: [source === 'startup' ? alias : first] });
  await vi.advanceTimersByTimeAsync(0);
  list.ahead.prepare([{ ...first }], currentRequestContext(), list.warm);
  await vi.advanceTimersByTimeAsync(0);
  expect(fetch).not.toHaveBeenCalled();
  expect(changed).toHaveBeenCalledTimes(1);
  expect(messageImageContext(first, first, { imageWarnings: warnings.forAccount(first) }).manualOnly).toBe(true);
  unsubscribe();
  list.ahead.clear();
});

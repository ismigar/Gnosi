import { afterEach, expect, it, vi } from 'vitest';

import { fetchMailMessage, type MailMessage } from '../../../shared/api/mail';
import { currentRequestContext } from '../../../shared/api/request-context';
import { createMailImageCache } from './mailImageCache';
import { createMailReadAhead, mailWindow } from './mailReadAhead';

vi.mock('../../../shared/api/mail', () => ({ fetchMailMessage: vi.fn() }));

const message = {
  account: 'mail@example.test', id: 'imap_3', imap_folder: 'INBOX', imap_uid: '3',
  source: 'imap', type: 'Received', subject: 'Next', is_read: false, is_starred: false,
  has_attachments: false, timestamp: 100, sender: 'ada@example.test', recipient: 'mail@example.test',
  internet_message_id: 'next@example.test', date: '2026-01-01', thread_id: '3', body_text: 'Message',
} satisfies MailMessage;

afterEach(() => {
  vi.useRealTimers();
  vi.resetAllMocks();
});

it('adopts a single pending body read and does not fetch with stale context or sparse headers', async () => {
  const scope = currentRequestContext();
  const ahead = createMailReadAhead();
  const fetch = vi.mocked(fetchMailMessage).mockResolvedValue(message);
  ahead.prepare([message], { ...scope, vaultId: 'stale' });
  ahead.prepare([{ ...message, is_spam: true }], scope);
  ahead.prepare([{ ...message, type: 'Draft' }], scope);
  ahead.prepare([{ ...message, internet_message_id: null }], scope);
  expect(fetch).not.toHaveBeenCalled();
  ahead.prepare([message], scope);
  ahead.prepare([{ ...message }], scope);
  const selected = ahead.take(message);
  expect(fetch).toHaveBeenCalledTimes(1);
  expect(fetch).toHaveBeenCalledWith(message.id, { email: message.account, folder: 'INBOX' }, selected?.abort.signal);
  await expect(selected?.result).resolves.toEqual(message);
  expect(ahead.take(message)).toBeNull();
});

it('aborts on a different folder, account or version and ignores failures or mismatched content', async () => {
  const scope = currentRequestContext();
  const ahead = createMailReadAhead();
  const fetch = vi.mocked(fetchMailMessage).mockResolvedValue(message);
  for (const change of [{ imap_folder: 'Sent' }, { account: 'other@example.test' }, { internet_message_id: 'new@example.test' }]) {
    ahead.prepare([message], scope);
    const signal = fetch.mock.lastCall?.[2];
    expect(ahead.take({ ...message, ...change })).toBeNull();
    expect(signal?.aborted).toBe(true);
    fetch.mockResolvedValueOnce({ ...message, ...change });
    ahead.prepare([message], scope);
    await expect(ahead.take(message)?.result).resolves.toBeNull();
  }
  fetch.mockRejectedValueOnce(new Error('offline'));
  ahead.prepare([message], scope);
  await expect(ahead.take(message)?.result).resolves.toBeNull();
  ahead.prepare([message], scope);
  ahead.clear();
  expect(fetch.mock.lastCall?.[2]?.aborted).toBe(true);
});

it('bounds image memory, expires bytes and drops them when the reader loses permission', () => {
  vi.useFakeTimers();
  const cache = createMailImageCache(25, 2);
  const image = new Blob(['image']);
  cache.set('a', image);
  cache.set('b', image);
  expect(cache.get('a')).toBe(image);
  cache.set('c', image);
  expect(cache.get('b')).toBeNull();
  cache.set('d', new Blob(['x'.repeat(26)]));
  expect(cache.get('d')).toBeNull();
  vi.advanceTimersByTime(300_000);
  expect(cache.get('a')).toBeNull();
  cache.set('a', image);
  cache.clear();
  expect(cache.get('a')).toBeNull();
});

it('reuses the account-scoped Graph item ID even if the list omits internetMessageId', async () => {
  const account = currentRequestContext();
  const ahead = createMailReadAhead();
  const graph = {
    ...message, id: 'AAMk1', source: 'microsoft', imap_folder: null, imap_uid: null,
    internet_message_id: null,
  };
  vi.mocked(fetchMailMessage).mockResolvedValue(graph);
  ahead.prepare([graph], account);
  await expect(ahead.take(graph)?.result).resolves.toEqual(graph);
  ahead.prepare([graph], account);
  expect(ahead.take({ ...graph, account: 'different@example.test' })).toBeNull();
  vi.mocked(fetchMailMessage).mockResolvedValue({ ...graph, id: 'AAMk2' });
  ahead.prepare([graph], account);
  await expect(ahead.take(graph)?.result).resolves.toBeNull();
});

it('slides ten ahead and five back with at most three active reads and reuses overlapping bodies', async () => {
  const rows = Array.from({ length: 22 }, (_, i) => ({
    ...message, id: 'imap_' + String(i), imap_uid: String(i), internet_message_id: String(i) + '@example.test',
  }));
  const ahead = createMailReadAhead();
  let active = 0;
  let peak = 0;
  const fetch = vi.mocked(fetchMailMessage).mockImplementation(async id => {
    peak = Math.max(peak, ++active);
    await Promise.resolve();
    active--;
    const match = rows.find(row => row.id === id);    if (!match) throw new Error('unexpected message');    return match;
  });
  const scope = currentRequestContext();
  ahead.prepare(mailWindow(rows, 7), scope);
  expect(fetch).toHaveBeenCalledTimes(3);
  await vi.waitFor(() => { expect(fetch).toHaveBeenCalledTimes(15); });
  expect(peak).toBe(3);
  expect(fetch.mock.calls.map(call => call[0]).sort()).toEqual(
    rows.slice(2, 18).filter(row => row !== rows[7]).map(row => row.id).sort());
  if (!rows[8] || !rows[17]) throw new Error('Missing test rows');
  await expect(ahead.take(rows[8])?.result).resolves.toEqual(rows[8]);
  ahead.prepare(mailWindow(rows, 8), scope);
  expect(fetch).toHaveBeenCalledTimes(17);
  await expect(ahead.take(rows[17])?.result).resolves.toEqual(rows[17]);
  ahead.clear();
});

import { afterEach, expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { fetchMailMessage, type MailMessage } from '../../../shared/api/mail';
import { fetchRemoteMailImage } from '../../../shared/api/mail-specialized';
import { createMailImageCache } from './mailImageCache';
import { createMailReadAhead } from './mailReadAhead';
import { prepareMailImages } from './prepareMailImages';

const prefs = vi.hoisted(() => ({
  scope: 'test', automatic: false, senders: [{ sender: 'ada@example.test', account: 'mail@example.test' }],
}));
vi.mock('../../../shared/api/mail', () => ({ fetchMailMessage: vi.fn() }));
vi.mock('../../../shared/api/mail-specialized', () => ({ fetchRemoteMailImage: vi.fn() }));
vi.mock('../../../shared/hooks/useMailImagePreferences', () => ({ currentMailImagePreferences: () => prefs }));

function newsletter(index: number) {
  return {
    id: 'imap_' + String(index), thread_id: 'imap_' + String(index), imap_folder: 'INBOX', imap_uid: String(index),
    account: 'mail@example.test', source: 'imap', type: 'Received', subject: 'News', is_read: false,
    is_starred: false, has_attachments: false, timestamp: 100, sender: 'ada@example.test',
    recipient: 'mail@example.test', internet_message_id: String(index) + '@example.test', date: '2026-01-01',
    body_html: Array.from({ length: 10 }, (_, n) =>
      '<img src="https://images.example.test/' + String(index) + '/' + String(n) + '.png">').join(''),
  } satisfies MailMessage;
}

afterEach(() => {
  prefs.scope = 'test';
  vi.unstubAllGlobals();
  vi.resetAllMocks();
});

it.each([[1, 2], [3, 3]])('prepares %i newsletters within the shared read budget', async (count, limit) => {
  const rows = Array.from({ length: count }, (_, n) => newsletter(n + 1));
  vi.mocked(fetchMailMessage).mockImplementation(id => {
    const row = rows.find(candidate => candidate.id === id);
    if (!row) throw new Error('Unexpected message');
    return Promise.resolve(row);
  });
  const ahead = createMailReadAhead();
  const cache = createMailImageCache();
  let active = 0;
  let peak = 0;
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  vi.stubGlobal('createImageBitmap', () => Promise.resolve({ close: vi.fn() }));
  const fetch = vi.mocked(fetchRemoteMailImage).mockImplementation(async () => {
    peak = Math.max(peak, ++active);
    await gate;
    active--;
    return new Blob(['image']);
  });
  ahead.prepare(rows, currentRequestContext(), prepareMailImages(cache, () => undefined));
  try {
    await vi.waitFor(() => { expect(active).toBe(limit); });
    release();
    await vi.waitFor(() => { expect(fetch).toHaveBeenCalledTimes(count * 8); });
    expect(peak).toBe(limit);
    expect(new Set(fetch.mock.calls.map(([url]) => url)).size).toBe(count * 8);
  } finally {
    ahead.clear();
    release();
  }
});

it('stops both workers and drops their bytes when the permission scope changes', async () => {
  const row = newsletter(1);
  const cache = createMailImageCache();
  const save = vi.spyOn(cache, 'set');
  const fetch = vi.mocked(fetchRemoteMailImage).mockResolvedValue(new Blob(['image']));
  vi.stubGlobal('createImageBitmap', () => Promise.resolve({ close: vi.fn() }));
  const pending = prepareMailImages(cache, () => undefined)(row, row, new AbortController().signal, work => work());
  expect(fetch).toHaveBeenCalledTimes(2);
  prefs.scope = 'different-vault';
  await pending;
  expect(fetch).toHaveBeenCalledTimes(2);
  expect(save).not.toHaveBeenCalled();
});

it('skips an undecodable image without losing the remaining images', async () => {
  const row = newsletter(1);
  const cache = createMailImageCache();
  const save = vi.spyOn(cache, 'set');
  vi.mocked(fetchRemoteMailImage).mockResolvedValue(new Blob(['image']));
  vi.stubGlobal('createImageBitmap', vi.fn().mockRejectedValueOnce(new Error('invalid image'))
    .mockResolvedValue({ close: vi.fn() }));
  await prepareMailImages(cache, () => undefined)(row, row, new AbortController().signal);
  expect(save).toHaveBeenCalledTimes(7);
});

it('stops speculative starts after selection and cancels adopted downloads on navigation', async () => {
  const row = newsletter(1);
  const ahead = createMailReadAhead();
  const cache = createMailImageCache();
  vi.mocked(fetchMailMessage).mockResolvedValue(row);
  vi.stubGlobal('createImageBitmap', () => Promise.resolve({ close: vi.fn() }));
  let finish!: (image: Blob) => void;
  const fetch = vi.mocked(fetchRemoteMailImage)
    .mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
    .mockImplementation(() => new Promise(() => undefined));
  ahead.prepare([row], currentRequestContext(), prepareMailImages(cache, () => undefined));
  await vi.waitFor(() => { expect(fetch).toHaveBeenCalledTimes(2); });
  const saved = vi.spyOn(cache, 'set');
  const selected = ahead.take(row);
  const pending = fetch.mock.calls[1]?.[1];
  expect(pending?.aborted).toBe(false);
  finish(new Blob(['first']));
  await vi.waitFor(() => { expect(saved).toHaveBeenCalledTimes(1); });
  expect(fetch).toHaveBeenCalledTimes(2);
  selected?.abort.abort();
  expect(pending?.aborted).toBe(true);
});

it('cancels a transfer when a refresh marks the same message as junk', async () => {
  const row = newsletter(1);
  const ahead = createMailReadAhead();
  const cache = createMailImageCache();
  vi.mocked(fetchMailMessage).mockResolvedValue(row);
  const fetch = vi.mocked(fetchRemoteMailImage).mockImplementation(() => new Promise(() => undefined));
  const warm = prepareMailImages(cache, () => undefined);
  ahead.prepare([row], currentRequestContext(), warm);
  await vi.waitFor(() => { expect(fetch).toHaveBeenCalledTimes(2); });
  ahead.prepare([{ ...row, thread_messages: [{ ...row, is_spam: true }] }], currentRequestContext(), warm);
  expect(fetch.mock.calls.every(([, signal]) => signal?.aborted)).toBe(true);
  ahead.clear();
});

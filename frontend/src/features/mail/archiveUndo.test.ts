import { afterEach, expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../shared/api/request-context';
import { queryClient } from '../../shared/api/query-client';
import { changeMailCounts, countsKey, observeMailRemovals, pendingRemovals, removeMail, type ArchiveDecision } from './mailChanges';

const email = 'inbox@example.test';
const mail = { account: email, source: 'imap', id: 'imap_3', imap_uid: '3', imap_folder: 'INBOX', is_read: false };
const scope = currentRequestContext();
const key = countsKey(scope, email);
const initial = { INBOX: { total: 10, unread: 2 }, ARCHIVE: { total: 20, unread: 4 }, all: { total: 30, unread: 6 } };

afterEach(() => { queryClient.clear(); });

function start(send: () => Promise<unknown>) {
  queryClient.setQueryData(key, initial);
  let hold: ArchiveDecision | undefined;
  const stop = observeMailRemovals((removal, state) => {
    if (state === 'pending') hold = removal.holdArchive?.();
  });
  const result = removeMail(email, mail, 'archive', 'INBOX', send);
  stop();
  if (!hold) throw new Error('Missing archive window');
  return { hold, result };
}

it('restores the original mailbox counts while retaining a read confirmed during the undo window', async () => {
  const send = vi.fn(() => Promise.resolve());
  const { hold, result } = start(send);
  expect(queryClient.getQueryData(key)).toMatchObject({ INBOX: { total: 9, unread: 1 }, ARCHIVE: { total: 21, unread: 5 } });
  await changeMailCounts(email, mail, 'read', () => Promise.resolve(), 'INBOX', scope);
  hold.cancel();
  hold.commit();
  expect(await result).toBe(false);
  expect(send).not.toHaveBeenCalled();
  expect(pendingRemovals(JSON.stringify(scope))).toEqual([]);
  expect(queryClient.getQueryData(key)).toEqual({ INBOX: { total: 10, unread: 1 }, ARCHIVE: initial.ARCHIVE,
    all: { total: 30, unread: 5 } });
});

it('commits only once, restores a failed move, and lets a reader without Undo send immediately', async () => {
  const rejected = vi.fn(() => Promise.reject(new Error('refused')));
  const { hold, result } = start(rejected);
  expect(rejected).not.toHaveBeenCalled();
  hold.commit();
  hold.cancel();
  hold.commit();
  await expect(result).rejects.toThrow('refused');
  expect(rejected).toHaveBeenCalledTimes(1);
  expect(queryClient.getQueryData(key)).toEqual(initial);
  const send = vi.fn(() => Promise.resolve());
  const immediate = removeMail(email, mail, 'archive', 'INBOX', send);
  expect(send).toHaveBeenCalledTimes(1);
  expect(await immediate).toBe(true);
});

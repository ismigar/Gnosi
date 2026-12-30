import { afterEach, expect, it } from 'vitest';

import type { MailCounts } from '../../shared/api/mail';
import { queryClient } from '../../shared/api/query-client';
import { changeMailCounts, countsKey, pendingCounts, readMailOnce } from './mailChanges';

const scope = { vaultId: 'v', userId: 'u', workspaceId: 'w', userEmail: '' };
const email = 'a@example.test';
const key = countsKey(scope, email);
const mail = { source: 'imap', id: 'imap_3', imap_uid: '3', imap_folder: 'INBOX', is_read: false };
const initial = { INBOX: { total: 10, unread: 2 }, all: { total: 15, unread: 4 } };
const counts = () => queryClient.getQueryData<MailCounts>(key);
afterEach(() => { queryClient.clear(); });

it('restores totals but keeps a simultaneous read when trash fails', async () => {
  queryClient.setQueryData(key, initial);
  let reject!: (error: Error) => void;
  const wait = new Promise<void>((_, fail) => { reject = fail; });
  const remove = changeMailCounts(email, mail, 'trash', () => wait, 'INBOX', scope);
  await changeMailCounts(email, mail, 'read', () => Promise.resolve(), 'INBOX', scope);
  expect(pendingCounts(scope, email)).toEqual({ INBOX: { total: 9, unread: 1 }, all: { total: 14, unread: 3 } });
  reject(new Error('refused'));
  await expect(remove).rejects.toThrow('refused');
  expect(counts()).toEqual({ INBOX: { total: 10, unread: 1 }, all: { total: 15, unread: 3 } });
  expect(pendingCounts(scope, email)).toBeUndefined();
});

it('keeps archive in All Mail, scopes Graph by listing, and never decrements unread for read mail', async () => {
  const graphCounts = { INBOX: initial.INBOX, all: initial.INBOX };
  queryClient.setQueryData(key, graphCounts);
  const graph = { id: 'graph-1', source: 'microsoft', is_read: false };
  await changeMailCounts(email, graph, 'trash', () => Promise.resolve(), 'all', scope);
  expect(counts()).toEqual(graphCounts);
  await changeMailCounts(email, graph, 'trash', () => Promise.resolve(), 'INBOX', scope);
  expect(counts()).toEqual({ INBOX: { total: 9, unread: 1 }, all: { total: 9, unread: 1 } });
  queryClient.setQueryData(key, initial);
  await changeMailCounts(email, { ...mail, is_read: true }, 'archive', () => Promise.resolve(), 'INBOX', scope);
  expect(counts()).toEqual({ INBOX: { total: 9, unread: 2 }, all: initial.all });
});

it('separates a refused removal from a successful one with the same UID in another folder', async () => {
  queryClient.setQueryData(key, { ...initial, SENT: { total: 4, unread: 2 } });
  let finish!: () => void;
  const wait = new Promise<void>(resolve => { finish = resolve; });
  const success = changeMailCounts(email, mail, 'trash', () => wait, 'all', scope);
  await expect(changeMailCounts(email, { ...mail, imap_folder: 'SENT' }, 'trash',
    () => Promise.reject(new Error('offline')), 'all', scope)).rejects.toThrow('offline');
  expect(counts()).toEqual({ INBOX: { total: 9, unread: 1 }, SENT: { total: 4, unread: 2 }, all: { total: 14, unread: 3 } });
  finish();
  await success;
});

it('shares a pending read across reader recovery, isolates UIDs by mailbox and releases failed reads', async () => {
  let calls = 0;
  let refuse!: (error: Error) => void;
  const held = new Promise<void>((_, reject) => { refuse = reject; });
  const read = () => { calls++; return held; };
  const first = readMailOnce(email, mail, read, 'INBOX', scope);
  const reopened = readMailOnce(email, mail, read, 'all', scope);
  const other = readMailOnce(email, { ...mail, imap_folder: 'SENT' }, read, 'SENT', scope);
  expect(calls).toBe(2);
  refuse(new Error('offline'));
  const results = await Promise.allSettled([first, reopened, other]);
  expect(results.map(result => result.status)).toEqual(['rejected', 'rejected', 'rejected']);
  await expect(readMailOnce(email, mail, () => Promise.resolve('ok'), 'INBOX', scope)).resolves.toBe('ok');
});

it('moves an unread message into a known Archive immediately and rolls back both counts on refusal', async () => {
  const before = { ...initial, ARCHIVE: { total: 5, unread: 2 } };
  queryClient.setQueryData(key, before);
  const archive = changeMailCounts(email, mail, 'archive', () => Promise.reject(new Error('offline')), 'INBOX', scope);
  expect(counts()).toEqual({
    INBOX: { total: 9, unread: 1 }, ARCHIVE: { total: 6, unread: 3 }, all: initial.all,
  });
  await expect(archive).rejects.toThrow('offline');
  expect(counts()).toEqual(before);
  await changeMailCounts(email, { ...mail, gm_thrid: 'gmail-1' }, 'archive', () => Promise.resolve(), 'INBOX', scope);
  expect(counts()?.ARCHIVE).toEqual(before.ARCHIVE);
});

it.each([true, false])('combines archive with a simultaneous automatic read (read first: %s)', async readFirst => {
  queryClient.setQueryData(key, { ...initial, ARCHIVE: { total: 5, unread: 2 } });
  let failRead!: (reason: Error) => void;
  const wait = new Promise<void>((_, reject) => { failRead = reject; });
  const read = () => changeMailCounts(email, mail, 'read', () => wait, 'INBOX', scope);
  const archive = () => changeMailCounts(email, mail, 'archive', () => Promise.resolve(), 'INBOX', scope);
  const first = readFirst ? read() : archive();
  const second = readFirst ? archive() : read();
  const [reading, moving] = readFirst ? [first, second] : [second, first];
  await moving;
  expect(counts()?.ARCHIVE).toEqual({ total: 6, unread: 2 });
  failRead(new Error('offline'));
  await expect(reading).rejects.toThrow('offline');
  expect(counts()).toEqual({
    INBOX: { total: 9, unread: 1 }, ARCHIVE: { total: 6, unread: 3 }, all: initial.all,
  });
});

import { afterEach, expect, it } from 'vitest';
import type { MailCounts } from '../../../shared/api/mail';
import { queryClient } from '../../../shared/api/query-client';
import { leaveUnreadInbox } from './mailboxQueries';

const scope = { vaultId: 'v', userId: 'u', workspaceId: 'w', userEmail: '' };
const email = 'a@example.test';
const key = ['mail-counts', scope, email];
const mail = { source: 'imap', id: 'imap_3', imap_folder: 'INBOX', is_read: false };
const count = () => queryClient.getQueryData<MailCounts>(key)?.INBOX?.unread;
afterEach(() => { queryClient.clear(); });

it('decrements immediately, once for a simultaneous read and deletion, restoring only failures', async () => {
  queryClient.setQueryData(key, { INBOX: { total: 10, unread: 7 } });
  let finish = () => {};
  const wait = new Promise<void>(resolve => { finish = resolve; });
  const read = leaveUnreadInbox(email, mail, () => wait, scope);
  expect(count()).toBe(6);
  const remove = leaveUnreadInbox(email, mail, () => Promise.reject(new Error('offline')), scope);
  expect(count()).toBe(6);
  const other = leaveUnreadInbox(email, { ...mail, id: 'imap_4' }, () => Promise.reject(new Error('offline')), scope);
  expect(count()).toBe(5);
  await Promise.all([expect(remove).rejects.toThrow('offline'), expect(other).rejects.toThrow('offline')]);
  expect(count()).toBe(6);
  finish();
  await read;
  expect(count()).toBe(6);
});

it('isolates folders, accounts and vaults and never invents unread mail', async () => {
  queryClient.setQueryData(key, { INBOX: { total: 8, unread: 1 } });
  const check = () => { expect(count()).toBe(1); return Promise.resolve(); };
  await leaveUnreadInbox(email, { ...mail, is_read: true }, check, scope);
  await leaveUnreadInbox(email, { ...mail, imap_folder: 'Trash' }, check, scope);
  await leaveUnreadInbox('b@example.test', mail, check, scope);
  await leaveUnreadInbox(email, mail, check, { ...scope, vaultId: 'other' });
  await expect(leaveUnreadInbox(email, mail, () => {
    expect(count()).toBe(0);
    return Promise.reject(new Error('failed'));
  }, scope)).rejects.toThrow('failed');
  expect(count()).toBe(1);
});

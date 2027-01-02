import { expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { mailMessageIdentity } from '../mailIdentity';
import { createTagAssignments } from './tagAssignments';

const row = { id: 'imap_1', imap_uid: '1', imap_folder: 'INBOX', account: 'mail@example.test' };
const key = mailMessageIdentity(row);
const scope = () => JSON.stringify(currentRequestContext());
const success = (tag_ids: string[]) => ({ status: 'success' as const, tag_ids });

it('rebases rapid edits on the last confirmation and ignores stale reader and list responses', async () => {
  const save = vi.fn((_row: unknown, ids: string[]) => {
    if (ids.includes('bad')) return Promise.reject(new Error('Rejected'));
    return Promise.resolve(success(ids));
  });
  const tags = createTagAssignments(scope(), () => Promise.resolve(['keep']), save);
  tags.beginRead([row])({ [key]: ['keep'] });
  const stale = tags.beginRead([row]);
  const first = tags.assign(row, 'bad', true);
  const during = tags.beginRead([row]);
  const second = tags.assign(row, 'good', true);
  expect(tags.snapshot()[key]).toEqual(['keep', 'bad', 'good']);
  await expect(first).rejects.toThrow('Rejected');
  await second;
  stale({ [key]: [] });
  during({ [key]: ['bad'] });
  expect(save.mock.calls.map(call => call[1])).toEqual([['keep', 'bad'], ['keep', 'good']]);
  expect(tags.snapshot()[key]).toEqual(['keep', 'good']);
});

it('loads the existing set before a first write, never treating a failed load as empty', async () => {
  const save = vi.fn(() => Promise.resolve(success(['keep', 'new'])));
  const load = vi.fn().mockRejectedValueOnce(new Error('Offline')).mockResolvedValue(['keep']);
  const tags = createTagAssignments(scope(), load, save);
  await expect(tags.assign(row, 'new', true)).rejects.toThrow('Offline');
  expect(save).not.toHaveBeenCalled();
  expect(tags.snapshot()[key]).toEqual([]);
  await tags.assign(row, 'new', true);
  expect(save).toHaveBeenCalledWith(row, ['keep', 'new'], expect.anything());
});

it('isolates refusals across folders and keeps a deleted label out of stale results', async () => {
  const other = { ...row, imap_folder: 'Sent' };
  const id = mailMessageIdentity(other);
  const tags = createTagAssignments(scope(), () => Promise.resolve(['remove', 'keep']), message => {
    if (message.imap_folder === 'INBOX') return Promise.reject(new Error('Rejected'));
    return Promise.resolve(success(['keep']));
  });
  tags.beginRead([row, other])({ [key]: ['remove', 'keep'], [id]: ['remove', 'keep'] });
  const pending = [row, other].map(message => tags.assign(message, 'remove', false));
  expect(tags.snapshot()).toEqual({ [key]: ['keep'], [id]: ['keep'] });
  await Promise.allSettled(pending);
  expect(tags.snapshot()[key]).toEqual(['remove', 'keep']);
  const stale = tags.beginRead([row]);
  tags.forget('keep');
  stale({ [key]: ['remove', 'keep'] });
  expect(tags.snapshot()).toEqual({ [key]: ['remove'], [id]: [] });
});

it('preserves independent edits from a detached reader despite a stale refresh', async () => {
  let stored = ['initial'];
  const windowStore = () => createTagAssignments(scope(), () => Promise.resolve(stored), (_, ids) => {
    stored = ids;
    return Promise.resolve(success(ids));
  });
  const main = windowStore();
  const reader = windowStore();
  main.beginRead([row])({ [key]: stored });
  reader.beginRead([row])({ [key]: stored });
  await reader.assign(row, 'initial', false);
  await reader.assign(row, 'other', true);
  const refresh = main.beginRead([row]);
  const pending = main.assign(row, 'new', true);
  refresh({ [key]: stored });
  await pending;
  expect(stored).toEqual(['other', 'new']);
  expect(main.snapshot()[key]).toEqual(stored);
});

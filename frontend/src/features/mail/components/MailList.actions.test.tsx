import { act } from 'react';
import { describe, expect, it, vi } from 'vitest';

import { dispatchWindowEvent } from '../../../shared/platform/browser-events';
import { mailListMessageIdentity } from './mail-list/mailListModel';
import type { MailListMessage } from './mail-list/mailListTypes';
import {
  account,
  message,
  mocks,
  response,
  setupMailListTestHarness,
} from './MailList.test-harness';

const harness = setupMailListTestHarness();

describe('MailList message actions', () => {
  it('keeps an unread thread identifiable when its newest message is read and the row is selected', async () => {
    const first = { ...message('first'), thread_id: 'thread', source: 'imap' };
    const last = {
      ...message('last'), thread_id: 'thread', source: 'imap',
      timestamp: first.timestamp + 60, is_read: true,
    };
    const onSelectMail = vi.fn();
    mocks.fetchMessages.mockResolvedValue(response([first, last]));
    await harness.render({ onSelectMail });

    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(1);
    expect(harness.container.textContent).toContain(last.subject);
    expect(harness.container.textContent).toContain(last.snippet);
    const checkbox = harness.checkbox();
    expect(checkbox.getAttribute('aria-description')).toBeTruthy();
    await harness.click(checkbox);
    expect(checkbox.checked).toBe(true);
    expect(checkbox.getAttribute('aria-description')).toBeTruthy();
    expect(onSelectMail).not.toHaveBeenCalled();

    await harness.rerender({ onSelectMail, readMail: first });
    expect(harness.checkbox().hasAttribute('aria-description')).toBe(false);
  });

  it('loads pages, preserves the cursor query and batches a selected message', async () => {
    const onBatchDone = vi.fn<() => void>();
    mocks.fetchMessages
      .mockResolvedValueOnce(response([message('one')], 'next'))
      .mockResolvedValueOnce(response([message('two')]));
    await harness.render({ onBatchDone });
    expect(harness.container.textContent).toContain('Subject one');

    await act(async () => {
      harness.intersect();
      await Promise.resolve();
    });
    expect(mocks.fetchMessages).toHaveBeenLastCalledWith(
      {
        email: account.email,
        folder: 'SENT',
        limit: 50,
        offset: 1,
        pageToken: 'next',
      },
      expect.any(AbortSignal),
    );
    expect(harness.container.textContent).toContain('Subject two');
    await harness.click(harness.checkbox());
    await harness.click(harness.button('Mark as read'));

    expect(mocks.batch).toHaveBeenCalledWith(account.email, 'read', ['one']);
    expect(onBatchDone).toHaveBeenCalledOnce();
  });

  it('keeps the physical IMAP folder when marking a selection as read', async () => {
    const onBatchDone = vi.fn();
    mocks.fetchMessages.mockResolvedValueOnce(response([{
      ...message('imap_83'), source: 'imap', imap_uid: '83', imap_folder: '[Gmail]/All Mail',
    }]));
    mocks.markRead.mockResolvedValueOnce({ status: 'success' });
    await harness.render({ onBatchDone, folder: 'all' });
    await harness.click(harness.checkbox());
    await harness.click(harness.button('Mark as read'));
    expect(mocks.markRead).toHaveBeenCalledWith('imap_83', account.email, '[Gmail]/All Mail');
    expect(mocks.batch).not.toHaveBeenCalled();
    expect(onBatchDone).toHaveBeenCalledOnce();
  });

  it('archives the checked messages with Control+Meta+A but leaves text inputs alone', async () => {
    mocks.fetchMessages.mockResolvedValue(response([message('one'), message('two'), message('three')]));
    await harness.render();
    const boxes = [...harness.container.querySelectorAll<HTMLInputElement>('[data-mail-index] input[type="checkbox"]')];
    const [first, second] = boxes;
    if (!first || !second) throw new Error('Missing message checkboxes');
    await harness.click(first);
    await harness.click(second);
    const archive = async (overrides: KeyboardEventInit = {}) => {
      await act(async () => {
        dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'a', ctrlKey: true, metaKey: true, ...overrides }));
        await Promise.resolve();
      });
    };
    const field = document.createElement('input');
    document.body.append(field);
    try {
      field.focus();
      await archive();
    } finally {
      field.remove();
    }
    second.focus();
    await archive({ ctrlKey: false });
    await archive({ repeat: true });
    expect(mocks.archive).not.toHaveBeenCalled();
    await archive();
    expect(mocks.archive).toHaveBeenCalledTimes(2);
    for (const id of ['one', 'two']) expect(mocks.archive).toHaveBeenCalledWith(id, account.email, 'SENT');
    expect(mocks.trash).not.toHaveBeenCalled();
  });

  it('never discards a local draft through the archive shortcut', async () => {
    mocks.fetchMessages.mockResolvedValue(response([{ ...message('local'), source: 'vault' }]));
    await harness.render();
    const box = harness.checkbox();
    await harness.click(box);
    box.focus();
    await act(async () => {
      dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'a', ctrlKey: true, metaKey: true }));
      await Promise.resolve();
    });
    expect(mocks.deleteDraft).not.toHaveBeenCalled();
    expect(mocks.archive).not.toHaveBeenCalled();
    expect(harness.container.textContent).toContain('Subject local');
  });

  it('selects colliding provider ids independently across accounts', async () => {
    const onSelectMail = vi.fn<(mail: MailListMessage) => void>();
    const firstMessage = { ...message('shared'), account: account.email };
    mocks.fetchMessages.mockImplementation((query) =>
      Promise.resolve(
        response([
          {
            ...message('shared'),
            account: query.email,
            subject:
              query.email === account.email
                ? 'First scoped item'
                : 'Second scoped item',
          },
        ]),
      ),
    );
    await harness.render({
      account: null,
      accounts: [account, { email: 'two@example.com' }],
      onSelectMail,
      selectedMailIdentity: mailListMessageIdentity(firstMessage),
    });
    const checkboxes = [
      ...harness.container.querySelectorAll<HTMLInputElement>(
        'input[aria-label]',
      ),
    ];
    expect(checkboxes).toHaveLength(2);
    const first = checkboxes[0];
    if (!(first instanceof HTMLInputElement)) {
      throw new Error('Missing first checkbox');
    }
    await harness.click(first);

    expect(harness.container.querySelector('[data-selection-actions]')?.textContent).toContain('bulk_actions.selected_count');
    expect(checkboxes[0]?.checked).toBe(true);
    expect(checkboxes[1]?.checked).toBe(false);
    await harness.click(harness.button('Mark as read'));
    expect(mocks.batch).toHaveBeenCalledWith(account.email, 'read', ['shared']);
    expect(mocks.batch).not.toHaveBeenCalledWith(
      'two@example.com',
      'read',
      ['shared'],
    );
    const rows = [
      ...harness.container.querySelectorAll<HTMLElement>('[data-mail-index]'),
    ];
    expect(
      rows.filter((row) => row.className.includes('mail-row-selected')),
    ).toHaveLength(1);
    const secondRow = rows.at(1);
    if (!secondRow) throw new Error('Missing second scoped row');
    await harness.click(secondRow);
    expect(onSelectMail).toHaveBeenCalledWith(
      expect.objectContaining({ account: 'two@example.com', id: 'shared' }),
    );
    act(() => {
      secondRow.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true }));
    });
    const contextArchive = [
      ...harness.container.querySelectorAll('button'),
    ].find((candidate) =>
      candidate.textContent.includes('mail.archive_action'),
    );
    if (!contextArchive) throw new Error('Missing scoped context action');
    expect(contextArchive.getAttribute('aria-keyshortcuts')).toBe('Control+Meta+A');
    expect(contextArchive.querySelector('kbd')?.textContent).toMatch(/^(⌃⌘A|Ctrl\+Meta\+A)$/u);
    const remove = contextArchive.parentElement?.querySelector('[aria-keyshortcuts="Backspace Delete"]');
    expect(remove?.querySelector('kbd')?.textContent).toBe('⌫ / ⌦');
    await harness.click(contextArchive);
    expect(mocks.archive).toHaveBeenCalledWith('shared', 'two@example.com', 'SENT');
  });

  it('keeps the original header in cache when archiving a single checked item fails', async () => {
    mocks.archive.mockRejectedValueOnce(new Error('offline'));
    await harness.render();
    await harness.click(harness.checkbox());
    await harness.click(harness.button('Archive selected'));
    expect(mocks.archive).toHaveBeenCalledOnce();
    expect(mocks.purgeCache).not.toHaveBeenCalled();
    expect(harness.container.textContent).toContain('Subject one');
    expect(mocks.error).toHaveBeenCalled();
  });

  it('keeps a refused UID when a sibling in the same thread was deleted', async () => {
    const rows = ['1', '2'].map(uid => ({
      ...message('imap_' + uid), source: 'imap', imap_uid: uid, thread_id: 'shared',
    }));
    mocks.fetchMessages.mockResolvedValueOnce(response(rows));
    mocks.trash.mockImplementation(async id => {
      await Promise.resolve();
      if (id === 'imap_1') throw new Error('Refused');
    });
    await harness.render();
    await harness.click(harness.checkbox());
    await harness.click(harness.button('Select all'));
    await harness.click(harness.button('Delete selected'));
    expect(mocks.trash).toHaveBeenCalledTimes(2);
    expect(harness.container.textContent).toContain('Subject imap_1');
    expect(harness.container.textContent).not.toContain('Subject imap_2');
    expect(mocks.purgeCache).toHaveBeenCalledExactlyOnceWith([
      expect.objectContaining({ id: 'imap_2', thread_id: null }),
    ]);
  });

  it('restores just the failed message in a multi-message archive', async () => {
    mocks.fetchMessages.mockResolvedValueOnce(response([message('one'), message('two')]));
    mocks.archive.mockRejectedValueOnce(new Error('offline'));
    await harness.render();
    const boxes = harness.container.querySelectorAll<HTMLInputElement>('input[type=checkbox][aria-label]');
    expect(boxes).toHaveLength(2);
    for (const box of boxes) await harness.click(box);
    await harness.click(harness.button('Archive selected'));

    expect(mocks.purgeCache).toHaveBeenCalledExactlyOnceWith([
      expect.objectContaining({ id: 'two' }),
    ]);
    expect(harness.container.textContent).not.toContain('Subject two');
    expect(harness.container.textContent).toContain('Subject one');
    expect(mocks.error).toHaveBeenCalled();
  });

  it('keeps a confirmed read across an older list response but trusts a later refresh', async () => {
    const row = message('one');
    const before = response([row, message('two')]);
    mocks.fetchMessages.mockResolvedValue(before);
    await harness.render();
    let publish!: () => void;
    mocks.fetchMessages.mockImplementationOnce(() => new Promise(resolve => {
      publish = () => { resolve(before); };
    }));
    await harness.rerender({ listRefreshToken: 1 });
    await harness.rerender({ listRefreshToken: 1, readMail: row });
    await act(async () => { publish(); await Promise.resolve(); });
    expect(harness.checkbox().hasAttribute('aria-description')).toBe(false);
    expect(mocks.writeCache.mock.lastCall?.[1]).toMatchObject([{ is_read: true }, { is_read: false }]);
    await harness.rerender({ listRefreshToken: 2, readMail: row });
    expect(harness.checkbox().hasAttribute('aria-description')).toBe(true);
  });

  it('keeps a removed row out of a refresh started before confirmation', async () => {
    let finish!: () => void;
    let publish!: () => void;
    const onRecordAction = vi.fn();
    const rows = [message('one'), message('two')];
    mocks.fetchMessages.mockResolvedValueOnce(response(rows));
    mocks.trash.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    await harness.render({ onRecordAction });
    await harness.click(harness.button('Delete'));
    expect(harness.container.textContent).not.toContain('Subject one');
    expect(onRecordAction).not.toHaveBeenCalled();
    expect(mocks.purgeCache).not.toHaveBeenCalled();
    mocks.fetchMessages.mockImplementationOnce(() => new Promise(resolve => {
      publish = () => { resolve(response(rows)); };
    }));
    await harness.render({ onRecordAction, listRefreshToken: 1 });
    await act(async () => { finish(); await Promise.resolve(); });
    await act(async () => { publish(); await Promise.resolve(); });
    expect(harness.container.textContent).not.toContain('Subject one');
    expect(harness.container.textContent).toContain('Subject two');
    expect(onRecordAction).toHaveBeenCalledTimes(1);
    expect(mocks.writeCache.mock.lastCall?.[1]).toEqual([rows[1]]);
  });

  for (const action of ['archive', 'trash'] as const) {
    it(`inline ${action} preserves an All Mail row's physical folder`, async () => {
      const row = {
        ...message('imap_42'), source: 'imap', imap_uid: '42',
        imap_folder: 'Projects/Reference', thread_id: 'imap_42',
      };
      mocks.fetchMessages.mockResolvedValue(response([row]));
      await harness.render({ folder: 'all' });
      await harness.click(harness.button(action === 'archive' ? 'Archive' : 'Delete'));
      expect(action === 'archive' ? mocks.archive : mocks.trash)
        .toHaveBeenCalledWith(row.id, account.email, row.imap_folder);
    });

    it(`keeps the row and undo history intact after refused inline ${action}`, async () => {
      const onRecordAction = vi.fn();
      (action === 'archive' ? mocks.archive : mocks.trash)
        .mockRejectedValueOnce(new Error('Server refused'));
      await harness.render({ onRecordAction });
      await harness.click(harness.button(action === 'archive' ? 'Archive' : 'Delete'));
      expect(harness.container.textContent).toContain('Subject one');
      expect(mocks.error).toHaveBeenCalledWith('Server refused');
      expect(mocks.purgeCache).not.toHaveBeenCalled();
      expect(onRecordAction).not.toHaveBeenCalled();
    });

    it(`batch ${action} keeps equal UIDs scoped to their physical folders`, async () => {
      const rows = ['Projects/Reference', 'Archive/2025'].map((imap_folder) => ({
        ...message('imap_42'), source: 'imap', imap_uid: '42', imap_folder,
      }));
      mocks.fetchMessages.mockResolvedValue(response(rows));
      await harness.render({ folder: 'all' });
      const checkboxes = [...harness.container.querySelectorAll<HTMLInputElement>('input[aria-label]')];
      for (const checkbox of checkboxes) await harness.click(checkbox);
      await harness.click(harness.button(action === 'archive' ? 'Archive selected' : 'Delete selected'));
      const mutation = action === 'archive' ? mocks.archive : mocks.trash;
      for (const row of rows) {
        expect(mutation).toHaveBeenCalledWith(row.id, account.email, row.imap_folder);
      }
      expect(mutation).toHaveBeenCalledTimes(2);
      expect(mocks.batch).not.toHaveBeenCalled();
    });
  }

  it('keeps keyboard selection and open callbacks behind the shared event adapter', async () => {
    const onSelectMail = vi.fn<(mail: MailListMessage) => void>();
    await harness.render({ onSelectMail });
    await act(async () => {
      dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }));
      await Promise.resolve();
    });
    await act(async () => {
      dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
      await Promise.resolve();
    });

    expect(onSelectMail).toHaveBeenCalledWith(
      expect.objectContaining({ id: 'one' }),
    );
  });

  it('preserves move payloads and restores the message on a move error', async () => {
    mocks.move.mockRejectedValueOnce(new Error('move failed'));
    await harness.render();
    await harness.click(harness.button('Move to folder'));
    const destination = await vi.waitFor(async () => {
      await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); });
      const project = [...document.querySelectorAll('button')].find(
        (candidate) => candidate.textContent.includes('Projects'),
      );
      if (!project) throw new Error('Missing move destination');
      return project;
    });
    await harness.click(destination);

    expect(mocks.move).toHaveBeenCalledWith('one', account.email, {
      imap_folder: 'SENT',
      imap_uid: 'uid-one',
      target_folder: 'Projects',
    });
    expect(harness.container.textContent).toContain('Subject one');
    expect(mocks.error).toHaveBeenCalledWith('move failed');
  });

  it('confirms folder emptying and forces a fresh list only after success', async () => {
    await harness.render({ folder: 'TRASH' });
    await harness.click(harness.button('Empty trash'));
    const confirm = [...document.querySelectorAll('button')].find(
      (candidate) => candidate.textContent.trim() === 'Confirm',
    );
    if (!confirm) throw new Error('Missing empty-folder confirmation');
    await harness.click(confirm);

    expect(mocks.emptyFolder).toHaveBeenCalledWith(account.email, 'TRASH');
    expect(mocks.fetchMessages).toHaveBeenLastCalledWith(
      {
        email: account.email,
        folder: 'TRASH',
        force: true,
        limit: 50,
      },
      expect.any(AbortSignal),
    );
    expect(mocks.success).toHaveBeenCalledWith('Trash emptied');
  });
});

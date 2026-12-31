import { act } from 'react';
import { describe, expect, it, vi } from 'vitest';

import {
  account,
  message,
  mocks,
  response,
  setupMailListTestHarness,
} from './MailList.test-harness';

const harness = setupMailListTestHarness();

describe('MailList draft actions', () => {
  it('never discards a vault draft when archiving a mixed selection', async () => {
    const draft = { ...message('draft_test'), source: 'vault', type: 'Draft', imap_uid: '42' };
    mocks.fetchMessages.mockResolvedValueOnce(response([draft, message('regular')]));
    await harness.render({ folder: 'DRAFTS' });
    await harness.click(harness.button('Archive'));
    for (const checkbox of harness.container.querySelectorAll<HTMLInputElement>('input[aria-label]')) {
      await harness.click(checkbox);
    }
    await harness.click(harness.button('Archive selected'));
    expect(mocks.error).toHaveBeenCalledWith('mail.draft_archive_unavailable');
    expect(mocks.deleteDraft).not.toHaveBeenCalled();
    expect(mocks.archive).not.toHaveBeenCalled();
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(2);
  });

  it.each(['inline', 'batch'])('confirms %s draft deletion without offering an impossible undo', async source => {
    const draft = { ...message('draft_test'), source: 'vault', type: 'Draft', imap_uid: '42' };
    const onRecordAction = vi.fn();
    const onBatchDone = vi.fn();
    mocks.fetchMessages.mockResolvedValueOnce(response([draft]));
    await harness.render({ folder: 'DRAFTS', onRecordAction, onBatchDone });
    if (source === 'batch') await harness.click(harness.checkbox());
    await harness.click(harness.button(source === 'batch' ? 'Delete selected' : 'Delete'));
    expect(mocks.deleteDraft).not.toHaveBeenCalled();
    const confirm = [...document.querySelectorAll('button')].find(button => button.textContent.trim() === 'Confirm');
    if (!confirm) throw new Error('Missing draft deletion confirmation');
    await harness.click(confirm);
    expect(mocks.deleteDraft).toHaveBeenCalledExactlyOnceWith('draft_test');
    expect(mocks.trash).not.toHaveBeenCalled();
    expect(onRecordAction).not.toHaveBeenCalled();
    expect(onBatchDone).toHaveBeenCalledOnce();
  });

  it.each(['inline', 'batch'])('revalidates %s draft rows and counts when removal partly fails', async source => {
    const draft = { ...message('draft_test'), source: 'vault', type: 'Draft', imap_uid: '42' };
    const onBatchDone = vi.fn();
    mocks.fetchMessages.mockResolvedValue(response([draft]));
    mocks.deleteDraft.mockRejectedValueOnce(new Error('Partial cleanup'));
    await harness.render({ folder: 'DRAFTS', onBatchDone });
    if (source === 'batch') await harness.click(harness.checkbox());
    await harness.click(harness.button(source === 'batch' ? 'Delete selected' : 'Delete'));
    const confirm = [...document.querySelectorAll('button')].find(button => button.textContent.trim() === 'Confirm');
    if (!confirm) throw new Error('Missing draft deletion confirmation');
    await harness.click(confirm);
    expect(mocks.error).toHaveBeenCalledOnce();
    expect(mocks.fetchMessages).toHaveBeenLastCalledWith(expect.objectContaining({ force: true }), expect.any(AbortSignal));
    expect(harness.container.textContent).toContain('Subject draft_test');
    expect(onBatchDone).toHaveBeenCalledOnce();
  });

  for (const source of ['inline', 'batch']) {
    async function confirmDeletion() {
      if (source === 'batch') await harness.click(harness.checkbox());
      await harness.click(harness.button(source === 'batch' ? 'Delete selected' : 'Delete'));
      const confirm = [...document.querySelectorAll('button')].find(button => button.textContent.trim() === 'Confirm');
      if (!confirm) throw new Error('Missing draft deletion confirmation');
      await harness.click(confirm);
    }

    it(`keeps Inbox visible after a late ${source} draft deletion failure`, async () => {
      const draft = { ...message('draft_pending'), source: 'vault', type: 'Draft', imap_uid: '2' };
      const inbox = { ...message('imap_3'), imap_folder: 'INBOX', imap_uid: '3' };
      let fail!: (reason: unknown) => void;
      const onBatchDone = vi.fn();
      mocks.deleteDraft.mockImplementationOnce(() => new Promise((_resolve, reject) => { fail = reject; }));
      mocks.fetchMessages.mockImplementation(query => Promise.resolve(response([query.folder === 'INBOX' ? inbox : draft])));
      await harness.render({ folder: 'DRAFTS', onBatchDone });
      await confirmDeletion();
      await harness.rerender({ folder: 'INBOX', onBatchDone });
      expect(harness.container.textContent).toContain('Subject imap_3');
      await act(async () => { fail(new Error('Partial cleanup')); await Promise.resolve(); });
      expect(mocks.fetchMessages.mock.calls.map(([query]) => query.folder)).toEqual(['DRAFTS', 'INBOX']);
      expect(harness.container.textContent).toContain('Subject imap_3');
      expect(harness.container.textContent).not.toContain('Subject draft_pending');
      expect(onBatchDone).toHaveBeenCalledOnce();
    });

    it(`refreshes a remounted all-account list when ${source} draft deletion settles`, async () => {
      const draft = { ...message('draft_pending'), source: 'vault', type: 'Draft', imap_uid: '2' };
      const other = { email: 'two@example.com' };
      let complete!: () => void;
      let removed = false;
      mocks.deleteDraft.mockImplementationOnce(() => new Promise(resolve => {
        complete = () => { removed = true; resolve(); };
      }));
      mocks.fetchMessages.mockImplementation(query => {
        const rows = !removed && query.email === account.email ? [draft] : [];
        return Promise.resolve({ messages: rows, next_page_token: null, total: rows.length });
      });
      await harness.render({ folder: 'DRAFTS' });
      await confirmDeletion();
      await harness.remount({ folder: 'DRAFTS', account: null, accounts: [account, other] });
      expect(harness.container.textContent).toContain('Subject draft_pending');
      await act(async () => { complete(); await Promise.resolve(); });
      expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(0);
    });

    it(`reconciles all server revisions after successful ${source} draft deletion`, async () => {
      const draft = { ...message('draft_pending'), source: 'vault', type: 'Draft', imap_uid: '2' };
      const previous = { ...message('imap_1'), source: 'imap', type: 'Draft', imap_uid: '1' };
      const onBatchDone = vi.fn();
      mocks.fetchMessages.mockResolvedValueOnce(response([draft, previous]))
        .mockResolvedValueOnce({ messages: [], next_page_token: null, total: 0 });
      await harness.render({ folder: 'DRAFTS', onBatchDone });
      expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(2);
      await confirmDeletion();
      expect(mocks.deleteDraft).toHaveBeenCalledExactlyOnceWith(draft.id);
      expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(0);
      expect(onBatchDone).toHaveBeenCalledOnce();
    });
  }

  it('only removes a confirmed draft from the new list if its account becomes unavailable', async () => {
    const other = { email: 'two@example.com' };
    const draft = { ...message('draft_pending'), source: 'vault', type: 'Draft' };
    const keep = { ...message('draft_keep'), source: 'vault', type: 'Draft' };
    let complete!: () => void;
    mocks.deleteDraft.mockImplementationOnce(() => new Promise(resolve => { complete = resolve; }));
    mocks.fetchMessages.mockImplementation(query => {
      if (query.email === other.email) {
        return Promise.resolve(response([{ ...draft, account: other.email, subject: 'Independent' }]));
      }
      if (query.force) return Promise.resolve({ ...response([]), error: 'Temporary outage', total: 0 });
      return Promise.resolve(response([draft, keep]));
    });
    await harness.render({ folder: 'DRAFTS' });
    await harness.click(harness.button('Delete'));
    const confirm = [...document.querySelectorAll('button')].find(button => button.textContent.trim() === 'Confirm');
    if (!confirm) throw new Error('Missing draft deletion confirmation');
    await harness.click(confirm);
    await harness.remount({ folder: 'DRAFTS', account: null, accounts: [account, other] });
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(3);
    await act(async () => { complete(); await Promise.resolve(); });
    expect(harness.container.textContent).not.toContain('Subject draft_pending');
    expect(harness.container.textContent).toContain('Subject draft_keep');
    expect(harness.container.textContent).toContain('Independent');
  });

  it.each([true, false])('reconciles provider drafts in a mixed batch after selecting their account, removed=%s', async removed => {
    const other = { email: 'two@example.com' };
    const local = { ...message('draft_local'), source: 'vault', type: 'Draft' };
    const remote = { ...message('imap_43'), account: other.email, imap_uid: '43', imap_folder: 'DRAFTS', source: 'imap' };
    let complete!: () => void;
    mocks.trash.mockImplementationOnce(() => new Promise((resolve, reject) => {
      complete = () => { if (removed) resolve(); else reject(new Error('Failed to remove')); };
    }));
    mocks.fetchMessages.mockImplementation(query => {
      if (query.force) return Promise.resolve({ ...response([]), error: 'Temporary outage', total: 0 });
      return Promise.resolve(response([query.email === other.email ? remote : local]));
    });
    const accounts = [account, other];
    await harness.render({ folder: 'DRAFTS', account: null, accounts });
    for (const checkbox of harness.container.querySelectorAll<HTMLInputElement>('input[aria-label]')) {
      await harness.click(checkbox);
    }
    await harness.click(harness.button('Delete selected'));
    const confirm = [...document.querySelectorAll('button')].find(button => button.textContent.trim() === 'Confirm');
    if (!confirm) throw new Error('Missing draft deletion confirmation');
    await harness.click(confirm);
    await harness.remount({ folder: 'DRAFTS', account: other, accounts });
    expect(harness.container.textContent).toContain('Subject imap_43');
    await act(async () => { complete(); await Promise.resolve(); });
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(removed ? 0 : 1);
    expect(mocks.fetchMessages).toHaveBeenLastCalledWith(
      expect.objectContaining({ email: other.email, force: true }), expect.any(AbortSignal),
    );
  });
});

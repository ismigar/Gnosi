import { describe, expect, it, vi } from 'vitest';

import { createMailImageWarnings, messageImageContext } from './mailImagePolicy';
import { createMailImageLoader } from './mailImageLoader';
import { fetchRemoteMailImage } from '../../../shared/api/mail-specialized';

vi.mock('../../../shared/api/mail-specialized', () => ({ fetchRemoteMailImage: vi.fn() }));

describe('remote images in opened messages', () => {
  const header = { id: 'm', sender: '"News, weekly" <Editor@Example.test>' };

  it('uses the single mailbox, never a display name or an ambiguous header', () => {
    expect(messageImageContext(header, { id: 'm', sender: 'editor@example.test' }).sender).toBe('editor@example.test');
    expect(messageImageContext(header, { id: 'm', sender: 'different@example.test' }).sender).toBeUndefined();
    for (const sender of ['News, weekly', 'a@example.test, b@example.test', 'a@example.test <b@example.test>', 'Bad\n<editor@example.test>']) {
      expect(messageImageContext({ id: 'm', sender }, { id: 'm' }).sender).toBeUndefined();
    }
  });

  it('keeps the original address evidence for a Gmail alias and requires consent if the thread failed', () => {
    const selected = { ...header, sender: 'another@example.test' };
    expect(messageImageContext(header, header, { main: true, selected }).sender).toBeUndefined();
    expect(messageImageContext(header, header, { main: false, selected }).sender).toBe('editor@example.test');
    expect(messageImageContext(header, header, { threadError: true }).manualOnly).toBe(true);
  });

  it('keeps new and original junk flags across a list refresh while reading', () => {
    const junk = { ...header, is_spam: true };
    expect(messageImageContext(header, header, { main: true, selected: header, latest: junk }).manualOnly).toBe(true);
    expect(messageImageContext(header, header, { main: true, selected: junk, latest: header }).manualOnly).toBe(true);
    expect(messageImageContext(header, header, { main: false, selected: header, latest: junk }).manualOnly).toBe(false);
  });

  it('shares a late warning across open readers and aliases for this account only', () => {
    const warnings = createMailImageWarnings();
    const row = { ...header, source: 'imap', account: 'a@test', imap_uid: '1', imap_folder: 'INBOX', internet_message_id: '<a@b>' };
    const listener = vi.fn();
    const stop = warnings.subscribe(row, listener);
    const manual = (message: typeof row) => messageImageContext(message, message, {
      main: false, imageWarnings: warnings.forAccount(row),
    }).manualOnly;
    warnings.remember([row, { ...row, is_spam: true }]);
    warnings.remember([row]);
    expect(manual(row)).toBe(true);
    expect(manual({ ...row, imap_uid: '2', imap_folder: 'All Mail' })).toBe(true);
    expect(manual({ ...row, imap_uid: '2', internet_message_id: '<another@b>' })).toBe(false);
    expect(warnings.forAccount({ ...row, account: 'b@test' })).toBeUndefined();
    expect(createMailImageWarnings().forAccount(row)).toBeUndefined();
    stop();
    warnings.remember([{ ...row, is_spam: true, imap_uid: '3' }]);
    expect(listener).toHaveBeenCalledTimes(1);
  });

  it.each([{ is_spam: true }, { category: 'SPAM' }, { imap_folder: '[Gmail]/Spam' },
    { imap_folder: 'INBOX.Junk' }, { imap_folder: 'Junk Email' }, { type: 'Spam' }])(
    'keeps junk explicit even if only one representation marks it as junk %o', flags => {
      const junk = { ...header, ...flags };
      expect(messageImageContext(header, junk).manualOnly).toBe(true);
      expect(messageImageContext(junk, header).manualOnly).toBe(true);
      expect(messageImageContext(header, header).manualOnly).toBe(false);
    },
  );

  it('shares duplicate reads and cancels queued images when the reader closes', async () => {
    const controller = new AbortController();
    const load = createMailImageLoader(controller.signal);
    let resolve!: (image: Blob) => void;
    const pending = new Promise<Blob>(complete => { resolve = complete; });
    vi.mocked(fetchRemoteMailImage).mockReturnValue(pending);
    const calls = ['a', 'a', 'b', 'c', 'd', 'e', 'f'].map(source => load(source));
    expect(fetchRemoteMailImage).toHaveBeenCalledTimes(4);
    controller.abort();
    resolve(new Blob(['image']));
    const results = await Promise.allSettled(calls);
    expect(results.filter(result => result.status === 'rejected')).toHaveLength(2);
    expect(fetchRemoteMailImage).toHaveBeenCalledTimes(4);
  });
});

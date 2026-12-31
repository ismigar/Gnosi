import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { dispatchWindowEvent } from '../../../shared/platform/browser-events';
import { mailListMessageIdentity } from './mail-list/mailListModel';
import type { MailListMessage } from './mail-list/mailListTypes';
import { message, mocks, response, setupMailListTestHarness } from './MailList.test-harness';

const harness = setupMailListTestHarness();
afterEach(() => { vi.useRealTimers(); });

async function key(value: string, metaKey = false): Promise<void> {
  await act(async () => {
    dispatchWindowEvent(new KeyboardEvent('keydown', { key: value, metaKey }));
    await Promise.resolve();
  });
}
async function advance(ms: number): Promise<void> {
  await act(async () => { await vi.advanceTimersByTimeAsync(ms); });
}
async function setup() {
  const onSelectMail = vi.fn<(mail: MailListMessage) => void>();
  mocks.fetchMessages.mockResolvedValue(response([message('one'), message('two'), message('three')]));
  await harness.render({ onSelectMail });
  vi.useFakeTimers();
  return onSelectMail;
}

function row(index: number): HTMLElement {
  const element = harness.container.querySelector(`[data-mail-index="${String(index)}"]`);
  if (!(element instanceof HTMLElement)) throw new Error('Missing mail row');
  return element;
}

describe('Mail keyboard reading', () => {
  it('opens only the row where arrows pause for 110 ms, even with an open viewer', async () => {
    const onSelectMail = await setup();
    const viewer = document.createElement('div');
    viewer.dataset.role = 'mail-viewer-scroll';
    const scrollBy = vi.fn();
    viewer.scrollBy = scrollBy;
    harness.container.append(viewer);
    await key('ArrowDown');
    await advance(60);
    await key('ArrowDown');
    await advance(109);
    expect(onSelectMail).not.toHaveBeenCalled();
    await advance(1);
    expect(onSelectMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'two' }));
    expect(scrollBy).not.toHaveBeenCalled();
    expect(row(1).className).toContain('ring-1');
    await key('ArrowUp');
    await advance(500);
    expect(onSelectMail).toHaveBeenLastCalledWith(expect.objectContaining({ id: 'one' }));
  });

  it('handles consecutive key events without losing a move between renders', async () => {
    const onSelectMail = await setup();
    act(() => {
      dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }));
      dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }));
      dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'ArrowDown' }));
    });
    await advance(500);
    expect(onSelectMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'three' }));
  });

  it.each(['folder', 'search', 'composer'])('cancels an opening when changing %s', async change => {
    const onSelectMail = await setup();
    await key('ArrowDown');
    await advance(60);
    await harness.rerender({
      onSelectMail,
      ...(change === 'folder' ? { folder: 'INBOX' } : change === 'search' ? { searchQuery: 'two' } : { isComposing: true }),
    });
    await advance(500);
    expect(onSelectMail).not.toHaveBeenCalled();
  });

  it('opens immediately on click or Enter and cancels the deferred opening', async () => {
    const onSelectMail = await setup();
    await key('ArrowDown');
    await advance(60);
    await harness.click(row(1));
    expect(onSelectMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'two' }));
    await advance(500);
    expect(onSelectMail).toHaveBeenCalledTimes(1);
    await key('ArrowDown');
    await key('Enter');
    expect(onSelectMail).toHaveBeenLastCalledWith(expect.objectContaining({ id: 'three' }));
    await advance(500);
    expect(onSelectMail).toHaveBeenCalledTimes(2);
  });

  it('commits the final arrow selection when Command+Return opens the separate reader', async () => {
    const onSelectMail = await setup();
    const onOpenMail = vi.fn<(mail: MailListMessage) => void>();
    await harness.rerender({ onSelectMail, onOpenMail });
    await key('ArrowDown');
    await key('ArrowDown');
    await key('Enter', true);
    await advance(500);
    expect(onSelectMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'two' }));
    expect(onOpenMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'two' }));
  });

  it('retains read rows and pending keyboard focus when another message becomes read', async () => {
    const onSelectMail = await setup();
    const selectedMailIdentity = mailListMessageIdentity(message('one'));
    await harness.rerender({ onSelectMail, selectedMailIdentity });
    await key('ArrowDown');
    await advance(60);
    await harness.rerender({ onSelectMail, selectedMailIdentity, readMail: message('one') });
    await advance(200);
    expect(onSelectMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'two' }));
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(3);
    expect(row(1).className).toContain('ring-1');
  });

  it('leaves the count warning and other focused controls in charge of their keys', async () => {
    const onSelectMail = await setup();
    await harness.rerender({ onSelectMail, selectedMailIdentity: mailListMessageIdentity(message('one')) });
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    details.append(summary);
    harness.container.append(details);
    act(() => { summary.focus(); });
    expect(document.activeElement).toBe(summary);
    for (const value of ['Enter', 'ArrowDown', 'Delete', 'Backspace']) await key(value);
    await advance(200);
    expect(onSelectMail).not.toHaveBeenCalled();
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(3);
  });

  it('cancels when focus enters an input and leaves typing alone', async () => {
    const onSelectMail = await setup();
    await key('ArrowDown');
    const input = document.createElement('input');
    harness.container.append(input);
    act(() => { input.focus(); });
    await advance(500);
    await key('ArrowDown');
    await advance(500);
    expect(onSelectMail).not.toHaveBeenCalled();
  });

  it('follows the displayed group order rather than the ungrouped sort order', async () => {
    const onSelectMail = vi.fn<(mail: MailListMessage) => void>();
    mocks.fetchMessages.mockResolvedValue(response([
      { ...message('one'), sender: 'Alice', subject: '1' },
      { ...message('two'), sender: 'Bob', subject: '2' },
      { ...message('three'), sender: 'Alice', subject: '3' },
    ]));
    await harness.render({ onSelectMail, activeView: {
      id: 'grouped', name: 'Grouped', actions: [], fields: [], filters: [],
      filter_logic: 'AND', group_by: 'sender', sort_by: 'subject', sort_dir: 'asc',
      created_at: null, updated_at: null,
    } });
    vi.useFakeTimers();
    await key('ArrowDown');
    await key('ArrowDown');
    await advance(500);
    expect(onSelectMail).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ id: 'three' }));
    expect(row(1).textContent).toContain('3');
    expect(row(1).className).toContain('ring-1');
  });

  it('returns the cursor to the visible message if a fast action removes a pending row', async () => {
    const onSelectMail = await setup();
    const selectedMailIdentity = mailListMessageIdentity(message('one'));
    await harness.rerender({ onSelectMail, selectedMailIdentity });
    await key('ArrowDown');
    await key('Delete');
    await advance(200);
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(2);
    expect(row(0).className).toContain('ring-1');
    await key('Backspace');
    await advance(200);
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(1);
  });

  it('cancels if the pending message is removed instead of opening its replacement', async () => {
    const onSelectMail = await setup();
    await key('ArrowDown');
    await advance(60);
    await harness.rerender({ onSelectMail, removedMail: message('one') });
    await advance(500);
    expect(onSelectMail).not.toHaveBeenCalled();
    expect(harness.container.querySelectorAll('[data-mail-index]')).toHaveLength(2);
  });

  it('cancels when the window loses focus', async () => {
    const onSelectMail = await setup();
    await key('ArrowDown');
    act(() => { dispatchWindowEvent(new Event('blur')); });
    await advance(500);
    expect(onSelectMail).not.toHaveBeenCalled();
  });
});

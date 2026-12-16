import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { advance, element, initialMetadata, mount, patches, root, state } from './pageEditor.test-harness';

const cover = () => element('.vault-page-cover img', HTMLImageElement);
const show = (name: string) => mount({
  view: true, noteFilename: name, initialMetadata: { ...initialMetadata, cover: 'Assets/books/' + name + '.gif' },
});
function fail() {
  act(() => { cover().dispatchEvent(new Event('error')); });
}

it('recovers the same cover in place with backoff and no metadata writes', async () => {
  await show('book');
  const first = cover();
  expect(first.src).toContain('/assets/books/book.gif');
  fail();
  await advance(499);
  expect(cover()).toBe(first);
  await advance(1);
  const retry = cover();
  expect(retry).not.toBe(first);
  expect(retry.src).toBe(first.src);
  fail();
  await advance(999);
  expect(cover()).toBe(retry);
  await advance(1);
  const recovered = cover();
  expect(recovered).not.toBe(retry);
  act(() => { recovered.dispatchEvent(new Event('load')); });
  await advance(10000);
  expect(cover()).toBe(recovered);
  expect(recovered.hidden).toBe(false);
  expect(patches()).toEqual([]);
});

it('cancels retries on replacement or unmount and accepts a late success', async () => {
  await show('old');
  fail();
  act(() => { state().handleMetaChange('cover', 'Assets/books/new.gif'); });
  const current = cover();
  expect(current.src).toContain('/assets/books/new.gif');
  await advance(500);
  expect(cover()).toBe(current);
  fail();
  act(() => { current.dispatchEvent(new Event('load')); });
  await advance(500);
  expect(cover()).toBe(current);
  expect(current.hidden).toBe(false);
  const scheduled = vi.spyOn(window, 'setTimeout');
  const cancelled = vi.spyOn(window, 'clearTimeout');
  try {
    fail();
    const timer = scheduled.mock.results.find((_, i) => scheduled.mock.calls[i]?.[1] === 500);
    expect(timer).toBeDefined();
    act(() => { root.render(null); });
    expect(cancelled).toHaveBeenCalledWith(timer?.value);
  } finally {
    scheduled.mockRestore();
    cancelled.mockRestore();
  }
});

it('stops retrying an unavailable cover', async () => {
  await show('missing');
  for (let i = 0; i < 40; i++) {
    fail();
    await advance(4000);
  }
  const last = cover();
  fail();
  await advance(60000);
  expect(cover()).toBe(last);
  expect(last.hidden).toBe(true);
});

import { expect, it, vi } from 'vitest';
import { createMailImageCache, mailImageFrame, mailImageKey } from './mailImageCache';

function deferredImage() {
  let resolve!: (image: Blob) => void;
  const result = new Promise<Blob>(finish => { resolve = finish; });
  return { start: vi.fn((_owner: AbortSignal) => result), resolve };
}

it('shares a transfer only for the same key and lets the remaining reader finish', async () => {
  const cache = createMailImageCache();
  const preload = new AbortController();
  const reader = new AbortController();
  const image = deferredImage();
  const first = cache.share('account-one', preload.signal, image.start);
  const opened = cache.share('account-one', reader.signal, image.start);
  const separate = cache.share('account-two', reader.signal, image.start);
  expect(image.start).toHaveBeenCalledTimes(2);
  preload.abort();
  expect(image.start.mock.calls[0]?.[0].aborted).toBe(false);
  const blob = new Blob(['image']);
  image.resolve(blob);
  await expect(first).rejects.toMatchObject({ name: 'AbortError' });
  await expect(opened).resolves.toBe(blob);
  await expect(separate).resolves.toBe(blob);
});

it.each(['clear', 'navigation'])('ignores a late result after %s without losing its replacement', async reason => {
  const cache = createMailImageCache();
  const old = deferredImage();
  const current = deferredImage();
  const visit = new AbortController();
  const next = new AbortController();
  const stale = cache.share('same', visit.signal, old.start);
  if (reason === 'clear') cache.clear();
  else visit.abort();
  expect(old.start.mock.calls[0]?.[0].aborted).toBe(true);
  const opened = cache.share('same', next.signal, current.start);
  old.resolve(new Blob(['stale']));
  await expect(stale).rejects.toMatchObject({ name: 'AbortError' });
  const second = cache.share('same', next.signal, current.start);
  expect(current.start).toHaveBeenCalledTimes(1);
  const blob = new Blob(['current']);
  current.resolve(blob);
  await expect(opened).resolves.toBe(blob);
  await expect(second).resolves.toBe(blob);
});

it('lets the reader retry a failed shared download', async () => {
  const cache = createMailImageCache();
  const signal = new AbortController().signal;
  const start = vi.fn<() => Promise<Blob>>().mockRejectedValueOnce(new Error('offline')).mockResolvedValue(new Blob(['retry']));
  const attempts = [cache.share('message', signal, start), cache.share('message', signal, start)];
  await expect(Promise.all(attempts)).rejects.toThrow('offline');
  await expect(cache.share('message', signal, start)).resolves.toBeInstanceOf(Blob);
  expect(start).toHaveBeenCalledTimes(2);
});

it('lets the reader use the response while the preview is still being decoded', async () => {
  const cache = createMailImageCache();
  const controller = new AbortController();
  const blob = new Blob(['image']);
  const start = vi.fn(() => Promise.resolve(blob));
  let finish!: () => void;
  const preview = vi.fn(() => new Promise<void>(resolve => { finish = resolve; }));
  const preload = cache.share('same', controller.signal, start, preview);
  await vi.waitFor(() => { expect(preview).toHaveBeenCalledOnce(); });
  try {
    await expect(cache.share('same', new AbortController().signal, start)).resolves.toBe(blob);
    expect(start).toHaveBeenCalledOnce();
  } finally {
    finish();
    await preload;
  }
});

it('hides adopted bytes until authorization and revokes only the denied message', async () => {
  const cache = createMailImageCache();
  const frame = mailImageFrame('vault', 'one', 'Inbox', '1', 'current');
  const source = 'https://images.example.test/photo.png';
  const key = mailImageKey(frame, 'ada', source);
  const other = mailImageKey(mailImageFrame('vault', 'two', 'Inbox', '1', 'current'), 'ada', source);
  const image = new Blob(['image']);
  cache.set(key, image, true);
  cache.set(other, image);
  expect(cache.get(key)).toBeNull();
  expect(cache.get(key, true)).toBe(image);
  const loading = deferredImage();
  const result = cache.share(mailImageKey(frame, 'ada', source + '?more'), new AbortController().signal, loading.start);
  cache.revoke(frame);
  expect(cache.get(key, true)).toBeNull();
  expect(cache.get(other)).toBe(image);
  expect(loading.start.mock.calls[0]?.[0].aborted).toBe(true);
  loading.resolve(image);
  await expect(result).rejects.toMatchObject({ name: 'AbortError' });
});

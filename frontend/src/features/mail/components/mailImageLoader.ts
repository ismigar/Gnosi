import { fetchRemoteMailImage } from '../../../shared/api/mail-specialized';
import type { ImagePreview, MailImageCache } from './mailImageCache';

// Newsletters often repeat an image. Share concurrent reads without sharing
// object URLs or permission across messages. Drop queued work on navigation.
export function createMailImageLoader(signal: AbortSignal, cache?: MailImageCache) {
  const active = new Map<string, Promise<Blob>>();
  const waiting: Array<() => void> = [];
  let running = 0;
  async function load(source: string, key?: string | null, preview?: ImagePreview): Promise<Blob> {
    if (running >= 4) {
      await new Promise<void>(resolve => { waiting.push(resolve); });
    } else {
      running++;
    }
    try {
      signal.throwIfAborted();
      if (!key || !cache) return await fetchRemoteMailImage(source, signal);
      // A queued request may have finished in the other loader while waiting.
      // Only a caller that has permission to start a new fetch may use a
      // response completed after the preview was handed to the reader.
      const saved = cache.get(key, true);
      if (saved) return saved;
      return await cache.share(key, signal, owner => fetchRemoteMailImage(source, owner), preview);
    } finally {
      const next = waiting.shift();
      if (next) next();
      else running--;
      active.delete(source);
    }
  }
  return (source: string, key?: string | null, preview?: ImagePreview) => {
    const existing = active.get(source);
    if (existing) return existing;
    const pending = load(source, key, preview);
    active.set(source, pending);
    return pending;
  };
}

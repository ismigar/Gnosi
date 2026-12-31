import { fetchRemoteMailImage } from '../../../shared/api/mail-specialized';

// Newsletters often repeat an image. Share concurrent reads without sharing
// object URLs or permission across messages. Drop queued work on navigation.
export function createMailImageLoader(signal: AbortSignal) {
  const active = new Map<string, Promise<Blob>>();
  const waiting: Array<() => void> = [];
  let running = 0;
  async function load(source: string): Promise<Blob> {
    if (running >= 4) {
      await new Promise<void>(resolve => { waiting.push(resolve); });
    } else {
      running++;
    }
    try {
      signal.throwIfAborted();
      return await fetchRemoteMailImage(source, signal);
    } finally {
      const next = waiting.shift();
      if (next) next();
      else running--;
      active.delete(source);
    }
  }
  return (source: string) => {
    const existing = active.get(source);
    if (existing) return existing;
    const pending = load(source);
    active.set(source, pending);
    return pending;
  };
}

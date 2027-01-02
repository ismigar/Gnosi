// Scoped to one view. Only authorized callers use these keys, which include
// account, message, sender, content version and source. Never share object URLs.
interface Transfer {
  controller: AbortController;
  result: Promise<Blob>;
  users: number;
}

export type ImagePreview = (image: Blob, owner: AbortSignal) => Promise<void>;

export function mailImageFrame(scope: string, account: string, folder?: string | null, id?: string | null,
  version?: string) {
  return JSON.stringify([scope, account, folder, id, version]);
}

export function mailImageKey(frame: string, sender: string | undefined, source: string) {
  return frame + '\n' + JSON.stringify([sender, source]);
}

export function createMailImageCache(maxBytes = 16 * 1024 * 1024, maxEntries = 128) {
  const entries = new Map<string, { blob: Blob; expires: number; size: number; provisional: boolean }>();
  const pending = new Map<string, Transfer>();
  let bytes = 0;

  async function share(key: string, signal: AbortSignal, start: (owner: AbortSignal) => Promise<Blob>,
    preview?: ImagePreview) {
    signal.throwIfAborted();
    let transfer = pending.get(key);
    if (!transfer) {
      const controller = new AbortController();
      transfer = { controller, result: start(controller.signal), users: 0 };
      pending.set(key, transfer);
    }
    const job = transfer;
    job.users++;
    const release = () => {
      job.users--;
      if (job.users || pending.get(key) !== job) return;
      pending.delete(key);
      if (signal.aborted) job.controller.abort();
    };
    signal.addEventListener('abort', release, { once: true });
    try {
      const blob = await job.result;
      signal.throwIfAborted();
      job.controller.signal.throwIfAborted();
      // Keep the response available during preview decoding. The reader can
      // use the bytes immediately, independent of the preview decoder.
      if (preview) await preview(blob, job.controller.signal);
      return blob;
    } finally {
      signal.removeEventListener('abort', release);
      if (!signal.aborted) release();
    }
  }

  function remove(key: string) {
    const entry = entries.get(key);
    if (entry) bytes -= entry.size;
    entries.delete(key);
  }
  return {
    share,
    clear() {
      entries.clear();
      bytes = 0;
      pending.forEach(job => { job.controller.abort(); });
      pending.clear();
    },
    revoke(frame: string) {
      // A new thread verdict also invalidates a preview which already finished.
      const prefix = frame + '\n';
      for (const key of entries.keys()) if (key.startsWith(prefix)) remove(key);
      for (const [key, job] of pending) {
        if (!key.startsWith(prefix)) continue;
        pending.delete(key);
        job.controller.abort();
      }
    },
    get(key: string, authorized = false) {
      const entry = entries.get(key);
      if (!entry || (entry.provisional && !authorized)) return null;
      if (entry.expires <= Date.now()) { remove(key); return null; }
      entries.delete(key);
      entries.set(key, entry);
      return entry.blob;
    },
    set(key: string, blob: Blob, provisional = false) {
      // The reader can finish decoding first. Never downgrade that result.
      if (provisional && entries.get(key)?.blob === blob) return;
      remove(key);
      const size = blob.size + key.length * 2;
      if (size > maxBytes || !blob.size || maxEntries < 1) return;
      entries.set(key, { blob, size, provisional, expires: Date.now() + 5 * 60_000 });
      bytes += size;
      while (entries.size > maxEntries || bytes > maxBytes) {
        const oldest = entries.keys().next().value;
        if (oldest === undefined) break;
        remove(oldest);
      }
    },
  };
}

export type MailImageCache = ReturnType<typeof createMailImageCache>;

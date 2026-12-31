// Reader-owned, decoded image bytes only. No permissions or object URLs survive
// a view. Keys include the physical message, its version and the exact source.
export function createMailImageCache(maxBytes = 16 * 1024 * 1024, maxEntries = 128) {
  const entries = new Map<string, { blob: Blob; expires: number; size: number }>();
  let bytes = 0;
  function remove(key: string) {
    const entry = entries.get(key);
    if (entry) bytes -= entry.size;
    entries.delete(key);
  }
  return {
    clear() { entries.clear(); bytes = 0; },
    get(key: string) {
      const entry = entries.get(key);
      if (!entry) return null;
      if (entry.expires <= Date.now()) { remove(key); return null; }
      entries.delete(key);
      entries.set(key, entry);
      return entry.blob;
    },
    set(key: string, blob: Blob) {
      remove(key);
      const size = blob.size + key.length * 2;
      if (size > maxBytes || !blob.size || maxEntries < 1) return;
      entries.set(key, { blob, size, expires: Date.now() + 5 * 60_000 });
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

import { getActiveVaultId, getActiveVaultSlug } from '../../../shared/api/vault-context';
import {
  defineStorageKey, jsonStorageCodec, readStorage, writeStorage,
} from '../../../shared/platform/browser-storage';
import { canonicalDocumentSource } from '../../../shared/resources/documentSourceIdentity';
import { isUnknownRecord, toFilesystemPath } from './zoteroReaderModel';

type Position = { pageIndex: number } | { cfi: string; cfiElementOffset?: number } | { scrollYPercent: number };

function position(kind: string, value: unknown): Position | undefined {
  if (!isUnknownRecord(value)) return undefined;
  const { pageIndex, cfi, cfiElementOffset, scrollYPercent } = value;
  if (kind === 'pdf' && typeof pageIndex === 'number'
    && Number.isSafeInteger(pageIndex) && pageIndex >= 0) return { pageIndex };
  if (kind === 'epub' && typeof cfi === 'string' && cfi.length > 0) {
    return typeof cfiElementOffset === 'number' && Number.isFinite(cfiElementOffset)
      ? { cfi, cfiElementOffset } : { cfi };
  }
  if (kind === 'snapshot' && typeof scrollYPercent === 'number'
    && scrollYPercent >= 0 && scrollYPercent <= 100) return { scrollYPercent };
  return undefined;
}

// Keep paths and signed URLs out of local storage keys (FNV-1a, 64 bits).
function fingerprint(source: string): string {
  let hash = 0xcbf29ce484222325n;
  for (const byte of new TextEncoder().encode(source)) {
    hash = BigInt.asUintN(64, (hash ^ BigInt(byte)) * 0x100000001b3n);
  }
  return hash.toString(36);
}

export function readerPosition(src: string, kind: string) {
  const identity = JSON.stringify([
    getActiveVaultId() || getActiveVaultSlug(), kind, toFilesystemPath(canonicalDocumentSource(src)),
  ]);
  const key = defineStorageKey(
    `gnosi.reader.position.v1.${fingerprint(identity)}`,
    jsonStorageCodec((value): value is Position => Boolean(position(kind, value))),
  );
  return {
    initialOptions(previous?: string): { primaryViewState?: Position & { scale?: string } } {
      const saved = position(kind, readStorage(key));
      if (!saved && previous) return readerPosition(previous, kind).initialOptions();
      if (!saved) return {};
      const primaryViewState = 'pageIndex' in saved ? { ...saved, scale: 'page-width' } : saved;
      return { primaryViewState };
    },
    save(state: unknown) {
      const next = position(kind, state);
      if (next) writeStorage(key, next);
    },
  };
}

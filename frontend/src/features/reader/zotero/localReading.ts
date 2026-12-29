import { fetchReferenceTable } from '../../../shared/api/literature-resources';
import { currentRequestContext } from '../../../shared/api/request-context';
import { fetchVaultPagesByTable } from '../../../shared/api/vaults';
import { readerFile, valid } from '../../../shared/resources/appleReading';
import { canonicalDocumentSource } from '../../../shared/resources/documentSourceIdentity';

export async function localReading(src: string, signal: AbortSignal, renamed?: (source: string, previous: string) => void) {
  let path = canonicalDocumentSource(src).normalize('NFC');
  if (!readerFile(path)) return;
  if (typeof AbortSignal.any === 'function') signal = AbortSignal.any([signal, AbortSignal.timeout(12000)]);
  const scope = currentRequestContext();
  const active = () => !signal.aborted && JSON.stringify(scope) === JSON.stringify(currentRequestContext());
  const { table_id: table } = await fetchReferenceTable(signal);
  if (!active() || !table) return;
  const pages = await fetchVaultPagesByTable(table, { include_templates: false }, signal, scope);
  if (!active()) return;
  const same = (value: unknown) => typeof value === 'string' && value.normalize('NFC') === path;
  if (path.toLowerCase().endsWith('.epub')) {
    const aliases = pages.filter(({ metadata }) => same(metadata.library_renamed_to) || same(metadata.library_previous));
    const alias = aliases.length === 1 ? aliases[0]?.metadata : undefined;
    const old = alias?.library_previous;
    const current = alias?.library_renamed_to;
    const flat = /^\/api\/vault\/library\/[^/]+\.epub$/iu;
    if (readerFile(old) && readerFile(current) && flat.test(old) && flat.test(current)
        && (alias?.apple_books_library === current || alias?.['Arxiu/s'] === current
          || (Array.isArray(alias?.['Arxiu/s']) && alias['Arxiu/s'].includes(current)))) {
      path = current.normalize('NFC');
      renamed?.(current, old);
    }
  }
  const matching = pages.filter(({ metadata }) => same(metadata.apple_books_library));
  const meta = matching.length === 1 ? matching[0]?.metadata : undefined;
  const reading = meta?.apple_books_reading;
  const sha = meta?.apple_books_library_sha256;
  if (valid(reading) && typeof sha === 'string' && /^[a-f0-9]{64}$/u.test(sha)) {
    return { sha, reading };
  }
}

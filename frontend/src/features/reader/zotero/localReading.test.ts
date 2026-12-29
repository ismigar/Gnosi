import { expect, it, vi } from 'vitest';
import { localReading } from './localReading';

const api = vi.hoisted(() => ({ fetchReferenceTable: vi.fn(), fetchVaultPagesByTable: vi.fn() }));
vi.mock('../../../shared/api/literature-resources', () => api);
vi.mock('../../../shared/api/vaults', () => api);

it('only projects a single matching library resource within the current request', async () => {
  const reading = { asset: 'A', progress: 0.6, annotations: [], finished: false };
  const path = '/api/vault/library/My book.epub';
  const sha = 'a'.repeat(64);
  const page = { metadata: { apple_books_library: path, apple_books_library_sha256: sha, apple_books_reading: reading } };
  api.fetchReferenceTable.mockResolvedValue({ table_id: 'refs' });
  api.fetchVaultPagesByTable.mockResolvedValue([page]);
  const controller = new AbortController();
  expect(await localReading(encodeURI(path), controller.signal)).toEqual({ reading, sha });
  expect(await localReading(path + '.pdf', controller.signal)).toBeUndefined();
  api.fetchVaultPagesByTable.mockResolvedValue([page, page]);
  expect(await localReading(path, controller.signal)).toBeUndefined();
  api.fetchVaultPagesByTable.mockResolvedValue([page]);
  const pending = localReading(path, controller.signal);
  controller.abort();
  expect(await pending).toBeUndefined();
});

it('reports a previous Library location for one renamed manual EPUB only', async () => {
  const old = '/api/vault/library/old.epub';
  const path = '/api/vault/library/New book.epub';
  const page = { metadata: { library_previous: old, library_renamed_to: path, 'Arxiu/s': path } };
  api.fetchReferenceTable.mockResolvedValue({ table_id: 'refs' });
  api.fetchVaultPagesByTable.mockResolvedValue([page]);
  const previous = vi.fn();
  const signal = new AbortController().signal;
  await localReading(encodeURI(path), signal, previous);
  expect(previous).toHaveBeenCalledWith(path, old);
  previous.mockClear();
  await localReading(old, signal, previous);
  expect(previous).toHaveBeenCalledWith(path, old);
  api.fetchVaultPagesByTable.mockResolvedValue([page, page]);
  await localReading(path, signal, previous);
  expect(previous).toHaveBeenCalledOnce();
});

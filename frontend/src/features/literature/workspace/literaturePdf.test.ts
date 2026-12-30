// @vitest-environment node
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { importLiteratureWorks } from '../../../shared/api/literature';
import { fetchReferenceTable } from '../../../shared/api/literature-resources';
import { currentRequestContext } from '../../../shared/api/request-context';
import { uploadVaultInsertFile } from '../../../shared/api/vault-content';
import { fetchVaultPage, fetchVaultTables, patchVaultPage, type VaultPage } from '../../../shared/api/vaults';
import { attachBookFile, attachLiteraturePdf, reportedPdfUrl } from './literaturePdf';
import type { LiteratureWorkView } from './literatureTypes';

vi.mock('../../../shared/api/literature', () => ({ importLiteratureWorks: vi.fn() }));
vi.mock('../../../shared/api/literature-resources', () => ({ fetchReferenceTable: vi.fn() }));
vi.mock('../../../shared/api/request-context', async (importOriginal) => ({
  ...await importOriginal<typeof import('../../../shared/api/request-context')>(),
  currentRequestContext: vi.fn(),
}));
vi.mock('../../../shared/api/vault-content', () => ({ uploadVaultInsertFile: vi.fn() }));
vi.mock('../../../shared/api/vaults', () => ({
  fetchVaultPage: vi.fn(), fetchVaultTables: vi.fn(), patchVaultPage: vi.fn(),
}));

const scope = { vaultId: 'v', userId: 'u', workspaceId: 'w', userEmail: '' };
const work = { id: 'work', title: 'Paper' } satisfies LiteratureWorkView;
const file = (header = '%PDF-') => new File([header, '1.7'], 'paper.pdf', { type: 'application/pdf' });
const loadFile = (pdf = file()) => () => Promise.resolve(pdf);
const reference = (metadata: Record<string, unknown>, etag: string): VaultPage => ({
  id: 'reference', title: 'Paper', content: '', folder: '', resolved_table_id: 'refs', metadata: { cover: 'existing-cover.jpg', ...metadata }, etag,
});

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(currentRequestContext).mockReturnValue(scope);
  vi.mocked(fetchReferenceTable).mockResolvedValue({ configured: true, table_id: 'refs' });
  vi.mocked(fetchVaultTables).mockResolvedValue([
    { id: 'refs', properties: [{ name: 'Arxiu/s', type: 'files', storage_folder: 'library' }] },
  ]);
  vi.mocked(fetchVaultPage).mockResolvedValue(reference({}, 'new'));
  vi.mocked(uploadVaultInsertFile).mockResolvedValue({ url: 'Library/paper.pdf', path: 'Library/paper.pdf' });
});

describe('PDF actions for saved literature', () => {
  it('uses the direct provider PDF instead of the landing page and rejects unsafe candidates', () => {
    expect(reportedPdfUrl({ locations: [
      { pdf_url: 'https://localhost/paper.pdf' },
      { pdf_url: 'https://192.168.1.1/paper.pdf' },
      { pdf_url: 'https://[::1]/paper.pdf' },
      { pdf_url: 'https://reader:password@example.org/paper.pdf' },
      { pdf_url: 'javascript:alert(1)' },
      { pdf_url: 'https://blocked.example.org/paper', is_oa: false },
      { landing_page_url: 'https://arxiv.org/abs/1234', pdf_url: 'https://arxiv.org/pdf/1234', is_oa: true },
    ] })).toBe('https://arxiv.org/pdf/1234');
    expect(reportedPdfUrl({ locations: [{ landing_page_url: 'https://example.org/article' }] })).toBeUndefined();
  });

  it('reuses an existing reference, preserves its attachments and uses the fresh ETag', async () => {
    const pdf = file();
    const prior = reference({ 'Arxiu/s': 'Library/old.epub' }, 'old');
    vi.mocked(fetchVaultPage).mockResolvedValueOnce(prior).mockResolvedValueOnce(prior)
      .mockResolvedValueOnce(reference({ 'Arxiu/s': ['Library/old.epub', 'Library/other.txt'] }, 'new'));
    await expect(attachLiteraturePdf({ ...work, resource_id: 'reference' }, loadFile(pdf)))
      .resolves.toEqual({ id: 'reference', alreadyAttached: false });
    expect(importLiteratureWorks).not.toHaveBeenCalled();
    expect(uploadVaultInsertFile).toHaveBeenCalledWith(pdf, {
      propertyName: 'Arxiu/s', tableId: 'refs', storageFolder: 'library', targetName: '',
    });
    expect(patchVaultPage).toHaveBeenCalledWith('reference', {
      expected_etag: 'new',
      metadata: { 'Arxiu/s': ['Library/old.epub', 'Library/other.txt', 'Library/paper.pdf'] },
    }, { context: scope, allowLocalSession: true });
  });

  it('imports only when explicitly attaching to an unsaved work', async () => {
    vi.mocked(importLiteratureWorks).mockResolvedValue({
      imported: [{ work_id: work.id, resource_id: 'reference', title: 'Paper', created: true }],
      existing: [], imported_count: 1, existing_count: 0, resource_ids: ['reference'],
    });
    await expect(attachLiteraturePdf(work, loadFile())).resolves.toEqual({ id: 'reference', alreadyAttached: false });
    expect(importLiteratureWorks).toHaveBeenCalledOnce();
    expect(patchVaultPage).toHaveBeenCalledOnce();
  });

  it('does not re-download or replace an existing PDF', async () => {
    const download = vi.fn(loadFile());
    vi.mocked(fetchVaultPage).mockResolvedValueOnce(reference({ 'Arxiu/s': 'Library/existing.pdf' }, 'new'));
    await expect(attachLiteraturePdf({ ...work, resource_id: 'reference' }, download))
      .resolves.toEqual({ id: 'reference', alreadyAttached: true });
    expect(download).not.toHaveBeenCalled();
    expect(uploadVaultInsertFile).not.toHaveBeenCalled();
  });

  it('rejects invalid PDFs and a missing target before any import or write', async () => {
    await expect(attachLiteraturePdf(work, loadFile(file('<html')))).rejects.toMatchObject({ code: 'invalid' });
    vi.mocked(fetchVaultTables).mockResolvedValue([]);
    await expect(attachLiteraturePdf(work, loadFile())).rejects.toMatchObject({ code: 'target' });
    expect(importLiteratureWorks).not.toHaveBeenCalled();
    expect(uploadVaultInsertFile).not.toHaveBeenCalled();
    expect(patchVaultPage).not.toHaveBeenCalled();
  });

  it('does not replace unknown attachment data or patch across a vault change', async () => {
    vi.mocked(fetchVaultPage).mockResolvedValueOnce(reference({}, 'old'))
      .mockResolvedValueOnce(reference({ 'Arxiu/s': [{ path: 'old.pdf' }] }, 'old'));
    await expect(attachLiteraturePdf({ ...work, resource_id: 'reference' }, loadFile())).rejects.toMatchObject({ code: 'target' });
    expect(uploadVaultInsertFile).not.toHaveBeenCalled();
    vi.mocked(uploadVaultInsertFile).mockImplementationOnce(async () => {
      vi.mocked(currentRequestContext).mockReturnValue({ ...scope, vaultId: 'other' });
      await Promise.resolve();
      return { url: 'Library/paper.pdf', path: 'Library/paper.pdf' };
    });
    await expect(attachLiteraturePdf({ ...work, resource_id: 'reference' }, loadFile())).rejects.toMatchObject({ code: 'context' });
    expect(patchVaultPage).not.toHaveBeenCalled();
  });
});

it('attaches a purchased EPUB alongside a PDF, skipping an existing EPUB', async () => {
  const epub = new File(['PK', 'application/epub+zip'], 'one.epub');
  vi.mocked(fetchVaultTables).mockResolvedValue([{ id: 'refs', properties: [{
    name: 'Arxiu/s', type: 'files', storage_folder: 'library', name_pattern: '{Autoria.cognom1} - {Any} - {Title}',
  }] }]);
  const existing = reference({ 'Arxiu/s': 'Library/old.pdf', Autoria: '', Authors: 'Jane Writer', Any: '2025', Title: 'Vol. #2' }, 'v1');
  vi.mocked(fetchVaultPage).mockResolvedValueOnce(existing).mockResolvedValueOnce(existing)
    .mockResolvedValueOnce(reference({ 'Arxiu/s': 'Library/old.epub' }, 'v2'));
  vi.mocked(uploadVaultInsertFile).mockResolvedValue({ path: 'Library/one.epub', url: null });
  await expect(attachBookFile(scope, 'refs', 'reference', epub)).resolves.toBe(true);
  expect(vi.mocked(uploadVaultInsertFile).mock.calls[0]?.[1]?.targetName).toBe('Writer - 2025 - Vol. 2');
  expect(patchVaultPage).toHaveBeenCalledWith('reference', { expected_etag: 'v1',
    metadata: { 'Arxiu/s': ['Library/old.pdf', 'Library/one.epub'] } }, expect.anything());
  await expect(attachBookFile(scope, 'refs', 'reference', epub)).resolves.toBe(false);
  expect(uploadVaultInsertFile).toHaveBeenCalledOnce();
});

it('resumes a copied PDF after a failed link without uploading a second file', async () => {
  const save = vi.fn().mockResolvedValue(undefined);
  vi.mocked(patchVaultPage).mockRejectedValueOnce(new Error('interrupted'));
  await expect(attachBookFile(scope, 'refs', 'reference', file(), { save })).rejects.toThrow('interrupted');
  expect(save).toHaveBeenCalledWith('Library/paper.pdf');
  await expect(attachBookFile(scope, 'refs', 'reference', file(), {
    uploaded: 'Library/paper.pdf', save,
  })).resolves.toBe(true);
  expect(uploadVaultInsertFile).toHaveBeenCalledOnce();
  expect(patchVaultPage).toHaveBeenLastCalledWith('reference', { expected_etag: 'new',
    metadata: { 'Arxiu/s': 'Library/paper.pdf' } }, expect.anything());
});

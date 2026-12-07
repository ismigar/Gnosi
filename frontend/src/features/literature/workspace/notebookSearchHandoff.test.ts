import { describe, expect, it, vi } from 'vitest';
import { importLiteratureWorks } from '../../../shared/api/literature';
import { emptyImport, work } from '../LiteraturePage.test-helpers';
import { LiteraturePdfError } from './literaturePdf';
import { attachSavedLiteraturePdf } from './savedLiteraturePdf';
import { notebookResourceIds } from './notebookSearchHandoff';

vi.mock('../../../shared/api/literature', () => ({ importLiteratureWorks: vi.fn() }));

vi.mock('./savedLiteraturePdf', () => ({ attachSavedLiteraturePdf: vi.fn() }));

const linked = { ...work, id: 'existing-work', title: 'Linked example', in_resources: true, resource_id: 'resource-existing' };

describe('sending search results to a notebook', () => {
  it('opens using existing links without waiting for any import', async () => {
    await expect(notebookResourceIds([linked, linked])).resolves.toEqual({ resourceIds: ['resource-existing'], ranImport: false, failedPdfs: 0 });
    expect(importLiteratureWorks).not.toHaveBeenCalled();
  });

  it('imports only missing resources and returns both sets of IDs', async () => {
    const unlinked = { ...work, id: 'new-work', title: 'Unlinked example', in_resources: false, resource_id: null };
    vi.mocked(importLiteratureWorks).mockResolvedValueOnce({ ...emptyImport, resource_ids: ['resource-new'] });
    await expect(notebookResourceIds([linked, unlinked])).resolves.toEqual({ resourceIds: ['resource-existing', 'resource-new'], ranImport: true, failedPdfs: 0 });
    expect(importLiteratureWorks).toHaveBeenCalledWith([unlinked]);
  });
});

it('attaches PDFs to existing and newly imported resources by work ID before handoff', async () => {
  const newWork = { ...work, id: 'pdf-new', title: 'New publication', resource_id: null, in_resources: false };
  const withoutPdf = { ...linked, id: 'no-pdf', resource_id: 'resource-url', locations: [] };
  vi.mocked(importLiteratureWorks).mockResolvedValueOnce({
    ...emptyImport,
    imported: [{ work_id: newWork.id, resource_id: 'resource-new', title: newWork.title, created: true }],
    resource_ids: ['resource-new'],
  });
  const attach = vi.mocked(attachSavedLiteraturePdf);
  attach.mockClear();
  attach.mockResolvedValue({ id: 'unused', alreadyAttached: false });
  await expect(notebookResourceIds([linked, newWork, withoutPdf], 'saved-search')).resolves.toEqual({
    resourceIds: ['resource-existing', 'resource-url', 'resource-new'], ranImport: true, failedPdfs: 0,
  });
  expect(attach.mock.calls.map(([id, source]) => [id, source.id, source.resource_id])).toEqual([
    ['saved-search', linked.id, 'resource-existing'], ['saved-search', newWork.id, 'resource-new'],
  ]);
});

it('reports a failed PDF without dropping a working resource or overwriting its DOI', async () => {
  const attach = vi.mocked(attachSavedLiteraturePdf);
  attach.mockClear();
  attach.mockRejectedValueOnce(new LiteraturePdfError('unavailable'));
  const other = { ...linked, id: 'second', resource_id: 'resource-second' };
  await expect(notebookResourceIds([linked, other], 'saved-search')).resolves.toEqual({
    resourceIds: ['resource-existing', 'resource-second'], ranImport: false, failedPdfs: 1,
  });
  expect(attach).toHaveBeenCalledTimes(2);
});

it('does not open a notebook under a different vault after a switch during attachment', async () => {
  vi.mocked(attachSavedLiteraturePdf).mockRejectedValueOnce(new LiteraturePdfError('context'));
  await expect(notebookResourceIds([linked], 'saved-search')).rejects.toMatchObject({ code: 'context' });
});

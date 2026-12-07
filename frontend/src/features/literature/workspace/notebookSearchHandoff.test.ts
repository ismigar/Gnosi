import { describe, expect, it, vi } from 'vitest';
import { importLiteratureWorks } from '../../../shared/api/literature';
import { emptyImport, work } from '../LiteraturePage.test-helpers';
import { notebookResourceIds } from './notebookSearchHandoff';

vi.mock('../../../shared/api/literature', () => ({ importLiteratureWorks: vi.fn() }));

const linked = { ...work, id: 'existing-work', title: 'Linked example', in_resources: true, resource_id: 'resource-existing' };

describe('sending search results to a notebook', () => {
  it('opens using existing links without waiting for any import', async () => {
    await expect(notebookResourceIds([linked, linked])).resolves.toEqual({ resourceIds: ['resource-existing'], ranImport: false });
    expect(importLiteratureWorks).not.toHaveBeenCalled();
  });

  it('imports only missing resources and returns both sets of IDs', async () => {
    const unlinked = { ...work, id: 'new-work', title: 'Unlinked example', in_resources: false, resource_id: null };
    vi.mocked(importLiteratureWorks).mockResolvedValueOnce({ ...emptyImport, resource_ids: ['resource-new'] });
    await expect(notebookResourceIds([linked, unlinked])).resolves.toEqual({ resourceIds: ['resource-existing', 'resource-new'], ranImport: true });
    expect(importLiteratureWorks).toHaveBeenCalledWith([unlinked]);
  });
});

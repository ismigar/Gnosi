import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { advance, container, fixture, innerProps, mount } from './pageEditor.test-harness';
import {
  fetchEditorialIndexContext, fetchEditorialPreview, fetchEditorialRetryStatus, retryEditorialSelection,
} from '../../../../../shared/api/resource-processing';

vi.mock('../../../../../shared/api/resource-processing', () => ({
  fetchEditorialIndexContext: vi.fn(),
  fetchEditorialPreview: vi.fn(),
  fetchEditorialRetryStatus: vi.fn(),
  retryEditorialSelection: vi.fn(),
}));

const indexPage = {
  view: true, noteFilename: 'managed-index', brainTableId: 'brain',
  initialMetadata: { id: 'managed-index', table_id: 'brain' },
};
const indexContext = { resource_id: 'resource', source_table_id: 'sources' };
const idle = { running: false, available: true, remaining: 1, completed: 0 };
const running = { ...idle, running: true };
const done = { ...idle, available: false, remaining: 0, completed: 1 };
const retryTitle = 'llm_wiki.editorial_retry_title';
const previewTitle = 'llm_wiki.editorial_preview_title';
const buttonWith = (label: string) =>
  Array.from(container.querySelectorAll('button')).find(button => button.textContent === label);

it('does not show any editorial controls in the source resource', async () => {
  fixture.llmWiki = true;
  await mount({
    ...indexPage, noteFilename: 'resource', initialMetadata: { id: 'resource', table_id: 'sources' },
    allTables: [{ id: 'sources' }, { id: 'brain', properties: [
      { name: 'Source', type: 'relation', config: { plugin_roles: { 'llm-wiki': 'source:sources' } } },
    ] }],
  });
  expect(fetchEditorialIndexContext).not.toHaveBeenCalled();
  expect(fetchEditorialRetryStatus).not.toHaveBeenCalled();
  expect(buttonWith(retryTitle)).toBeUndefined();
  expect(buttonWith(previewTitle)).toBeUndefined();
  expect(container.querySelector('[aria-label="llm_wiki.editorial_selection_title"]')).toBeNull();
});

it('does not show controls on a manually created Brain index or when retry is unavailable', async () => {
  fixture.llmWiki = true;
  vi.mocked(fetchEditorialIndexContext)
    .mockResolvedValueOnce({ resource_id: null, source_table_id: null })
    .mockResolvedValueOnce(indexContext);
  vi.mocked(fetchEditorialRetryStatus).mockResolvedValueOnce(done);
  await mount({ ...indexPage, noteFilename: 'manual-index', initialMetadata: { table_id: 'brain' } });
  expect(fetchEditorialRetryStatus).not.toHaveBeenCalled();
  expect(buttonWith(retryTitle)).toBeUndefined();
  await mount(indexPage);
  expect(fetchEditorialRetryStatus).toHaveBeenCalledWith('resource', 'sources', expect.any(AbortSignal));
  expect(buttonWith(retryTitle)).toBeUndefined();
  expect(buttonWith(previewTitle)).toBeUndefined();
});

it('opens controls from the managed index with no second hierarchy and resumes only pending comparisons', async () => {
  fixture.llmWiki = true;
  const refresh = vi.fn();
  const markdown = '## Organització\n\n- [[Idees principals]]\n  - [[Exemple]]';
  vi.mocked(fetchEditorialIndexContext).mockResolvedValueOnce(indexContext);
  vi.mocked(fetchEditorialRetryStatus)
    .mockResolvedValueOnce(idle).mockResolvedValueOnce(running).mockResolvedValue(done);
  vi.mocked(retryEditorialSelection).mockResolvedValueOnce(running);
  vi.mocked(fetchEditorialPreview).mockResolvedValueOnce({
    published: 1, groups: [], keep: [], excluded: [], pending_passages: [],
  });
  await mount({ ...indexPage, onRefreshNotes: refresh, initialContent: markdown });
  expect(innerProps?.initialContent).toBe(markdown);
  expect(fetchEditorialIndexContext).toHaveBeenCalledWith('managed-index', expect.any(AbortSignal));
  expect(buttonWith(retryTitle)).toBeDefined();
  expect(buttonWith(previewTitle)).toBeDefined();
  expect(container.querySelector('[aria-label="llm_wiki.editorial_selection_title"]')).toBeNull();
  expect(fetchEditorialPreview).not.toHaveBeenCalled();
  await act(async () => { buttonWith(previewTitle)?.click(); await Promise.resolve(); });
  expect(fetchEditorialPreview).toHaveBeenCalledWith('resource', 'sources');
  await act(async () => { buttonWith(retryTitle)?.click(); await Promise.resolve(); });
  expect(retryEditorialSelection).toHaveBeenCalledWith('resource', 'sources');
  await advance(2600);
  expect(refresh).toHaveBeenCalledTimes(1);
  expect(container.textContent).toContain('llm_wiki.editorial_retry_refresh_index');
  expect(buttonWith(retryTitle)).toBeUndefined();
  expect(buttonWith(previewTitle)).toBeUndefined();
});

it('does not make the index context request for a reader or when the plugin is disabled', async () => {
  await mount(indexPage);
  expect(fetchEditorialIndexContext).not.toHaveBeenCalled();
  fixture.llmWiki = true;
  fixture.role = 'viewer';
  await mount(indexPage);
  expect(fetchEditorialIndexContext).not.toHaveBeenCalled();
});

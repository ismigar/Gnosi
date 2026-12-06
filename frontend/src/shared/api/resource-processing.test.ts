import { resetApiTestStorage } from '../../../tests/api-request';
import { afterEach, describe, expect, it, vi } from 'vitest';

import {
  estimateResourceProcessing,
  fetchResourceProcessingStatus,
  findResumableResourceProcessing,
  publishSavedResourceProcessing,
  startResourceProcessing,
} from './resource-processing';


afterEach(() => {
  resetApiTestStorage();
  vi.unstubAllGlobals();
});


describe('resource processing API', () => {
  it('starts a durable Brain ingest with the typed request body', async () => {
    const job = {
      job_id: 'job-1',
      phase: 'reading',
      progress: 0,
      resource_id: 'resource-1',
      running: true,
      source_table_id: 'resources',
    };
    const started = {
      item_id: 'resource-1',
      job,
      job_id: 'job-1',
      resource_id: 'resource-1',
      source_table_id: 'resources',
      status: 'started',
    };
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      Response.json(started),
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      startResourceProcessing({
        force: true,
        resource_id: 'resource-1',
        source_table_id: 'resources',
      }),
    ).resolves.toEqual(started);

    const [input] = fetchMock.mock.calls[0] || [];
    if (!(input instanceof Request)) throw new Error('Expected a Request');
    expect(input.method).toBe('POST');
    await expect(input.json()).resolves.toEqual({
      force: true,
      resource_id: 'resource-1',
      source_table_id: 'resources',
    });
  });

  it('fetches a read-only preflight through its separate endpoint', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(Response.json({ estimate_id: 'preflight' }));
    vi.stubGlobal('fetch', fetchMock);
    await estimateResourceProcessing({ resource_id: 'book', batch_size: 4 });
    const [request] = fetchMock.mock.calls[0] || [];
    if (!(request instanceof Request)) throw new Error('Expected a Request');
    expect(new URL(request.url).pathname).toBe('/api/vault/llm-wiki/estimate');
    expect(request.method).toBe('POST');
    expect(await request.json()).toEqual({ resource_id: 'book', batch_size: 4 });
  });

  it('polls one encoded job with its optional source table', async () => {
    const job = {
      created: ['Atomic note'],
      phase: 'done',
      progress: 100,
      resource_id: 'resource/1',
      running: false,
      updated: [],
    };
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      Response.json(job),
    );
    vi.stubGlobal('fetch', fetchMock);

    await expect(
      fetchResourceProcessingStatus('resource/1', 'resources'),
    ).resolves.toEqual(job);

    const [input] = fetchMock.mock.calls[0] || [];
    if (!(input instanceof Request)) throw new Error('Expected a Request');
    const url = new URL(input.url);
    expect(url.pathname).toBe('/api/vault/llm-wiki/status/resource%2F1');
    expect(url.searchParams.get('source_table_id')).toBe('resources');
  });

  it('finds a completed warning publication for later review but not an ordinary completion', async () => {
    const ordinary = { phase: 'done', running: false, resource_id: 'book' };
    const published = { ...ordinary, published_with_warnings: true, pending_notes: 4, omitted_notes: 2 };
    const fetchMock = vi.fn<typeof fetch>();
    fetchMock.mockResolvedValueOnce(Response.json(ordinary)).mockResolvedValueOnce(Response.json(published));
    vi.stubGlobal('fetch', fetchMock);
    await expect(findResumableResourceProcessing('book')).resolves.toBeNull();
    await expect(findResumableResourceProcessing('book')).resolves.toEqual(published);
  });

  it('posts an offline publish-saved request to its dedicated endpoint', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(
      Response.json({ status: 'started', item_id: 'book', resource_id: 'book', job_id: 'job-2', job: { phase: 'writing', progress: 80, resource_id: 'book', running: true } }),
    );
    vi.stubGlobal('fetch', fetchMock);
    await publishSavedResourceProcessing({ resource_id: 'book', source_table_id: 'resources' });
    const [request] = fetchMock.mock.calls[0] || [];
    if (!(request instanceof Request)) throw new Error('Expected a Request');
    expect(new URL(request.url).pathname).toBe('/api/vault/llm-wiki/publish-saved');
    expect(request.method).toBe('POST');
    expect(await request.json()).toEqual({ resource_id: 'book', source_table_id: 'resources' });
  });

  it('passes the requested warning opt-in only on the saved-publication endpoint', async () => {
    const fetchMock = vi.fn<typeof fetch>().mockResolvedValue(Response.json({ status: 'started' }));
    vi.stubGlobal('fetch', fetchMock);
    const input = { resource_id: 'book', source_table_id: 'resources', allow_unverified: true, review_checkpoint_job_id: 'partial-1' };
    await publishSavedResourceProcessing(input);
    const [request] = fetchMock.mock.calls[0] || [];
    if (!(request instanceof Request)) throw new Error('Expected a Request');
    expect(new URL(request.url).pathname).toBe('/api/vault/llm-wiki/publish-saved');
    expect(await request.json()).toEqual(input);
  });
});

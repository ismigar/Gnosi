import type { components } from '../../generated/openapi';
import { apiClient } from './client';
import { unwrapApiResult } from './errors';


type GeneratedResourceProcessingInput =
  components['schemas']['LlmWikiProcessRequest'];
export type ReadingGranularity = NonNullable<GeneratedResourceProcessingInput['granularity']>;
export type ResourceProcessingInput = Partial<GeneratedResourceProcessingInput>;
export type ResourceProcessingJob =
  components['schemas']['LlmWikiJobResponse'];
export type ResourceProcessingStart =
  components['schemas']['LlmWikiProcessStartResponse'];


export async function startResourceProcessing(
  input: ResourceProcessingInput,
  signal?: AbortSignal,
): Promise<ResourceProcessingStart> {
  return unwrapApiResult<ResourceProcessingStart, unknown>(
    await apiClient.POST('/api/vault/llm-wiki/process', {
      body: input as GeneratedResourceProcessingInput,
      signal,
    }),
  );
}


export async function fetchResourceProcessingStatus(
  itemId: string,
  sourceTableId = '',
  signal?: AbortSignal,
): Promise<ResourceProcessingJob> {
  return unwrapApiResult<ResourceProcessingJob, unknown>(
    await apiClient.GET('/api/vault/llm-wiki/status/{item_id}', {
      params: {
        path: { item_id: itemId },
        query: sourceTableId
          ? { source_table_id: sourceTableId }
          : {},
      },
      signal,
    }),
  );
}

export type ResourceProcessingEstimate = components['schemas']['LlmWikiEstimateResponse'];
export type ResourceProcessingPublishSavedInput = Partial<components['schemas']['LlmWikiPublishSavedRequest']>;
export type ResourceProcessingBudget = components['schemas']['LlmWikiBudgetResponse'];
export type ResourceProcessingBudgetExtendInput = Partial<components['schemas']['LlmWikiBudgetExtendRequest']> & {
  readonly additional_usd: number;
  readonly operation_id: string;
};
export async function findResumableResourceProcessing(itemId: string, sourceTableId = '', signal?: AbortSignal): Promise<ResourceProcessingJob | null> {
  const job = await fetchResourceProcessingStatus(itemId, sourceTableId, signal);
  const needsReview = job.phase === 'done' && job.published_with_warnings === true;
  return job.phase !== 'idle' && (job.running || job.phase === 'error' || job.phase === 'partial' || needsReview) ? job : null;
}
export async function estimateResourceProcessing(input: ResourceProcessingInput, signal?: AbortSignal): Promise<ResourceProcessingEstimate> {
  return unwrapApiResult<ResourceProcessingEstimate, unknown>(await apiClient.POST('/api/vault/llm-wiki/estimate', {
    body: input as GeneratedResourceProcessingInput, signal,
  }));
}
export async function publishSavedResourceProcessing(
  input: ResourceProcessingPublishSavedInput,
  signal?: AbortSignal,
): Promise<ResourceProcessingStart> {
  return unwrapApiResult<ResourceProcessingStart, unknown>(
    await apiClient.POST('/api/vault/llm-wiki/publish-saved', {
      body: input as components['schemas']['LlmWikiPublishSavedRequest'],
      signal,
    }),
  );
}

export async function extendResourceProcessingBudget(
  input: ResourceProcessingBudgetExtendInput,
  signal?: AbortSignal,
): Promise<ResourceProcessingBudget> {
  return unwrapApiResult<ResourceProcessingBudget, unknown>(
    await apiClient.POST('/api/vault/llm-wiki/budget/extend', {
      body: input as components['schemas']['LlmWikiBudgetExtendRequest'],
      signal,
    }),
  );
}

export type EditorialPreview = components['schemas']['LlmWikiEditorialPreview'];
export type EditorialPreviewNote = components['schemas']['EditorialNotePreview'];

export async function fetchEditorialPreview(itemId: string, sourceTableId: string, signal?: AbortSignal): Promise<EditorialPreview> {
  return unwrapApiResult<EditorialPreview, unknown>(
    await apiClient.GET('/api/vault/llm-wiki/editorial-preview/{item_id}', {
      params: { path: { item_id: itemId }, query: { source_table_id: sourceTableId } },
      signal,
    }),
  );
}

export type EditorialSelectionRow = components['schemas']['EditorialSelectionRow'];

export async function fetchEditorialSelection(
  resource: string, sourceTableId: string, signal?: AbortSignal,
): Promise<EditorialSelectionRow[]> {
  return unwrapApiResult<EditorialSelectionRow[], unknown>(
    await apiClient.GET('/api/vault/llm-wiki/editorial-selection/{item_id}', {
      params: { path: { item_id: resource }, query: { source_table_id: sourceTableId } }, signal,
    }),
  );
}

export type EditorialIndexContext = components['schemas']['EditorialIndexContext'];

export async function fetchEditorialIndexContext(
  itemId: string, signal?: AbortSignal,
): Promise<EditorialIndexContext> {
  return unwrapApiResult<EditorialIndexContext, unknown>(
    await apiClient.GET('/api/vault/llm-wiki/editorial-index-context/{item_id}', {
      params: { path: { item_id: itemId } }, signal,
    }),
  );
}

export type EditorialRetryStatus = components['schemas']['EditorialRetryStatus'];

export async function fetchEditorialRetryStatus(resource: string, sourceTableId: string, signal?: AbortSignal) {
  return unwrapApiResult<EditorialRetryStatus, unknown>(
    await apiClient.GET('/api/vault/llm-wiki/editorial-retry/{item_id}', {
      params: { path: { item_id: resource }, query: { source_table_id: sourceTableId } }, signal,
    }),
  );
}

export async function retryEditorialSelection(resource: string, sourceTableId: string) {
  return unwrapApiResult<EditorialRetryStatus, unknown>(
    await apiClient.POST('/api/vault/llm-wiki/editorial-retry/{item_id}', {
      params: { path: { item_id: resource }, query: { source_table_id: sourceTableId } },
    }),
  );
}

import type { components } from '../../generated/openapi';
import { apiClient } from './client';
import { unwrapApiResult } from './errors';

export type ReadingQueue = components['schemas']['ReadingQueueResponse'];
type GeneratedCommand = components['schemas']['ReadingQueueCommand'];
export type QueueCommand = Partial<GeneratedCommand> & Pick<GeneratedCommand, 'action'>;

export async function fetchReadingQueue(signal: AbortSignal): Promise<ReadingQueue> {
    return unwrapApiResult<ReadingQueue, unknown>(
        await apiClient.GET('/api/vault/llm-wiki/queue', { signal }),
    );
}

export async function changeReadingQueue(body: QueueCommand, signal: AbortSignal): Promise<ReadingQueue> {
    return unwrapApiResult<ReadingQueue, unknown>(
        await apiClient.POST('/api/vault/llm-wiki/queue', { body: { item_id: '', source_table_id: '', ...body }, signal }),
    );
}

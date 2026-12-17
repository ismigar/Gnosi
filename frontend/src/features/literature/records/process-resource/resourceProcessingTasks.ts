import { emitAppEvent } from '../../../../shared/platform/app-events';
import { useSyncExternalStore } from 'react';
import type { TFunction } from 'i18next';
import { fetchResourceProcessingStatus, findResumableResourceProcessing, publishSavedResourceProcessing, startResourceProcessing, type ReadingGranularity, type ResourceProcessingJob } from '../../../../shared/api/resource-processing';
import { getActiveVaultId } from '../../../../shared/api/vault-context';
import { defineStorageKey, readStorage, stringStorageCodec, writeStorage } from '../../../../shared/platform/browser-storage';
import { toast } from '../../../../shared/notifications/toast';
import { resourceProcessingError } from '../../../../shared/notifications/resourceProcessingError';
import { countTouchedPages, getPollingIdentifier, getStartErrorMessage, getTerminalProcessState, POLL_INTERVAL_MS, type ProcessResourceState } from './processResourceModel';

export interface ResourceProcessingTask {
    readonly reprocess?: boolean;
    readonly deleteExistingNotes?: boolean;
    readonly budgetLimit?: number;
    readonly batchSize?: number;
    readonly granularity?: ReadingGranularity;
    readonly estimateId?: string;
    readonly id: string;
    readonly noteId: string;
    readonly sourceTableId?: string;
    readonly title?: string | null;
    readonly job: ResourceProcessingJob | null;
    readonly state: ProcessResourceState;
    readonly error: string;
    readonly background: boolean;
}

type TaskInput = Pick<ResourceProcessingTask, 'reprocess' | 'deleteExistingNotes' | 'noteId' | 'sourceTableId' | 'title' | 'budgetLimit' | 'batchSize' | 'granularity' | 'estimateId'> & {
    readonly background?: boolean;
} & (
    { readonly publishSaved?: 'reviewed' }
    | { readonly publishSaved: 'with-warnings'; readonly reviewCheckpointJobId: string }
);
interface Poller {
    timer?: ReturnType<typeof setInterval>;
    request?: AbortController;
}
let tasks: readonly ResourceProcessingTask[] = [];
const listeners = new Set<() => void>();
const pollers = new Map<string, Poller>();

export const processingTaskId = (noteId: string, sourceTableId?: string): string => JSON.stringify([sourceTableId ?? '', noteId]);
export const getResourceProcessingTasks = (): readonly ResourceProcessingTask[] => tasks;
export function subscribeResourceProcessingTasks(listener: () => void): () => void {
    listeners.add(listener);
    return () => { listeners.delete(listener); };
}
export function useResourceProcessingTasks(): readonly ResourceProcessingTask[] {
    return useSyncExternalStore(subscribeResourceProcessingTasks, getResourceProcessingTasks);
}
function publish(): void { listeners.forEach(listener => { listener(); }); }
function update(id: string, patch: Partial<ResourceProcessingTask>): void {
    tasks = tasks.map(task => task.id === id ? { ...task, ...patch } : task);
    publish();
}
function stop(id: string): void {
    const poller = pollers.get(id);
    if (poller?.timer) clearInterval(poller.timer);
    poller?.request?.abort();
    pollers.delete(id);
}
function dismissalKey(id: string) {
    return defineStorageKey(`gnosi-resource-processing-dismissed:${JSON.stringify([getActiveVaultId(), id])}`, stringStorageCodec);
}
function terminalJobToken(job: ResourceProcessingJob | null): string | undefined {
    return job?.job_id && getTerminalProcessState(job) ? JSON.stringify([job.job_id, job.phase]) : undefined;
}
function isDismissedResult(id: string, job: ResourceProcessingJob | null): boolean {
    const token = terminalJobToken(job);
    return token !== undefined && readStorage(dismissalKey(id)) === token;
}
export function setResourceProcessingBackground(id: string, background: boolean): void {
    const task = tasks.find(item => item.id === id);
    if (!task || (background && task.state !== 'running' && isDismissedResult(id, task.job))) return;
    if (task.background !== background) update(id, { background });
}
export function dismissResourceProcessingTask(id: string, acknowledgeResult = false): void {
    const task = tasks.find(item => item.id === id);
    if (task?.state === 'running') { setResourceProcessingBackground(id, true); return; }
    const token = task && acknowledgeResult ? terminalJobToken(task.job) : undefined;
    if (token) writeStorage(dismissalKey(id), token);
    stop(id);
    tasks = tasks.filter(item => item.id !== id);
    publish();
}
export function forgetWaitingTask(noteId: string, tableId: string): void {
    const task = tasks.find(candidate => candidate.noteId === noteId
        && (candidate.sourceTableId ?? candidate.job?.source_table_id) === tableId);
    if (task?.job?.phase !== 'queued') return;
    stop(task.id);
    tasks = tasks.filter(candidate => candidate.id !== task.id);
    publish();
}
export function resetResourceProcessingTasks(): void {
    for (const id of pollers.keys()) stop(id);
    tasks = [];
    publish();
}

function applyJob(id: string, job: ResourceProcessingJob, t: TFunction): boolean {
    const unavailable = job.phase === 'idle';
    const state = unavailable ? 'error' : getTerminalProcessState(job) ?? 'running';
    const error = unavailable
        ? t('llm_wiki.job_unavailable', { defaultValue: 'The processing status is unavailable. Retry to resume saved progress.' })
        : state === 'error' ? resourceProcessingError(job.error, t) : '';
    // Retain the last known job identity when the server no longer has its status.
    update(id, { ...(unavailable ? {} : { job }), state, error });
    if (state === 'running') return false;
    stop(id);
    if (state === 'done') emitAppEvent('resource-annotations-updated');
    if (state === 'done' && job.published_with_warnings === true) {
        toast(t('llm_wiki.published_with_warnings_title', { defaultValue: 'Published with warnings' }));
    } else if (state === 'done' && job.warnings?.length) toast(t('llm_wiki.done_with_warnings', { defaultValue: 'Saved with observations to review' }));
    else if (state === 'done') toast.success(t('llm_wiki.done_toast', { count: countTouchedPages(job), defaultValue: '{{count}} Brain pages updated' }));
    else toast.error(error);
    return true;
}

function watch(id: string, identifier: string, sourceTableId: string | undefined, t: TFunction, poller: Poller, immediately = true): void {
    const poll = async (): Promise<void> => {
        if (pollers.get(id) !== poller || poller.request) return;
        const request = new AbortController();
        poller.request = request;
        try {
            const job = await fetchResourceProcessingStatus(identifier, sourceTableId ?? '', request.signal);
            if (!request.signal.aborted && pollers.get(id) === poller) applyJob(id, job, t);
        } catch { /* A connection failure does not cancel a durable job. */ }
        finally { if (poller.request === request) poller.request = undefined; }
    };
    poller.timer = setInterval(() => { void poll(); }, POLL_INTERVAL_MS);
    if (immediately) void poll();
}

export async function discoverResourceProcessingTask(input: TaskInput, t: TFunction, signal: AbortSignal): Promise<void> {
    const id = processingTaskId(input.noteId, input.sourceTableId);
    if (tasks.some(task => task.id === id && task.state === 'running')) return;
    const job = await findResumableResourceProcessing(input.noteId, input.sourceTableId, signal);
    if (!job || signal.aborted || tasks.some(task => task.id === id && task.state === 'running')) return;
    restoreResourceProcessingTask(input, job, t);
}

export function restoreResourceProcessingTask(input: TaskInput, job: ResourceProcessingJob, t: TFunction): void {
    const id = processingTaskId(input.noteId, input.sourceTableId);
    const state = job.running ? 'running' : getTerminalProcessState(job);
    if (!state || (state === 'done' && job.published_with_warnings !== true) || (input.reprocess && state !== 'running')
        || tasks.some(task => task.id === id && task.state === 'running')) return;
    const dismissed = state !== 'running' && isDismissedResult(id, job);
    // Opening a resource may recover the same durable result after the user
    // closed its notification. Still expose that result in the explicit dialog.
    if (dismissed && input.background) return;
    stop(id);
    const previous = tasks.find(task => task.id === id);
    tasks = [...tasks.filter(task => task.id !== id), { ...input, id, job, state,
        error: state === 'error' ? resourceProcessingError(job.error, t) : '', background: !dismissed && (input.background ?? previous?.background ?? false) }];
    publish();
    if (state === 'running') {
        const poller: Poller = {};
        pollers.set(id, poller);
        watch(id, job.phase === 'queued' ? input.noteId : job.job_id || input.noteId, input.sourceTableId, t, poller, false);
    }
}

export async function startResourceProcessingTask(input: TaskInput, force: boolean, t: TFunction): Promise<void> {
    const id = processingTaskId(input.noteId, input.sourceTableId);
    const previous = tasks.find(task => task.id === id);
    if (previous?.state === 'running') return;
    stop(id);
    // The store owns pending starts and polling so closing or navigating cannot lose them.
    const poller: Poller = {};
    pollers.set(id, poller);
    const task: ResourceProcessingTask = { ...input, id, job: previous?.job ?? null, state: 'running', error: '', background: previous?.background ?? false };
    tasks = [...tasks.filter(item => item.id !== id), task];
    publish();
    const current = (): boolean => pollers.get(id) === poller;
    try {
        const response = input.publishSaved
            ? await publishSavedResourceProcessing({
                resource_id: input.noteId,
                source_table_id: input.sourceTableId,
                ...(input.publishSaved === 'with-warnings'
                    ? { allow_unverified: true, review_checkpoint_job_id: input.reviewCheckpointJobId } : {}),
            })
            : await startResourceProcessing({ force: force && (!previous || input.reprocess === true), resource_id: input.noteId, source_table_id: input.sourceTableId,
                ...(input.budgetLimit !== undefined ? { max_cost_usd: input.budgetLimit } : {}),
                ...(input.batchSize !== undefined ? { batch_size: input.batchSize } : {}),
                ...(input.granularity !== undefined ? { granularity: input.granularity } : {}),
                ...(input.estimateId ? { estimate_id: input.estimateId } : {}),
                ...(input.deleteExistingNotes ? { delete_existing_notes: true } : {}) });
        if (!current()) return;
        if (applyJob(id, response.job, t)) return;
        const identifier = getPollingIdentifier(response, input.noteId);
        watch(id, identifier, input.sourceTableId, t, poller);
    } catch (error: unknown) {
        if (!current()) return;
        stop(id);
        const message = resourceProcessingError(getStartErrorMessage(error,
            t('llm_wiki.error_no_brain_table', { defaultValue: 'No Brain table is configured. Create one in Settings → Plugins → LLM Wiki.' }),
            t('llm_wiki.error_generic', { defaultValue: 'Error processing the resource' })), t);
        update(id, { state: 'error', error: message });
        toast.error(message);
    }
}

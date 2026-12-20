import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react';
import { estimateResourceProcessing, extendResourceProcessingBudget, type ReadingGranularity, type ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';
import { getActiveVaultId } from '../../../../shared/api/vault-context';
import { defineStorageKey, readStorage, removeStorage, stringStorageCodec, writeStorage } from '../../../../shared/platform/browser-storage';
import { useTranslation } from 'react-i18next';
import type { ProcessResourceModalProps } from './processResourceModel';
import { discoverResourceProcessingTask, dismissResourceProcessingTask, getResourceProcessingTasks, processingTaskId, setResourceProcessingBackground, startResourceProcessingTask, subscribeResourceProcessingTasks, useResourceProcessingTasks } from './resourceProcessingTasks';
import { DEFAULT_SPENDING_LIMIT_USD, POLL_INTERVAL_MS, forecastPause, getEstimateErrorMessage, remainingBookBudget } from './processResourceModel';

function useEstimateKey(inputs: string) {
    return useMemo(() => Symbol(inputs), [inputs]);
}

export function useProcessResourceController({ force = false, isOpen, noteId, onClose, onContinueInBackground, onJobUpdate, onProcessed, sourceTableId, title, keepBackground = false }: ProcessResourceModalProps & { readonly keepBackground?: boolean }) {
    const { t } = useTranslation();
    const id = processingTaskId(noteId, sourceTableId);
    const [freshTarget, setFreshTarget] = useState<{ readonly id: string; readonly deleteExistingNotes: boolean } | null>(null);
    const reprocess = freshTarget?.id === id;
    const deleteExistingNotes = reprocess && freshTarget.deleteExistingNotes;
    const processingForce = force || reprocess;
    const tasks = useResourceProcessingTasks();
    const task = tasks.find(item => item.id === id);
    const [budgetLimit, setBudgetState] = useState<number>(DEFAULT_SPENDING_LIMIT_USD);
    const budgetEditedFor = useRef<string | null>(null);
    const setBudgetLimit = (value: number): void => { budgetEditedFor.current = id; setBudgetState(value); };
    const [selectedSize, setBatchSize] = useState(4);
    const [selectedDepth, setGranularity] = useState<ReadingGranularity>('balanced');
    const pausedJob = !reprocess && task?.job?.error === 'reading_budget_forecast_exceeded' ? task.job : null;
    const depth = pausedJob?.granularity;
    const granularity = depth === 'essential' || depth === 'balanced' || depth === 'exhaustive' ? depth : selectedDepth;
    const batchSize = typeof pausedJob?.batch_size === 'number' ? pausedJob.batch_size : selectedSize;
    const [estimateNonce, setEstimateNonce] = useState(0);
    const pendingExtension = useRef<{ key: string; operationId: string } | null>(null);
    const extensionBusy = useRef(false);
    const [extendingBudget, setExtendingBudget] = useState(false);
    const [extendBudgetError, setExtendBudgetError] = useState('');
    const hasTask = Boolean(task);
    const taskState = task?.state;
    const statusKey = useMemo(() => Symbol(JSON.stringify([isOpen, id])), [isOpen, id]);
    const [statusChecked, setStatusChecked] = useState<symbol | null>(null);
    const isPublishedWithWarnings = (taskState === 'done' || taskState === 'error') && task?.job?.published_with_warnings === true;
    const resumePublished = !reprocess && isPublishedWithWarnings;
    const checkingStatus = isOpen && !hasTask && statusChecked !== statusKey;
    useEffect(() => {
        if (!isOpen || taskState === 'running') return;
        const request = new AbortController();
        let pending = false;
        const active = (): boolean => !request.signal.aborted;
        const discover = async (): Promise<void> => {
            if (pending || !active()) return;
            pending = true;
            try { await discoverResourceProcessingTask({ noteId, sourceTableId, title, reprocess }, t, request.signal); }
            catch { /* Retry discovery while the dialog remains open. */ }
            finally {
                pending = false;
                if (active()) setStatusChecked(statusKey);
            }
        };
        void discover();
        if (hasTask) return () => { request.abort(); };
        const timer = setInterval(() => { void discover(); }, POLL_INTERVAL_MS);
        return () => { request.abort(); clearInterval(timer); };
    }, [isOpen, taskState, hasTask, noteId, sourceTableId, title, reprocess, t, statusKey]);
    const needsEstimate = isOpen && !checkingStatus && (!task || task.state === 'error' || isPublishedWithWarnings);
    const estimateInputs = JSON.stringify([isOpen, noteId, sourceTableId, processingForce, reprocess, batchSize, granularity, hasTask, taskState, estimateNonce]);
    const estimateKey = useEstimateKey(estimateInputs);
    const [preflight, setPreflight] = useState<{ key: symbol; result: ResourceProcessingEstimate | null; error: string } | null>(null);
    const estimate = preflight?.key === estimateKey ? preflight.result : null;
    const estimateError = preflight?.key === estimateKey ? preflight.error : '';
    useEffect(() => {
        if (!needsEstimate) return;
        const request = new AbortController();
        void estimateResourceProcessing({ resource_id: noteId, source_table_id: sourceTableId,
            force: reprocess || (force && !hasTask), batch_size: batchSize, granularity }, request.signal).then(result => {
            if (!request.signal.aborted) {
                setPreflight({ key: estimateKey, result, error: '' });
                if (budgetEditedFor.current !== id) setBudgetState(result.budget?.limit_usd ?? DEFAULT_SPENDING_LIMIT_USD);
            }
        }).catch((error: unknown) => {
            if (!request.signal.aborted) setPreflight({ key: estimateKey, result: null, error: getEstimateErrorMessage(error, t) });
        });
        return () => { request.abort(); };
    }, [needsEstimate, noteId, sourceTableId, id, force, reprocess, batchSize, granularity, hasTask, estimateKey, t]);
    const reusablePublished = !resumePublished || ((estimate?.saved_chunks ?? 0) > 0 && estimate?.remaining_chunks === 0);
    const pause = forecastPause(pausedJob, estimate);
    const canStart = (!pausedJob || pause?.gap === 0) && reusablePublished && !checkingStatus && taskState !== 'running' && Boolean(estimate?.priced) && !(estimate?.incompatible_saved_chunks ?? 0) && Number.isFinite(budgetLimit) && budgetLimit > 0 && remainingBookBudget(estimate, budgetLimit) > 0;
    const canPublishSaved = !resumePublished && !checkingStatus && taskState !== 'running' && !reprocess && !(estimate?.incompatible_saved_chunks ?? 0) && Boolean(estimate?.can_publish_saved_review);
    const reviewCheckpointJobId = estimate?.review_checkpoint_job_id;
    const canPublishWithWarnings = !resumePublished && !checkingStatus && taskState !== 'running' && !processingForce && !canPublishSaved
        && !(estimate?.incompatible_saved_chunks ?? 0) && estimate?.can_publish_with_warnings === true
        && Boolean(reviewCheckpointJobId?.trim());
    const reportJob = useEffectEvent((job: NonNullable<typeof task>['job']) => { if (job) onJobUpdate?.(job); });
    const reportDone = useEffectEvent(() => { onProcessed?.(); });
    useEffect(() => {
        if (!keepBackground) setResourceProcessingBackground(id, !isOpen);
        let previousJob = getResourceProcessingTasks().find(item => item.id === id)?.job;
        let previousState = getResourceProcessingTasks().find(item => item.id === id)?.state;
        const unsubscribe = subscribeResourceProcessingTasks(() => {
            const next = getResourceProcessingTasks().find(item => item.id === id);
            if (next?.job && next.job !== previousJob) { previousJob = next.job; reportJob(next.job); }
            if (next?.state === 'done' && previousState === 'running') reportDone();
            previousState = next?.state;
        });
        return () => { unsubscribe(); if (!keepBackground) setResourceProcessingBackground(id, true); };
    }, [id, isOpen, keepBackground]);
    const dismiss = (): void => {
        setFreshTarget(null);
        if (task?.state === 'running' && task.job?.job_id) onContinueInBackground?.(task.job);
        dismissResourceProcessingTask(id);
        onClose();
    };
    return {
        dismiss,
        reprocess: (options?: { readonly deleteExistingNotes?: boolean }) => {
            if (task?.state !== 'running') setFreshTarget({ id, deleteExistingNotes: Boolean(options?.deleteExistingNotes) });
        },
        force: !resumePublished && processingForce,
        fresh: reprocess,
        deleteExistingNotes,
        error: task?.error ?? '',
        job: task?.job ?? null,
        estimate, estimateError, budgetLimit, setBudgetLimit, batchSize, setBatchSize, granularity, setGranularity, canStart, canPublishSaved, canPublishWithWarnings,
        publishSaved: () => {
            if (!canPublishSaved) return Promise.resolve();
            setFreshTarget(null);
            return startResourceProcessingTask({ noteId, sourceTableId, title, publishSaved: 'reviewed' }, false, t);
        },
        publishWithWarnings: () => {
            if (!canPublishWithWarnings || !reviewCheckpointJobId) return Promise.resolve();
            setFreshTarget(null);
            return startResourceProcessingTask({
                noteId, sourceTableId, title, publishSaved: 'with-warnings', reviewCheckpointJobId,
            }, false, t);
        },
        extendingBudget, extendBudgetError,
        extendBudget: async (additionalUsd: number): Promise<void> => {
            if (!Number.isFinite(additionalUsd) || additionalUsd <= 0 || extensionBusy.current) return;
            extensionBusy.current = true;
            const name = `gnosi-reading-extension:${JSON.stringify([getActiveVaultId(), id, additionalUsd])}`;
            const key = defineStorageKey(name, stringStorageCodec, 'session');
            const previous = pendingExtension.current;
            const operationId = readStorage(key) ?? (previous?.key === name ? previous.operationId : crypto.randomUUID());
            pendingExtension.current = { key: name, operationId };
            writeStorage(key, operationId);
            setExtendingBudget(true);
            setExtendBudgetError('');
            try {
                const updated = await extendResourceProcessingBudget({
                    resource_id: noteId,
                    source_table_id: sourceTableId,
                    additional_usd: additionalUsd,
                    operation_id: operationId,
                });
                removeStorage(key);
                pendingExtension.current = null;
                budgetEditedFor.current = null;
                setBudgetState(updated.authorized_limit_usd ?? updated.limit_usd);
                setEstimateNonce(n => n + 1);
                if (pause && estimate && updated.id === pause.budget.id && updated.limit_usd + 1e-12 >= pause.total
                    && updated.remaining_usd + 1e-12 >= pause.total - updated.spent_usd - updated.reserved_usd
                    && getResourceProcessingTasks().find(item => item.id === id)?.job?.job_id === pausedJob?.job_id) {
                    await startResourceProcessingTask({ noteId, sourceTableId, title, budgetLimit: updated.limit_usd,
                        batchSize, granularity, estimateId: estimate.estimate_id }, false, t);
                }
            } catch {
                setExtendBudgetError(t('llm_wiki.budget_extend_failed', 'Could not extend the spending limit for this book.'));
            } finally {
                extensionBusy.current = false;
                setExtendingBudget(false);
            }
        },
        start: () => {
            if (!canStart) return Promise.resolve();
            setFreshTarget(null);
            return startResourceProcessingTask({ noteId, sourceTableId, title, reprocess: !resumePublished && reprocess,
                deleteExistingNotes: !resumePublished && deleteExistingNotes,
                budgetLimit: pause?.budget.limit_usd ?? budgetLimit, batchSize, granularity, estimateId: estimate?.estimate_id }, !resumePublished && processingForce, t);
        },
        state: task?.state ?? 'confirm',
    };
}

import { readingNeedsManualReview } from '../../../../shared/notifications/resourceProcessingError';
import { ResourceEditorialPreview } from './ResourceEditorialPreview';
import { ForecastPause } from './ForecastPause';
import { ReadingProgressDetails } from './ReadingProgressDetails';
import { BusySpinner, ProgressBar } from '../../../../shared/ui/loading/ActivityIndicator';
import { ModalPortal } from '../../../../shared/ui/ModalPortal';
import { useState, type RefObject } from 'react';
import { ConfirmModal } from '../../../../shared/ui/dialogs/ConfirmModal';
import { QueuePreflight } from './ReadingQueuePanel';
import { ProcessResourcePreflight } from './ProcessResourcePreflight';
import { ProcessResourceResult } from './ProcessResourceResult';
import { AlertTriangle, BrainCircuit, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { createPanePortal } from '../../../../shared/ui/createPanePortal';

import type { ReadingGranularity, ResourceProcessingJob, ResourceProcessingEstimate } from '../../../../shared/api/resource-processing';
import {
    countTouchedPages,
    getProcessPhase,
    getProgressPercent,
    isProviderRateLimit,
    forecastPause, remainingBookBudget,
    type ProcessResourceState,
} from './processResourceModel';


interface ProcessResourceModalViewProps {
    readonly estimate: ResourceProcessingEstimate | null;
    readonly estimateError: string;
    readonly budgetLimit: number;
    readonly onBudgetLimit: (value: number) => void;
    readonly granularity: ReadingGranularity;
    readonly onGranularity: (value: ReadingGranularity) => void;
    readonly extendingBudget?: boolean;
    readonly extendBudgetError?: string;
    readonly onExtendBudget?: (additionalUsd: number) => void;
    readonly canStart: boolean;
    readonly canPublishSaved?: boolean;
    readonly onPublishSaved?: () => void;
    readonly canPublishWithWarnings?: boolean;
    readonly onPublishWithWarnings?: () => Promise<void>;
    readonly fresh: boolean;
    readonly deleteExistingNotes?: boolean;
    readonly onReprocess: (options?: { readonly deleteExistingNotes?: boolean }) => void;
    readonly error: string;
    readonly force: boolean;
    readonly job: ResourceProcessingJob | null;
    readonly modalRef: RefObject<HTMLDivElement | null>;
    readonly onCancel: () => void;
    readonly onDismiss: () => void;
    readonly onStart: () => void;
    readonly state: ProcessResourceState;
    readonly title?: string | null;
}


function isReadingWarningNotice(job: ResourceProcessingJob | null): boolean {
    return job?.reading_stop_reason === 'review_output_limit'
        || readingNeedsManualReview(job?.error)
        || Boolean(job?.error?.startsWith('reading_passages_pending:'))
        || job?.error === 'reading_budget_exhausted'
        || job?.error === 'reading_budget_pending_cost'
        || job?.error === 'reading_budget_forecast_exceeded';
}

const NOTICE_STYLES = {
    warning: {
        box: 'flex items-start gap-3 rounded-lg border border-amber-500/40 bg-amber-500/5 p-3',
        icon: 'text-amber-600 dark:text-amber-400 shrink-0 mt-0.5',
        text: 'text-xs text-amber-700 dark:text-amber-300 min-w-0 flex-1 [overflow-wrap:anywhere]',
    },
    error: {
        box: 'flex items-start gap-3 rounded-lg border border-red-500/30 bg-red-500/5 p-3',
        icon: 'text-red-500 shrink-0 mt-0.5',
        text: 'text-xs text-red-500 min-w-0 flex-1 [overflow-wrap:anywhere]',
    },
} as const;

function readBudgetWarning({
    job, error, estimate, estimateError, canStart, available, state, fresh, translateError,
}: Pick<ProcessResourceModalViewProps, 'job' | 'error' | 'estimate' | 'estimateError' | 'canStart' | 'state' | 'fresh'> & {
    available: number;
    translateError: (key: string) => string;
}) {
    const stopped = job?.budget;
    const previousBudgetWarning = (job?.error === 'reading_budget_exhausted' || job?.error === 'reading_budget_pending_cost')
        && error === translateError(job.error);
    const checkingBudget = previousBudgetWarning && !estimate && !estimateError;
    const budgetRestored = previousBudgetWarning && stopped && estimate?.budget && estimate.budget.id === stopped.id
        && canStart && estimate.priced && estimate.cost_usd !== null
        && Math.min(available, estimate.budget.remaining_usd) > stopped.remaining_usd
        && Math.min(available, estimate.budget.remaining_usd) >= estimate.cost_usd;
    const reservationPaused = state === 'error' && !fresh && previousBudgetWarning && !budgetRestored
        && Boolean(stopped?.id && estimate?.budget?.id === stopped.id);
    return { checkingBudget, budgetRestored, reservationPaused };
}

export function ProcessResourceModalView({
    estimate, estimateError, budgetLimit, onBudgetLimit,
    granularity, onGranularity,
    extendingBudget, extendBudgetError, onExtendBudget, canStart,
    canPublishSaved = false, onPublishSaved,
    canPublishWithWarnings = false, onPublishWithWarnings,
    fresh, deleteExistingNotes = false, onReprocess,
    error,
    force,
    job,
    modalRef,
    onCancel,
    onDismiss,
    onStart,
    state,
    title,
}: ProcessResourceModalViewProps) {
    const { t } = useTranslation();
    const translate = (
        key: string,
        defaultValue: string,
        values: Readonly<Record<string, string | number>> = {},
    ): string => t(`llm_wiki.${key}`, { defaultValue, ...values });
    const incompatible = (estimate?.incompatible_saved_chunks ?? 0) > 0;
    const pause = state === 'error' && !fresh ? forecastPause(job, estimate) : null;
    const available = remainingBookBudget(estimate, budgetLimit);
    const { checkingBudget, budgetRestored, reservationPaused } = readBudgetWarning({
        job, error, estimate, estimateError, canStart, available, state, fresh,
        translateError: key => t(`llm_wiki.${key}`),
    });
    const phase = getProcessPhase(job);
    const touched = countTouchedPages(job);
    const progress = getProgressPercent(job);
    const existingLinkedNotes = estimate?.existing_linked_notes ?? 0;
    const [justPublished, setJustPublished] = useState(false);
    const publishedWithWarnings = state === 'done' && job?.published_with_warnings === true;
    const showPublishedResume = publishedWithWarnings && !justPublished;
    const retryPublished = state === 'error' && job?.published_with_warnings === true && !fresh;
    const manualReview = !fresh && readingNeedsManualReview(job?.error);
    const restartRequired = incompatible && !retryPublished;
    const steps = estimate?.pending_review_steps;
    const resumeLabel = steps?.length === 1 && steps[0] === 'synthesis'
        ? translate('complete_synthesis', 'Complete the final synthesis')
        : steps?.length ? translate('complete_remaining', 'Complete only what remains')
            : translate('resume_published_review', 'Resume verification');
    const canStartFromScratch = !pause && !incompatible
        && !fresh
        && (
            ((state === 'confirm' || state === 'error')
                && ((estimate?.saved_chunks ?? 0) > 0
                    || existingLinkedNotes > 0
                    || (state === 'error' && !estimate && (job?.chunks_done ?? 0) > 0)))
            || showPublishedResume
        );
    const [warningConfirmation, setWarningConfirmation] = useState<ResourceProcessingEstimate | null>(null);
    const [startFromScratchConfirmOpen, setStartFromScratchConfirmOpen] = useState(false);
    const showPublishSavedAction = Boolean((state === 'confirm' || state === 'error') && !manualReview && !extendingBudget && canPublishSaved && onPublishSaved);
    const showWarningAction = Boolean((state === 'confirm' || state === 'error') && estimate
        && !manualReview && !extendingBudget && canPublishWithWarnings && !canPublishSaved && onPublishWithWarnings);
    const hasFollowupPrimaryAction = (showPublishedResume && !manualReview)
        || (state === 'error' && !pause?.gap && !manualReview);
    const warning = isReadingWarningNotice(job);
    const noticeStyle = warning ? NOTICE_STYLES.warning : NOTICE_STYLES.error;
    const failure = state === 'error' && (!pause || error !== t('llm_wiki.reading_budget_forecast_exceeded')) && !checkingBudget && !budgetRestored ? (
        <div role={warning ? 'status' : 'alert'} data-tone={warning ? 'warning' : 'error'} className={noticeStyle.box}>
            <AlertTriangle className={noticeStyle.icon} size={18} />
            <div className={noticeStyle.text}>
                {job?.reading_stop_reason === 'review_output_limit' ? translate(
                    'review_output_limit',
                    'The reviewer reached its response limit. Validated notes are saved. Resume to review the remaining notes.',
                ) : isProviderRateLimit(error) ? translate(
                    'error_rate_limit',
                    'The AI provider is limiting requests. Wait a few minutes or check your account limits, then retry.',
                ) : error}
                {job?.error && job.error !== error ? (
                    <details className="mt-2">
                        <summary>{translate('error_details', 'Technical details')}</summary>
                        <p className="mt-2 whitespace-pre-wrap">{job.error}</p>
                    </details>
                ) : null}
                {!fresh && !retryPublished && !manualReview && (job?.chunks_done ?? 0) > 0 ? (
                    <p className="mt-2">
                        {translate(
                            'resume_hint',
                            'Completed fragments are saved and will be reused if the source and processing instructions have not changed.',
                        )}
                    </p>
                ) : null}
            </div>
        </div>
    ) : null;
    const warningAction = translate('publish_with_warnings_action', 'Publish with warnings');

    return createPanePortal(
        <><ModalPortal><div
            aria-modal="true"
            aria-label={translate('modal_title', 'Process resource into the Brain')}
            className="fixed inset-0 bg-black/60 flex items-center justify-center z-[var(--z-modal)] p-4 font-sans backdrop-blur-sm"
            role="dialog"
        >
            <div
                ref={modalRef}
                className="bg-[var(--bg-primary)] rounded-xl shadow-2xl w-full max-w-lg max-h-[85vh] overflow-hidden flex flex-col border border-[var(--border-primary)]"
                onMouseDown={(event) => {
                    event.stopPropagation();
                }}
            >
                <div className="px-5 py-3 border-b border-[var(--border-primary)] flex justify-between items-center bg-[var(--bg-secondary)] shrink-0">
                    <h2 className="text-base font-bold text-[var(--text-primary)] flex items-center gap-2">
                        <BrainCircuit
                            className="text-[var(--gnosi-primary)]"
                            size={18}
                        />
                        {translate(
                            'modal_title',
                            'Process resource into the Brain',
                        )}
                    </h2>
                    <button
                        aria-label={pause ? translate('forecast_leave_paused', 'Leave paused') : t('common.close', 'Close')}
                        className="gnosi-close-btn"
                        onClick={onDismiss}
                    >
                        <X />
                    </button>
                </div>

                <div className="p-5 space-y-3 overflow-y-auto min-h-0 min-w-0">
                    {title ? (
                        <p className="text-sm font-semibold text-[var(--text-primary)] truncate">
                            {title}
                        </p>
                    ) : null}

                    {(state === 'confirm' || state === 'error' || showPublishedResume) && force && !pause ? (
                        <p className={`text-xs font-semibold leading-relaxed ${deleteExistingNotes ? 'text-red-600 dark:text-red-400' : 'text-[var(--text-secondary)]'}`}>
                            {deleteExistingNotes && existingLinkedNotes > 0
                                ? translate(
                                    'modal_reprocess_delete_intro',
                                    'All configured sources will be processed from scratch. The {{count}} existing notes linked to this resource will be moved to the trash just before the new notes are written.',
                                    { count: existingLinkedNotes },
                                )
                                : translate(
                                    'modal_reprocess_intro',
                                    'All configured sources will be processed again without duplicating managed notes.',
                                )}
                        </p>
                    ) : null}

                    {retryPublished && failure}
                    {manualReview && job?.resource_id && job.source_table_id && job.published_with_warnings && (
                        <ResourceEditorialPreview key={job.job_id ?? job.resource_id} resourceId={job.resource_id} tableId={job.source_table_id} />
                    )}
                    {pause && estimate && onExtendBudget ? (
                        <ForecastPause pause={pause} estimate={estimate} busy={extendingBudget ?? false}
                            error={extendBudgetError ?? ""} authorize={onExtendBudget} />
                    ) : state === 'confirm' || state === 'error' || showPublishedResume ? (
                        <ProcessResourcePreflight estimate={estimate} estimateError={estimateError}
                            budgetLimit={budgetLimit} onBudgetLimit={onBudgetLimit}
                            granularity={granularity} onGranularity={onGranularity}
                            resumePublished={retryPublished || (showPublishedResume && !fresh)}
                            showWarningHint={showWarningAction}
                            reservationPaused={reservationPaused}
                            extendingBudget={extendingBudget} extendBudgetError={extendBudgetError}
                            onExtendBudget={onExtendBudget} />
                    ) : null}

                    {(state === 'confirm' || state === 'error') && <QueuePreflight />}

                    {job && !pause && <ReadingProgressDetails job={job} estimate={estimate} />}
                    {state === 'running' ? (
                        <div className="flex items-center gap-3 rounded-lg border border-[var(--border-primary)] p-3">
                            {progress === null && <BusySpinner className="text-[var(--gnosi-primary)]" size={18} />}
                            <div className="min-w-0 flex-1">
                                <div className="flex items-center justify-between gap-2 text-sm font-semibold text-[var(--text-primary)]">
                                    <span>{translate(
                                        `phase_${phase.key}`,
                                        phase.defaultLabel,
                                    )}</span>
                                    {progress !== null && <span className="text-[var(--text-secondary)] tabular-nums">{progress}%</span>}
                                </div>
                                {(job?.pending_passages ?? 0) > 0 ? (
                                    <div className="text-xs text-[var(--text-secondary)]">
                                        {translate('reading_pending_count', '{{count}} passages awaiting review', { count: job?.pending_passages ?? 0 })}
                                    </div>
                                ) : null}
                                {touched > 0 ? (
                                    <div className="text-xs text-[var(--text-secondary)]/70">
                                        {translate(
                                            'pages_touched',
                                            '{{count}} pages',
                                            { count: touched },
                                        )}
                                    </div>
                                ) : null}
                                {progress !== null ? (
                                    <ProgressBar className="mt-2" value={progress}
                                        label={translate(`phase_${phase.key}`, phase.defaultLabel)} />
                                ) : null}
                            </div>
                        </div>
                    ) : null}

                    {state === 'done' ? <ProcessResourceResult job={job} historical={showPublishedResume && !fresh && Boolean(steps?.length)} /> : null}

                    {!retryPublished && failure}
                </div>

                <ProcessResourceFooter
                    canStart={canStart}
                    canStartFromScratch={canStartFromScratch}
                    fresh={fresh}
                    hasFollowupPrimaryAction={hasFollowupPrimaryAction}
                    incompatible={incompatible}
                    manualReview={manualReview}
                    onCancel={onCancel}
                    onPublishSaved={onPublishSaved}
                    onReprocess={onReprocess}
                    onStart={onStart}
                    onStartFromScratch={() => { setStartFromScratchConfirmOpen(true); }}
                    onWarn={() => { setWarningConfirmation(estimate); }}
                    pause={pause}
                    restartRequired={restartRequired}
                    resumeLabel={resumeLabel}
                    retryPublished={retryPublished}
                    showPublishedResume={showPublishedResume}
                    showPublishSavedAction={showPublishSavedAction}
                    showWarningAction={showWarningAction}
                    state={state}
                    t={t}
                    translate={translate}
                    warningAction={warningAction}
                />
            </div>
        </div></ModalPortal>
            <ProcessResourceConfirmations
                existingLinkedNotes={existingLinkedNotes}
                onCloseStartFromScratch={() => { setStartFromScratchConfirmOpen(false); }}
                onCloseWarning={() => { setWarningConfirmation(null); }}
                onConfirmStartFromScratch={() => {
                    setStartFromScratchConfirmOpen(false);
                    onReprocess({ deleteExistingNotes: true });
                }}
                onConfirmWarning={async () => {
                    setWarningConfirmation(null);
                    setJustPublished(true);
                    await onPublishWithWarnings?.();
                }}
                showStartFromScratch={startFromScratchConfirmOpen}
                showWarning={showWarningAction && warningConfirmation === estimate}
                translate={translate}
                warningAction={warningAction}
            />
        </>, document.body);
}

interface FooterProps {
    readonly canStart: boolean;
    readonly canStartFromScratch: boolean;
    readonly fresh: boolean;
    readonly hasFollowupPrimaryAction: boolean;
    readonly incompatible: boolean;
    readonly manualReview: boolean;
    readonly onCancel: () => void;
    readonly onPublishSaved?: () => void;
    readonly onReprocess: (options?: { readonly deleteExistingNotes?: boolean }) => void;
    readonly onStart: () => void;
    readonly onStartFromScratch: () => void;
    readonly onWarn: () => void;
    readonly pause: ReturnType<typeof forecastPause>;
    readonly restartRequired: boolean;
    readonly resumeLabel: string;
    readonly retryPublished: boolean;
    readonly showPublishedResume: boolean;
    readonly showPublishSavedAction: boolean;
    readonly showWarningAction: boolean;
    readonly state: ProcessResourceState;
    readonly t: ReturnType<typeof useTranslation>['t'];
    readonly translate: (key: string, defaultValue: string, values?: Readonly<Record<string, string | number>>) => string;
    readonly warningAction: string;
}

const SECONDARY_BTN = 'px-3 py-2 border border-[var(--border-primary)] rounded-md text-sm font-bold text-[var(--text-secondary)]/80 hover:bg-[var(--bg-primary)] transition-colors whitespace-nowrap';
const PRIMARY_BTN = 'px-3 py-2 rounded-md text-sm font-bold text-white bg-[var(--gnosi-primary)] hover:opacity-90 transition-opacity disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap';

function ProcessResourceFooter({
    canStart, canStartFromScratch, fresh, hasFollowupPrimaryAction, incompatible, manualReview,
    onCancel, onPublishSaved, onReprocess, onStart, onStartFromScratch, onWarn, pause,
    restartRequired, resumeLabel, retryPublished, showPublishedResume, showPublishSavedAction,
    showWarningAction, state, t, translate, warningAction,
}: FooterProps) {
    const hasLeftFooterAction = showPublishSavedAction || showWarningAction;
    return (
        <div className="px-5 py-3 border-t border-[var(--border-primary)] bg-[var(--bg-secondary)] flex flex-wrap items-center justify-end gap-2">
            {showPublishSavedAction ? (
                <button
                    type="button"
                    className="px-3 py-2 border border-emerald-500/50 rounded-md text-sm font-bold text-emerald-600 dark:text-emerald-400 hover:bg-emerald-500/10 transition-colors mr-auto whitespace-nowrap"
                    onClick={onPublishSaved}
                >
                    {translate('publish_saved_action', 'Publish now')}
                </button>
            ) : null}
            {showWarningAction ? (
                <button
                    type="button"
                    className="px-3 py-2 border border-[var(--status-warning)] rounded-md text-sm font-bold text-[var(--status-warning)] hover:bg-[var(--bg-primary)] transition-colors mr-auto whitespace-nowrap"
                    onClick={onWarn}
                >
                    {warningAction}
                </button>
            ) : null}
            {canStartFromScratch ? (
                <button
                    type="button"
                    className={`${SECONDARY_BTN}${hasLeftFooterAction ? '' : ' mr-auto'}`}
                    onClick={onStartFromScratch}
                >
                    {translate('start_from_scratch', 'Start from scratch')}
                </button>
            ) : null}
            {state === 'confirm' ? (
                <>
                    <button className={SECONDARY_BTN} onClick={onCancel}>
                        {t('common.cancel', 'Cancel')}
                    </button>
                    <button
                        className={PRIMARY_BTN}
                        disabled={manualReview || (!incompatible && !canStart)}
                        data-autofocus="true"
                        onClick={() => { if (incompatible) onReprocess(); else onStart(); }}
                    >
                        {incompatible || fresh ? translate('reprocess', 'Reprocess') : translate('modal_confirm', 'Process')}
                    </button>
                </>
            ) : null}
            {state === 'done' || state === 'error' ? (
                <button className={hasFollowupPrimaryAction ? SECONDARY_BTN : PRIMARY_BTN} onClick={onCancel}>
                    {pause ? translate('forecast_leave_paused', 'Leave paused') : t('common.close', 'Close')}
                </button>
            ) : null}
            {showPublishedResume && !manualReview ? (
                <button type="button" disabled={!canStart} className={PRIMARY_BTN} onClick={onStart}>
                    {fresh ? translate('reprocess', 'Reprocess') : resumeLabel}
                </button>
            ) : null}
            {state === 'error' && !pause?.gap && !manualReview ? (
                <button
                    disabled={!restartRequired && !canStart}
                    className={PRIMARY_BTN}
                    onClick={() => { if (restartRequired) onReprocess(); else onStart(); }}
                >
                    {restartRequired || fresh ? translate('reprocess', 'Reprocess') : pause ? translate('forecast_resume', 'Resume processing') : retryPublished ? resumeLabel : translate('retry', 'Retry')}
                </button>
            ) : null}
            {state === 'running' ? (
                <span className="text-xs text-[var(--text-secondary)]/60 self-center">
                    {translate(
                        'running_hint',
                        'You can close; follow progress in the corner of the window.',
                    )}
                </span>
            ) : null}
        </div>
    );
}

interface ConfirmationsProps {
    readonly existingLinkedNotes: number;
    readonly showWarning: boolean;
    readonly showStartFromScratch: boolean;
    readonly warningAction: string;
    readonly translate: (key: string, defaultValue: string, values?: Readonly<Record<string, string | number>>) => string;
    readonly onCloseWarning: () => void;
    readonly onConfirmWarning: () => Promise<void>;
    readonly onCloseStartFromScratch: () => void;
    readonly onConfirmStartFromScratch: () => void;
}

function ProcessResourceConfirmations({
    existingLinkedNotes, showWarning, showStartFromScratch, warningAction,
    translate, onCloseWarning, onConfirmWarning, onCloseStartFromScratch, onConfirmStartFromScratch,
}: ConfirmationsProps) {
    return <>
        {showWarning ? (
            <ConfirmModal
                isOpen
                title={translate('publish_with_warnings_confirm', 'Publish notes pending verification?')}
                message={translate('publish_with_warnings_message',
                    'Pending notes will be marked “Pending verification” with the reason and source. Publishing with warnings skips the independent review, final editorial selection and grouping, final synthesis, and PDF highlights. Use this only if you want provisional notes now without spending more AI—you can finish the rest later, or retry now to complete the full process. No additional AI calls will be made.')}
                confirmText={warningAction}
                autofocusConfirm={false}
                confirmOnEnter={false}
                isDestructive={false}
                onClose={onCloseWarning}
                onConfirm={onConfirmWarning}
            />
        ) : null}
        {showStartFromScratch ? (
            <ConfirmModal
                isOpen
                title={translate('start_from_scratch_confirm_title', 'Start from scratch?')}
                message={existingLinkedNotes > 0
                    ? translate(
                        'start_from_scratch_confirm_with_notes',
                        'Saved progress will be discarded when processing starts. The {{count}} existing notes linked to this resource will be moved to the trash just before the new notes are written. Continue?',
                        { count: existingLinkedNotes },
                    )
                    : translate(
                        'start_from_scratch_confirm_no_notes',
                        'Saved progress for this resource will be discarded and processing will start from the beginning. Continue?',
                    )}
                confirmText={translate('start_from_scratch', 'Start from scratch')}
                autofocusConfirm={false}
                confirmOnEnter={false}
                isDestructive={true}
                onClose={onCloseStartFromScratch}
                onConfirm={onConfirmStartFromScratch}
            />
        ) : null}
    </>;
}

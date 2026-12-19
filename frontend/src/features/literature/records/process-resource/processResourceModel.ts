import type { TFunction } from 'i18next';
import { GnosiApiError } from '../../../../shared/api/errors';
import { resourceProcessingError } from '../../../../shared/notifications/resourceProcessingError';
import type {
    ResourceProcessingEstimate,
    ResourceProcessingJob,
    ResourceProcessingStart,
} from '../../../../shared/api/resource-processing';


export const DEFAULT_SPENDING_LIMIT_USD = 5;

export function remainingBookBudget(estimate: ResourceProcessingEstimate | null, limit: number): number {
    const budget = estimate?.budget;
    if (budget && limit === budget.limit_usd) {
        return Math.max(0, Math.min(budget.remaining_usd, budget.additional_remaining_usd ?? budget.remaining_usd));
    }
    const committed = (budget?.spent_usd ?? 0) + (budget?.reserved_usd ?? 0);
    const room = limit - committed;
    // Currency conversions and edited limits can differ by one floating-point unit.
    if (room <= Number.EPSILON * Math.max(1, limit, committed)) return 0;
    return Math.min(room, budget?.additional_remaining_usd ?? room);
}
export const POLL_INTERVAL_MS = 1500;
export const NO_BRAIN_TABLE_ERROR = 'No Brain table is configured';
export const NO_READABLE_SOURCE_ERROR = 'No readable configured attachment or URL was found';


export const PHASE_LABELS = {
    queued: 'Waiting in queue',
    done: 'Done',
    error: 'Error',
    indexing: 'Updating indexes and log…',
    partial: 'Interrupted; it can be resumed',
    overview: 'Understanding the whole source…',
    reviewing: 'Reviewing notes in context…',
    planning: 'Planning notes with AI…',
    reading: 'Reading the source…',
    retrying: 'Waiting for the AI provider; retrying automatically…',
    writing: 'Writing to the Brain…',
} as const;


export type ProcessResourcePhase = keyof typeof PHASE_LABELS;
export type ProcessResourceState = 'confirm' | 'done' | 'error' | 'running';
export type TerminalProcessState = Extract<
    ProcessResourceState,
    'done' | 'error'
>;


export interface ProcessResourceModalProps {
    readonly force?: boolean;
    readonly isOpen: boolean;
    readonly noteId: string;
    readonly onClose: () => void;
    readonly onContinueInBackground?: (
        job: ResourceProcessingJob,
    ) => unknown;
    readonly onJobUpdate?: (job: ResourceProcessingJob) => unknown;
    readonly onProcessed?: () => unknown;
    readonly sourceTableId?: string;
    readonly title?: string | null;
}


export interface ProcessPhasePresentation {
    readonly defaultLabel: string;
    readonly key: ProcessResourcePhase;
}


function isProcessResourcePhase(
    phase: string | null | undefined,
): phase is ProcessResourcePhase {
    return typeof phase === 'string' && phase in PHASE_LABELS;
}


export function getProcessPhase(
    job: ResourceProcessingJob | null,
): ProcessPhasePresentation {
    const key = isProcessResourcePhase(job?.phase) ? job.phase : 'reading';
    return { defaultLabel: PHASE_LABELS[key], key };
}


export function countTouchedPages(
    job: ResourceProcessingJob | null,
): number {
    return (job?.created?.length ?? 0) + (job?.updated?.length ?? 0);
}


export function isProviderRateLimit(error: string): boolean {
    return /\b429\b|rate[ _-]*limit|insufficient_quota/i.test(error);
}


export function getProgressPercent(
    job: ResourceProcessingJob | null,
): number | null {
    const progress = job?.progress;
    if (typeof progress !== 'number' || !Number.isFinite(progress)) return null;
    return Math.max(0, Math.min(100, progress));
}


export function getTerminalProcessState(
    job: ResourceProcessingJob,
): TerminalProcessState | null {
    if (job.running) return null;
    if (job.phase === 'done') return 'done';
    return job.phase === 'error' || job.phase === 'partial' ? 'error' : null;
}


export function getPollingIdentifier(
    response: ResourceProcessingStart,
    noteId: string,
): string {
    return response.job.phase === 'queued' ? noteId : response.job_id || noteId;
}


export function getStartErrorMessage(
    error: unknown,
    missingTableMessage: string,
    genericMessage: string,
): string {
    const detail = error instanceof Error ? error.message : '';
    if (detail === NO_BRAIN_TABLE_ERROR) return missingTableMessage;
    return detail || genericMessage;
}

export function getEstimateErrorMessage(error: unknown, t: TFunction): string {
    const detail = error instanceof Error ? error.message.trim() : '';
    if (!detail) {
        return t('llm_wiki.estimate_failed', {
            defaultValue: 'Could not estimate processing. Close and reopen to retry.',
        });
    }
    if (detail === NO_BRAIN_TABLE_ERROR) {
        return t('llm_wiki.error_no_brain_table', {
            defaultValue: 'No Knowledge table is configured. Create one in Settings → Plugins → LLM Wiki.',
        });
    }
    if (detail.startsWith(NO_READABLE_SOURCE_ERROR)) {
        return t('llm_wiki.estimate_no_source', {
            defaultValue: 'No readable attachment or link was found for this resource. Check its attached files or URLs and try again.',
        });
    }
    if (detail === 'The LLM Wiki plugin is disabled') {
        return t('llm_wiki.estimate_plugin_disabled', {
            defaultValue: 'The Knowledge plugin is disabled. Enable it in Settings to continue.',
        });
    }
    if (detail === 'This resource is already being processed') {
        return t('llm_wiki.estimate_already_running', {
            defaultValue: 'This resource is already being processed.',
        });
    }
    if (error instanceof GnosiApiError && error.status >= 400 && error.status < 500) {
        return resourceProcessingError(detail, t);
    }
    return t('llm_wiki.estimate_failed', {
        defaultValue: 'Could not estimate processing. Close and reopen to retry.',
    });
}

export function forecastPause(job: ResourceProcessingJob | null | undefined, estimate: ResourceProcessingEstimate | null) {
    if (job?.error !== 'reading_budget_forecast_exceeded' || job.running) return null;
    const budget = estimate?.budget;
    const projected = job.reading_cost?.forecast_total_usd;
    if (!budget || budget.id !== job.budget?.id || projected == null || !estimate.priced
        || estimate.cost_usd == null || estimate.incompatible_saved_chunks) return null;
    const committed = budget.spent_usd + budget.reserved_usd;
    const total = Math.max(projected, committed + estimate.cost_usd);
    const limit = committed + remainingBookBudget(estimate, budget.limit_usd);
    const shortfall = total - limit;
    return { budget, total, limit, gap: shortfall > 1e-12 ? shortfall : 0 };
}

import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { useEffect, useRef, useState } from 'react';
import { ClipboardCheck } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { apiErrorDetail } from '../../../shared/api/errors';
import { fetchPluginLlmWikiConfig, runPluginLlmWikiMaintenance, type PluginLlmWikiMaintenanceResponse } from '../../../shared/api/plugins';
import { BrainInbox } from './BrainInbox';
import { BrainReviewDialog } from './BrainReviewDialog';

interface BrainToolsProps {
    readonly noteIds: readonly string[];
    readonly showReview?: boolean;
    readonly tableId: string;
    readonly onChanged?: () => void;
}

export function BrainTools({ noteIds, showReview = true, tableId, onChanged }: BrainToolsProps) {
    const { t } = useTranslation();
    const [reportOpen, setReportOpen] = useState(false);
    const [connectionsOpen, setConnectionsOpen] = useState(false);
    const [reviewBusy, setReviewBusy] = useState(false);
    const [reviewError, setReviewError] = useState('');
    const [lint, setLint] = useState<PluginLlmWikiMaintenanceResponse['lint'] | null>(null);
    const [analyzing, setAnalyzing] = useState(false);
    const [analyzeError, setAnalyzeError] = useState('');
    const [refreshNonce, setRefreshNonce] = useState(0);
    const reviewRequestRef = useRef<AbortController | null>(null);
    const analyzeRequestRef = useRef<AbortController | null>(null);

    useEffect(() => () => {
        reviewRequestRef.current?.abort();
        analyzeRequestRef.current?.abort();
    }, []);

    const runReview = async (): Promise<void> => {
        if (reviewRequestRef.current) return;
        const request = new AbortController();
        reviewRequestRef.current = request;
        setReviewBusy(true);
        setReviewError('');
        setLint(null);
        setReportOpen(true);
        try {
            const config = await fetchPluginLlmWikiConfig(request.signal);
            request.signal.throwIfAborted();
            if (!config.validation.valid || config.brain.table_id !== tableId) {
                setReviewError(t('llm_wiki.tools.unavailable'));
                return;
            }
            const response = await runPluginLlmWikiMaintenance(false, request.signal);
            request.signal.throwIfAborted();
            setLint(response.lint);
            onChanged?.();
        } catch (cause) {
            if (!request.signal.aborted) setReviewError(apiErrorDetail(cause, t('settings.plugins.llm_wiki_error')));
        } finally {
            if (!request.signal.aborted) setReviewBusy(false);
            reviewRequestRef.current = null;
        }
    };

    const runAnalyze = async (): Promise<void> => {
        if (analyzeRequestRef.current) return;
        const request = new AbortController();
        analyzeRequestRef.current = request;
        setAnalyzing(true);
        setAnalyzeError('');
        try {
            const config = await fetchPluginLlmWikiConfig(request.signal);
            request.signal.throwIfAborted();
            if (!config.validation.valid || config.brain.table_id !== tableId) {
                setAnalyzeError(t('llm_wiki.tools.unavailable'));
                return;
            }
            if (noteIds.length > 0) {
                await runPluginLlmWikiMaintenance(true, request.signal, noteIds);
            } else {
                await runPluginLlmWikiMaintenance(true, request.signal);
            }
            request.signal.throwIfAborted();
            setRefreshNonce(current => current + 1);
            onChanged?.();
        } catch (cause) {
            if (!request.signal.aborted) setAnalyzeError(apiErrorDetail(cause, t('settings.plugins.llm_wiki_error')));
        } finally {
            if (!request.signal.aborted) setAnalyzing(false);
            analyzeRequestRef.current = null;
        }
    };

    return <>
        {showReview && (
            <button
                type="button"
                className="btn-gnosi btn-gnosi-secondary !px-3 !py-1.5 !text-xs"
                disabled={reviewBusy}
                onClick={() => { void runReview(); }}
            >
                {reviewBusy ? <BusySpinner size={14} /> : <ClipboardCheck size={14} />}
                {t('llm_wiki.tools.review')}
            </button>
        )}
        <BrainInbox
            noteIds={noteIds}
            open={connectionsOpen}
            onOpenChange={setConnectionsOpen}
            onAccepted={onChanged}
            onAnalyze={() => { void runAnalyze(); }}
            analyzing={analyzing}
            analyzeError={analyzeError}
            refreshNonce={refreshNonce}
        />
        {reportOpen && <BrainReviewDialog
            busy={reviewBusy}
            semantic={false}
            error={reviewError}
            lint={lint}
            onClose={() => { setReportOpen(false); }}
            onRetry={() => { void runReview(); }}
        />}
    </>;
}

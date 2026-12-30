import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { ModalPortal } from '../../../shared/ui/ModalPortal';
import {
    useEffect,
    useMemo,
    useRef,
    useState,
} from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { BrainCircuit, Sparkles, Trash2, X } from 'lucide-react';
import { toast } from '../../../shared/notifications/toast';
import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { browserDocumentBody } from '../../../shared/platform/browser-events';
import {
    dismissBrainSuggestion,
    fetchBrainSuggestions,
    type BrainSuggestion,
} from '../../../shared/api/brain';
import { WikilinkInline } from '../../../shared/editor/WikilinkInline';

/**
 * Read-only Brain connection inbox.
 *
 * Proposals can be inspected or dismissed. They never create or edit permanent
 * notes; permanent-note authorship remains entirely manual.
 */
interface BrainInboxProps {
    readonly analyzeError?: string;
    readonly analyzing?: boolean;
    readonly hideTrigger?: boolean;
    readonly noteIds: readonly string[];
    readonly onAccepted?: () => void;
    readonly onAnalyze?: () => void;
    readonly open?: boolean;
    readonly onOpenChange?: (open: boolean) => void;
    readonly refreshNonce?: number;
}


export function BrainInbox({
    analyzeError = '',
    analyzing = false,
    hideTrigger = false,
    noteIds,
    onAccepted,
    onAnalyze,
    open: controlledOpen,
    onOpenChange,
    refreshNonce = 0,
}: BrainInboxProps) {
    const { t, i18n } = useTranslation();
    const locale = i18n.resolvedLanguage || i18n.language;
    const tb = (
        key: string,
        fallback: string,
        values: Readonly<Record<string, number | string>> = {},
    ): string => t(`llm_wiki.inbox.${key}`, {
        defaultValue: fallback,
        ...values,
    });
    const [internalOpen, setInternalOpen] = useState(false);
    const open = controlledOpen ?? internalOpen;
    const setOpen = (next: boolean): void => {
        setInternalOpen(next);
        onOpenChange?.(next);
    };
    const [suggestions, setSuggestions] = useState<BrainSuggestion[]>([]);
    const items = useMemo(() => {
        const visible = new Set(noteIds);
        return suggestions.filter(item => item.member_ids?.some(id => visible.has(id)));
    }, [suggestions, noteIds]);
    const [loading, setLoading] = useState(true);
    const [loadedLocale, setLoadedLocale] = useState<string>();
    const displayLoading = loading || (open && loadedLocale !== locale);
    const [error, setError] = useState(false);
    const [busy, setBusy] = useState('');
    const modalRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        const request = new AbortController();
        void Promise.resolve().then(() => {
            if (request.signal.aborted) return;
            setLoading(true);
            setError(false);
            return fetchBrainSuggestions(request.signal, open ? locale : undefined);
        })
            .then((response) => {
                if (!request.signal.aborted && response) {
                    setSuggestions(response.suggestions);
                    setLoadedLocale(open ? locale : undefined);
                }
            })
            .catch(() => {
                if (!request.signal.aborted) setError(true);
            })
            .finally(() => {
                if (!request.signal.aborted) setLoading(false);
            });
        return () => { request.abort(); };
    }, [open, locale, refreshNonce]);

    useModalKeyboard({
        isOpen: open,
        onClose: () => {
            setOpen(false);
        },
        containerRef: modalRef,
        trapFocus: true,
    });

    const dismiss = async (suggestion: BrainSuggestion): Promise<void> => {
        setBusy(suggestion.id);
        try {
            await dismissBrainSuggestion(suggestion.id);
            setSuggestions((current) => current.filter((item) => item.id !== suggestion.id));
            onAccepted?.();
            toast.success(tb('dismissed', "Connection dismissed"));
        } catch (error) {
            toast.error(
                error instanceof Error && error.message
                    ? error.message
                    : tb('dismiss_error', "The connection could not be dismissed"),
            );
        } finally {
            setBusy('');
        }
    };

    return (
        <>
            {!hideTrigger && <button
                type="button"
                onClick={() => {
                    setOpen(true);
                }}
                className="relative flex items-center gap-1.5 px-2 py-1 rounded-md text-xs font-semibold text-[var(--text-secondary)] hover:text-[var(--gnosi-primary)] hover:bg-[var(--bg-secondary)] transition-colors"
                title={tb('button_title', "Connections proposed by the Brain")}
            >
                <BrainCircuit size={15} />
                {tb('button', "Connections")}
                {items.length > 0 && (
                    <span className="min-w-[16px] h-4 px-1 rounded-full bg-[var(--gnosi-action-bg)] text-white text-[10px] font-bold flex items-center justify-center">
                        {items.length}
                    </span>
                )}
            </button>}

            {open && createPortal(
                <ModalPortal><div
                    className="fixed inset-0 bg-black/60 flex items-center justify-center z-[110] p-4 font-sans backdrop-blur-sm"
                    role="dialog"
                    aria-modal="true"
                    aria-labelledby="brain-connections-title"
                >
                    <div
                        ref={modalRef}
                        className="bg-[var(--bg-primary)] rounded-xl shadow-2xl w-full max-w-2xl max-h-[85vh] overflow-hidden flex flex-col border border-[var(--border-primary)]"
                    >
                        <div className="px-5 py-3 border-b border-[var(--border-primary)] flex justify-between items-center bg-[var(--bg-secondary)] shrink-0">
                            <h2
                                id="brain-connections-title"
                                className="text-base font-bold text-[var(--text-primary)] flex items-center gap-2"
                            >
                                <BrainCircuit size={18} className="text-[var(--gnosi-primary)]" />
                                {tb('title', "Brain connections")}
                                {items.length > 0 && (
                                    <span className="text-xs font-semibold text-[var(--text-tertiary)]">
                                        ({items.length})
                                    </span>
                                )}
                            </h2>
                            <button
                                type="button"
                                onClick={() => {
                                    setOpen(false);
                                }}
                                className="gnosi-close-btn"
                                aria-label={t('common.close', "Close")}
                            >
                                <X />
                            </button>
                        </div>

                        <div className="p-5 space-y-4 overflow-y-auto">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                                <p className="text-xs text-[var(--text-tertiary)]">
                                    {tb(
                                        'readonly_help',
                                        "These proposals do not modify any note. Permanent notes remain manual.",
                                    )}
                                </p>
                                {onAnalyze && (
                                    <button
                                        type="button"
                                        disabled={analyzing}
                                        onClick={onAnalyze}
                                        className="btn-gnosi btn-gnosi-secondary !px-3 !py-1.5 !text-xs shrink-0"
                                    >
                                        {analyzing ? <BusySpinner size={14} /> : <Sparkles size={14} className="shrink-0" />}
                                        {t(analyzing ? 'settings.plugins.llm_wiki_semantic_running' : 'settings.plugins.llm_wiki_semantic_run')}
                                    </button>
                                )}
                            </div>
                            {analyzeError && <p role="alert" className="text-sm text-[var(--status-error)]">{analyzeError}</p>}
                            {displayLoading && (
                                <div className="flex items-center gap-2 text-xs text-[var(--text-secondary)]">
                                    <BusySpinner size={14} />
                                    {tb('loading', "Loading connections…")}
                                </div>
                            )}
                            {error && <p role="alert" className="text-sm text-[var(--status-error)]">{tb('load_error', 'Connections could not be loaded. Close this panel and try again.')}</p>}
                            {!displayLoading && !error && items.length === 0 && (
                                <p className="text-sm text-[var(--text-tertiary)]">
                                    {tb('empty', "No pending connections in this view.")}
                                </p>
                            )}
                            {!displayLoading && !error && items.map((suggestion) => (
                                <article
                                    key={suggestion.id}
                                    className="rounded-lg border border-[var(--border-primary)] p-4 space-y-3"
                                >
                                    <div className="flex items-start gap-3">
                                        <div className="min-w-0 flex-1">
                                            <span className="inline-flex rounded-full bg-[var(--bg-secondary)] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-[var(--gnosi-primary)]">
                                                {tb(`kind_${suggestion.kind || 'connection'}`, suggestion.kind || 'connection')}
                                            </span>
                                            <h3 className="mt-1 text-sm font-semibold text-[var(--text-primary)]">
                                                {suggestion.title}
                                            </h3>
                                        </div>
                                        <button
                                            type="button"
                                            onClick={() => {
                                                void dismiss(suggestion);
                                            }}
                                            disabled={busy === suggestion.id}
                                            className="flex items-center gap-1 rounded-md border border-red-500/30 px-2.5 py-1.5 text-xs font-semibold text-red-500 hover:bg-red-500/10 disabled:opacity-50"
                                        >
                                            {busy === suggestion.id
                                                ? <BusySpinner size={13} />
                                                : <Trash2 size={13} />}
                                            {tb('dismiss', "Dismiss")}
                                        </button>
                                    </div>

                                    {suggestion.why && (
                                        <p className="text-xs leading-relaxed text-[var(--text-secondary)]">
                                            {suggestion.why}
                                        </p>
                                    )}

                                    {Array.isArray(suggestion.evidence) && suggestion.evidence.length > 0 && (
                                        <div className="space-y-1 border-l-2 border-[var(--gnosi-primary)]/40 pl-3">
                                            {suggestion.evidence.map((evidence, index) => (
                                                <blockquote
                                                    key={`${suggestion.id}-evidence-${String(index)}`}
                                                    className="text-xs italic text-[var(--text-tertiary)]"
                                                >
                                                    {evidence}
                                                </blockquote>
                                            ))}
                                        </div>
                                    )}

                                    {Array.isArray(suggestion.member_ids) && suggestion.member_ids.length > 0 && (
                                        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs">
                                            <span className="text-[var(--text-tertiary)]">
                                                {tb('notes', 'Notes')}:
                                            </span>
                                            {suggestion.member_ids.map((memberId, index) => (
                            <WikilinkInline
                                                    key={memberId}
                                                    title={suggestion.member_titles?.[index] || memberId}
                                                    target={memberId}
                                                />
                                            ))}
                                        </div>
                                    )}
                                </article>
                            ))}
                        </div>
                    </div>
                </div></ModalPortal>, browserDocumentBody(),
            )}
        </>
    );
}

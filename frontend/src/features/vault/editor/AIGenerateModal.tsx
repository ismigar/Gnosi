import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { ModalPortal } from '../../../shared/ui/ModalPortal';
import {
    useCallback,
    useEffect,
    useRef,
    useState,
    type KeyboardEvent,
} from 'react';
import { createPanePortal as createPortal } from '../../../shared/ui/createPanePortal';
import { Check, RefreshCw, Sparkles, X } from 'lucide-react';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { toast } from '../../../shared/notifications/toast';
import { generateAiContent } from '../../../shared/api/ai';
import { boldInput } from './boldBudget';
import { planBold } from './articleBold';
import { GnosiApiError } from '../../../shared/api/errors';


type AiGenerateMode = 'continue' | 'free' | 'improve' | 'summarize' | 'translate';
type Translate = (key: string, options: { readonly defaultValue: string }) => unknown;


export interface AiGenerateRequest {
    readonly replacePage?: boolean;
    readonly anchor?: unknown;
    readonly context?: string | null;
    readonly mode?: AiGenerateMode;
}


interface AIGenerateModalProps {
    readonly onClose: () => void;
    readonly onInsert: (markdown: string, anchor: unknown, passages?: readonly string[]) => unknown;
    readonly request: AiGenerateRequest | null;
    readonly t?: Translate;
}


interface OpenAIGenerateModalProps extends Omit<AIGenerateModalProps, 'request'> {
    readonly request: AiGenerateRequest;
}

const PRESETS: ReadonlyArray<{
    readonly labelKey: string;
    readonly labelFallback: string;
    readonly mode: AiGenerateMode;
}> = [
    { mode: 'free', labelKey: 'editor.ai_preset_free', labelFallback: 'Free-form' },
    { mode: 'continue', labelKey: 'editor.ai_preset_continue', labelFallback: 'Continue' },
    { mode: 'summarize', labelKey: 'editor.ai_preset_summarize', labelFallback: 'Summarize' },
    { mode: 'improve', labelKey: 'editor.ai_preset_improve', labelFallback: 'Improve' },
    { mode: 'translate', labelKey: 'editor.ai_preset_translate', labelFallback: 'Translate' },
];


function OpenAIGenerateModal({ request, onClose, onInsert, t }: OpenAIGenerateModalProps) {
    const tr = useCallback((key: string, defaultValue: string): string => {
        try {
            const translated = t?.(key, { defaultValue });
            return typeof translated === 'string' && translated ? translated : defaultValue;
        } catch {
            return defaultValue;
        }
    }, [t]);
    const [mode, setMode] = useState<AiGenerateMode>(request.mode ?? 'free');
    const boldPrompt = tr('editor.ai_edit_prompt', 'Select the key passages to highlight in bold. Keep every word unchanged.');
    const [boldOnly, setBoldOnly] = useState(Boolean(request.replacePage));
    const [passages, setPassages] = useState<readonly string[]>();
    const [prompt, setPrompt] = useState(request.replacePage ? boldPrompt : '');
    const [language, setLanguage] = useState('English');
    const [loading, setLoading] = useState(false);
    const [applying, setApplying] = useState(false);
    const [result, setResult] = useState('');
    const inputRef = useRef<HTMLTextAreaElement>(null);
    const dialogRef = useRef<HTMLDivElement>(null);

    useEffect(() => {
        const timeoutId = setTimeout(() => {
            inputRef.current?.focus();
        }, 60);
        return () => {
            clearTimeout(timeoutId);
        };
    }, []);

    const handleClose = useCallback((): void => {
        if (!loading && !applying) onClose();
    }, [loading, applying, onClose]);

    useModalKeyboard({
        closeOnEscape: !loading && !applying,
        containerRef: dialogRef,
        isOpen: true,
        onClose: handleClose,
        trapFocus: true,
    });

    const needsPrompt = mode === 'free';
    const generate = useCallback(async (): Promise<void> => {
        if (loading || applying) return;
        if (needsPrompt && !prompt.trim()) {
            inputRef.current?.focus();
            return;
        }
        setLoading(true);
        setPassages(undefined);
        setResult('');
        try {
            const input = boldOnly ? boldInput(request.context ?? '', prompt.trim()) : undefined;
            const data = await generateAiContent({
                context: input?.context ?? request.context ?? null,
                language: mode === 'translate' ? language : null,
                mode: boldOnly ? 'bold' : request.replacePage ? 'edit' : mode,
                prompt: input?.prompt ?? (prompt.trim() || null),
            });
            if (boldOnly) {
                const plan = planBold(request.context ?? '', data.content, true, input?.choices);
                if (!plan) {
                    toast.error(tr('editor.ai_bold_budget', 'No unique passages fit the 15–20% target. Try again.'));
                    return;
                }
                setPassages(plan.passages);
                setResult(plan.preview);
                return;
            }
            const content = data.content.trim();
            if (!content) toast.error(tr('editor.ai_empty', 'The AI returned no content.'));
            else setResult(content);
        } catch (error) {
            const detail = error instanceof GnosiApiError && error.status === 402
                ? tr('editor.ai_payment_required', 'Check the AI provider’s credits and billing settings.')
                : error instanceof Error ? error.message : tr('common.error', 'Error');
            toast.error(`${tr('editor.ai_error', 'Could not generate content')}: ${detail}`);
        } finally {
            setLoading(false);
        }
    }, [applying, boldOnly, language, loading, mode, needsPrompt, prompt, request.context, request.replacePage, tr]);

    const insert = useCallback(async (): Promise<void> => {
        if (!result || applying) return;
        setApplying(true);
        try {
            if (passages) await onInsert(result, request.anchor ?? null, passages);
            else await onInsert(result, request.anchor ?? null);
            onClose();
        } catch (error) {
            toast.error(error instanceof Error ? error.message : tr('common.error', 'Error'));
        } finally { setApplying(false); }
    }, [applying, onClose, onInsert, passages, request.anchor, result, tr]);

    const onCtrlEnter = (event: KeyboardEvent<HTMLTextAreaElement>): void => {
        if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
            event.preventDefault();
            void generate();
        }
    };

    return createPortal(<ModalPortal><div className="fixed inset-0 z-[var(--z-modal)] flex items-start justify-center bg-black/40 pt-[12vh] px-4">
        <div
            ref={dialogRef}
            className="w-full max-w-xl rounded-xl border border-[var(--border-color)] bg-[var(--bg-primary)] text-[var(--text-primary)] shadow-2xl"
            role="dialog"
            aria-modal="true"
            aria-label={request.replacePage ? tr('editor.ai_edit_page', 'Edit with AI…') : tr('editor.ai_title', 'Generate with AI')}
        >
            <div className="flex items-center gap-2 border-b border-[var(--border-color)] px-4 py-3">
                <Sparkles size={18} className="text-[var(--gnosi-primary)]" />
                <span className="font-medium">{request.replacePage ? tr('editor.ai_edit_page', 'Edit with AI…') : tr('editor.ai_title', 'Generate with AI')}</span>
                <button
                    type="button"
                    onClick={handleClose}
                    className="ml-auto rounded p-1 text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]"
                    aria-label={tr('common.close', 'Close')}
                    data-autofocus={mode !== 'free' ? true : undefined}
                >
                    <X size={18} />
                </button>
            </div>

            <div className="p-4 space-y-3">
                <div className="flex flex-wrap gap-1.5">
                    {request.replacePage && [true, false].map(onlyBold => <button
                        key={String(onlyBold)}
                        type="button"
                        aria-pressed={boldOnly === onlyBold}
                        disabled={loading || applying}
                        className={`rounded-full border px-3 py-1 text-sm ${boldOnly === onlyBold
                            ? 'border-violet-500 bg-violet-500/10 text-violet-600 dark:text-violet-300'
                            : 'border-[var(--border-color)] text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'}`}
                        onClick={() => {
                            if (boldOnly === onlyBold) return;
                            setBoldOnly(onlyBold);
                            setPrompt(onlyBold ? boldPrompt : '');
                            setResult('');
                            setPassages(undefined);
                        }}
                    >
                        {onlyBold ? tr('editor.ai_bold_only', 'Bold only') : tr('editor.ai_other_format', 'Other formatting')}
                    </button>)}
                    {!request.replacePage && PRESETS.map((preset) => <button
                        key={preset.mode}
                        type="button"
                        onClick={() => {
                            setMode(preset.mode);
                            setResult('');
                        }}
                        className={`rounded-full border px-3 py-1 text-sm transition-colors ${mode === preset.mode
                            ? 'border-violet-500 bg-violet-500/10 text-violet-600 dark:text-violet-300'
                            : 'border-[var(--border-color)] text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'}`}
                    >
                        {tr(preset.labelKey, preset.labelFallback)}
                    </button>)}
                </div>

                {mode === 'translate' ? <input
                    type="text"
                    value={language}
                    onChange={(event) => {
                        setLanguage(event.target.value);
                    }}
                    placeholder={tr('editor.ai_language_placeholder', 'Target language (for example, English)')}
                    className="w-full rounded-lg border border-[var(--border-color)] bg-[var(--bg-secondary)] px-3 py-2 text-sm outline-none focus:border-violet-500"
                /> : null}

                <textarea
                    ref={inputRef}
                    data-autofocus={mode === 'free' ? true : undefined}
                    value={prompt}
                    onChange={(event) => {
                        setPrompt(event.target.value);
                    }}
                    onKeyDown={onCtrlEnter}
                    rows={3}
                    placeholder={needsPrompt
                        ? tr('editor.ai_prompt_placeholder', 'What would you like the AI to write?')
                        : tr('editor.ai_prompt_extra_placeholder', 'Additional instructions (optional)…')}
                    className="w-full resize-none rounded-lg border border-[var(--border-color)] bg-[var(--bg-secondary)] px-3 py-2 text-sm outline-none focus:border-violet-500"
                />

                {result ? <div className="max-h-64 overflow-auto rounded-lg border border-[var(--border-color)] bg-[var(--bg-secondary)] p-3 text-sm whitespace-pre-wrap">
                    {result}
                </div> : null}
            </div>

            <div className="flex items-center gap-2 border-t border-[var(--border-color)] px-4 py-3">
                {!result ? <button
                    type="button"
                    onClick={() => {
                        void generate();
                    }}
                    disabled={loading || (needsPrompt && !prompt.trim())}
                    className="btn-gnosi btn-gnosi-primary"
                >
                    {loading ? <BusySpinner size={16} /> : <Sparkles size={16} />}
                    {loading ? tr('editor.ai_generating', 'Generating…') : tr('editor.ai_generate', 'Generate')}
                </button> : <>
                    <button type="button" onClick={() => { void insert(); }} disabled={applying || loading} className="btn-gnosi btn-gnosi-primary">
                        <Check size={16} />
                        {request.replacePage ? tr('editor.ai_apply_edit', 'Apply edit') : tr('editor.ai_insert', 'Insert')}
                    </button>
                    <button
                        type="button"
                        onClick={() => {
                            void generate();
                        }}
                        disabled={loading}
                        className="inline-flex items-center gap-2 rounded-lg border border-[var(--border-color)] px-3 py-2 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] disabled:opacity-50"
                    >
                        {loading ? <BusySpinner size={16} /> : <RefreshCw size={16} />}
                        {tr('editor.ai_retry', 'Try again')}
                    </button>
                </>}
                <span className="ml-auto text-xs text-[var(--text-secondary)]">⌘↵</span>
            </div>
        </div>
    </div></ModalPortal>, document.body);
}


export default function AIGenerateModal(props: AIGenerateModalProps) {
    if (!props.request) return null;
    return <OpenAIGenerateModal {...props} request={props.request} />;
}

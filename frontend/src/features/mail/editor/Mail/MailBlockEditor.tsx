import {
    useCallback,
    useEffect,
    useRef,
    type ClipboardEvent,
    type DragEvent,
    type RefObject,
} from 'react';
import { mailSchema, noticeStyle, type MailEditor } from './mailSchema';
import { BlockNoteView } from '@blocknote/mantine';
import { blockTypeSelectItems, FormattingToolbar, FormattingToolbarController, GridSuggestionMenuController, SuggestionMenuController, useCreateBlockNote } from '@blocknote/react';
import type { Transaction } from '@tiptap/pm/state';
import '@blocknote/mantine/style.css';
import '@blocknote/core/fonts/inter.css';
import { useTranslation } from 'react-i18next';

import { resolveBlockNoteDictionary } from '../../../../shared/editor/locales/registry';
import { useTheme } from '../../../../shared/hooks/useTheme';
import { logError } from '../../../../shared/notifications/notifyError';
import { toast } from '../../../../shared/notifications/toast';
import { uploadVaultAsset } from '../../../../shared/api/vault-specialized';
import { quoteHeaderGap } from '../../mailQuotes';
import { linkBeforeCursor } from './mailAutoLink';
import { blockHasContent, exportMailHtml, parseMailHtml } from './mailBlockNoteAdapter';


interface MailBlockEditorProps {
    readonly autoFocus?: boolean;
    readonly editorRef?: RefObject<MailEditor | null>;
    readonly initialContent?: string;
    readonly minHeight?: string;
    readonly placeholder?: string;
    readonly onAttachFile?: (file: File) => void;
    readonly onChange?: (html: string) => void;
    readonly prependEmptyLines?: number;
}


// A slash or colon inside a URL must not let a suggestion menu consume Enter.
function atWordBoundary({ selection: { $from } }: Transaction): boolean {
    return !$from.parentOffset || /\s/.test(
        $from.parent.textBetween($from.parentOffset - 1, $from.parentOffset, ' ', ' '),
    );
}

async function uploadFileToVault(file: File): Promise<string> {
    return (await uploadVaultAsset(file)).url;
}


function MailFormattingToolbar() {
    const { t, i18n } = useTranslation();
    const items = blockTypeSelectItems(resolveBlockNoteDictionary(i18n.resolvedLanguage || i18n.language));
    const paragraph = items.find(item => item.type === 'paragraph');
    if (paragraph) items.splice(1, 0, {
        name: t('settings.accounts.signature_notice'),
        type: 'signatureNotice',
        icon: paragraph.icon,
    });
    return <FormattingToolbar blockTypeSelectItems={items} />;
}

export default function MailBlockEditor({
    initialContent,
    onChange,
    editorRef,
    minHeight = '200px',
    placeholder,
    onAttachFile,
    autoFocus = false,
    prependEmptyLines = 0,
}: MailBlockEditorProps) {
    const { t, i18n } = useTranslation();
    const locale = resolveBlockNoteDictionary(i18n.resolvedLanguage || i18n.language);
    const { effectiveTheme } = useTheme();
    const onAttachFileRef = useRef(onAttachFile);
    const initialContentRef = useRef(initialContent);
    const prependEmptyLinesRef = useRef(prependEmptyLines);

    useEffect(() => {
        onAttachFileRef.current = onAttachFile;
    }, [onAttachFile]);

    const editor = useCreateBlockNote({
        schema: mailSchema,
        dictionary: {
            ...locale,
            placeholders: { ...locale.placeholders, default: placeholder ?? locale.placeholders.default },
        },
        uploadFile: async (file: File): Promise<string> => {
            if (!file.type.startsWith('image/') && onAttachFileRef.current) {
                onAttachFileRef.current(file);
                toast(t('mail.file_attached', 'Attached: {{name}}', { name: file.name }), {
                    icon: '📎',
                });
                throw new Error('File redirected to attachments');
            }
            return uploadFileToVault(file);
        },
    });
    const lastContentRef = useRef(initialContent);

    useEffect(() => {
        const content = initialContentRef.current;
        if (content === undefined) return;
        const firstBlock = editor.document[0];
        if (!firstBlock || blockHasContent(firstBlock)) return;
        try {
            const blocks = parseMailHtml(editor, content || '');
            if (blocks.length === 0) return;
            editor.replaceBlocks(editor.document, blocks);
            const currentFirstBlock = editor.document[0];
            if (prependEmptyLinesRef.current > 0 && currentFirstBlock) {
                const emptyBlocks = Array.from(
                    { length: prependEmptyLinesRef.current },
                    () => ({ type: 'paragraph' as const, content: [] }),
                );
                editor.insertBlocks(emptyBlocks, currentFirstBlock, 'before');
            }
            lastContentRef.current = content;
            const cursorBlock = editor.document[0];
            if (cursorBlock) editor.setTextCursorPosition(cursorBlock, 'start');
        } catch (error) {
            logError('mail-block-editor.initial-content', error);
        }
    }, [editor]);

    useEffect(() => {
        if (editorRef) editorRef.current = editor;
    }, [editor, editorRef]);

    useEffect(() => {
        if (autoFocus && !editor.prosemirrorView.hasFocus()) editor.focus();
    }, [autoFocus, editor]);

    const insertFiles = useCallback(async (files: readonly File[]): Promise<void> => {
        for (const file of files) {
            if (file.type.startsWith('image/')) {
                try {
                    const url = await uploadFileToVault(file);
                    const position = editor.getTextCursorPosition();
                    editor.insertBlocks(
                        [{ type: 'image', props: { url, caption: '' } }],
                        position.block,
                        'after',
                    );
                } catch {
                    toast.error(t('mail.insert_image_error', 'Error inserting image'));
                }
            } else if (onAttachFile) {
                onAttachFile(file);
                toast(t('mail.file_attached', 'Attached: {{name}}', { name: file.name }), {
                    icon: '📎',
                });
            }
        }
    }, [editor, onAttachFile, t]);

    const handleDrop = useCallback((event: DragEvent<HTMLDivElement>): void => {
        if (!event.dataTransfer.types.includes('Files')) return;
        event.preventDefault();
        event.stopPropagation();
        void insertFiles(Array.from(event.dataTransfer.files));
    }, [insertFiles]);
    const handlePasteCapture = useCallback((event: ClipboardEvent<HTMLDivElement>): void => {
        if (!onAttachFile || event.clipboardData.files.length === 0) return;
        if (Array.from(event.clipboardData.types).includes('text/html')) return;
        event.preventDefault();
        event.stopPropagation();
        void insertFiles(Array.from(event.clipboardData.files));
    }, [insertFiles, onAttachFile]);
    const handleDragOver = useCallback((event: DragEvent<HTMLDivElement>): void => {
        if (event.dataTransfer.types.includes('Files')) event.preventDefault();
    }, []);

    return (
        <div
            className="mail-block-editor overflow-hidden rounded-2xl bg-[var(--bg-primary)] transition-all duration-300"
            onDragOver={handleDragOver}
            onDrop={handleDrop}
            onPasteCapture={handlePasteCapture}
            onKeyDownCapture={event => {
                if ((event.key === ' ' || event.key === 'Enter') && !event.nativeEvent.isComposing
                    && !event.metaKey && !event.ctrlKey && !event.altKey && !event.defaultPrevented
                    && editor.prosemirrorView.hasFocus()) linkBeforeCursor(editor);
            }}
            style={{ minHeight }}
        >
            <BlockNoteView
                editor={editor}
                onChange={() => {
                    if (!onChange) return;
                    const html = exportMailHtml(editor);
                    if (html === lastContentRef.current) return;
                    lastContentRef.current = html;
                    onChange(html);
                }}
                theme={effectiveTheme}
                formattingToolbar={false}
                slashMenu={false}
                emojiPicker={false}
            >
                <FormattingToolbarController formattingToolbar={MailFormattingToolbar} />
                <SuggestionMenuController
                    triggerCharacter="/"
                    shouldOpen={tr => atWordBoundary(tr) && !tr.selection.$from.parent.type.isInGroup('tableContent')}
                />
                <GridSuggestionMenuController
                    triggerCharacter=":"
                    columns={10}
                    minQueryLength={2}
                    shouldOpen={atWordBoundary}
                />
            </BlockNoteView>
            <style>{`
                .mail-block-editor .bn-editor {
                    padding: 0.75rem 1rem !important;
                    min-height: ${minHeight};
                    background: transparent !important;
                }
                .mail-block-editor .bn-container {
                    background: var(--bg-primary) !important;
                }
                .mail-block-editor .bn-main-content {
                    color: var(--text-primary) !important;
                    font-size: 0.9rem;
                    line-height: 1.5;
                }
                .mail-block-editor .bn-editor .bn-block-content:has(.ProseMirror-trailingBreak:only-child)::after {
                    color: var(--text-secondary) !important;
                }
                .mail-block-editor .bn-toolbar {
                    background: var(--bg-secondary) !important;
                    border-bottom: 1px solid var(--border-primary) !important;
                    color: var(--text-primary) !important;
                    padding: 4px !important;
                }
                .mail-block-editor {
                    --mail-quote-1: var(--gnosi-blue);
                    --mail-quote-2: #9333ea;
                    --mail-quote-3: var(--status-success, #059669);
                    --mail-quote-4: var(--status-warning, #d97706);
                }
                .mail-block-editor .bn-block:has(> [data-content-type="quote"]) {
                    --quote-current: var(--mail-quote-1);
                    --quote-next: var(--mail-quote-2);
                    --quote-third: var(--mail-quote-3);
                    --quote-fourth: var(--mail-quote-4);
                    border-left: 3px solid var(--quote-current);
                    padding-left: 12px;
                    margin: 8px 0;
                    overflow-wrap: anywhere;
                }
                .mail-block-editor .bn-block:has(> [data-content-type="quote"]) > .bn-block-group {
                    --mail-quote-1: var(--quote-next);
                    --mail-quote-2: var(--quote-third);
                    --mail-quote-3: var(--quote-fourth);
                    --mail-quote-4: var(--quote-current);
                    margin-left: 0;
                }
                .mail-block-editor .bn-block:has(> [data-content-type="quote"]) > .bn-block-group > .bn-block-outer::before {
                    content: none;
                }
                .mail-block-editor [data-content-type="quote"] blockquote {
                    color: var(--text-secondary);
                    border: 0 !important;
                    padding: 0 !important;
                    margin: 0;
                }
                .mail-block-editor [data-content-type="quote"] blockquote:has(strong ~ br ~ strong) {
                    margin-bottom: ${quoteHeaderGap};
                }
                .mail-block-editor [data-content-type="signatureNotice"] {
                    font-size: ${noticeStyle.fontSize};
                    line-height: ${noticeStyle.lineHeight};
                    color: ${effectiveTheme === 'dark' ? 'var(--text-secondary)' : noticeStyle.color};
                }
                .mail-block-editor a {
                    color: var(--gnosi-blue) !important;
                    text-decoration: underline !important;
                    cursor: pointer !important;
                }
            `}</style>
        </div>
    );
}

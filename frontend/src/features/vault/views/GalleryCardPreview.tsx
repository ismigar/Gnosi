import { useEffect, useRef, useState } from 'react';
import { ChevronDown, Columns2, ExternalLink, FileText, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { fetchVaultPagePreview, type VaultPagePreview } from '../../../shared/api/vaults';
import { getGalleryMarkdown, getGalleryPageUrl, openGalleryPageWindow, type GalleryPreviewNote } from './galleryCardPreviewUtils';
import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { browserDocumentBody, browserViewportSize, subscribeDocumentEvent, subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { createPanePortal } from '../../../shared/ui/createPanePortal';
import { VaultMarkdown } from '../../../shared/editor/VaultMarkdown';

interface GalleryOpenButtonProps {
    readonly inline?: boolean;
    readonly pageId?: string | null;
    readonly onOpen?: (pageId: string) => void;
    readonly onOpenParallel?: (pageId: string) => void;
    readonly onDelete?: () => void;
}

interface GalleryContentPreviewProps {
    readonly scrollMode?: 'card' | 'page';
    readonly idToTitle?: Record<string, string>;
    readonly note?: GalleryPreviewNote | null;
    readonly onNoteSelect?: (pageId?: string | null) => void;
    readonly onOpenParallel?: (pageId: string) => void;
}

interface LoadedGalleryContent {
    readonly markdown: string;
    readonly pageId: string;
}

function getFullPreviewMarkdown(preview: VaultPagePreview): string {
    if (preview.body_md) return preview.body_md;
    if ('content' in preview && typeof preview.content === 'string') {
        return preview.content;
    }
    return '';
}

function isCanceledRequest(error: unknown): boolean {
    if (typeof error !== 'object' || error === null) return false;
    const code = 'code' in error ? error.code : undefined;
    const name = 'name' in error ? error.name : undefined;
    return code === 'ERR_CANCELED' || name === 'CanceledError';
}

function cardMenuPosition(anchor: DOMRect) {
    const viewport = browserViewportSize();
    const width = Math.min(208, viewport.width - 16);
    const left = Math.max(8, Math.min(anchor.right - width, viewport.width - width - 8));
    const below = viewport.height - anchor.bottom - 12;
    if (below < 152 && anchor.top > viewport.height - anchor.bottom) {
        return { width, left, bottom: viewport.height - anchor.top + 4, maxHeight: anchor.top - 12 };
    }
    return { width, left, top: anchor.bottom + 4, maxHeight: below };
}

export function GalleryOpenButton({ inline, pageId, onOpen, onOpenParallel, onDelete }: GalleryOpenButtonProps) {
    const { t } = useTranslation();
    const [anchor, setAnchor] = useState<DOMRect | null>(null);
    const menuOpen = Boolean(anchor);
    const containerRef = useRef<HTMLDivElement>(null);
    const triggerRef = useRef<HTMLButtonElement>(null);
    const menuRef = useRef<HTMLDivElement>(null);
    const label = t('editor.open_in_new_tab', { defaultValue: 'Open in a new tab' });
    const moreLabel = t('views_header.more_actions', { defaultValue: 'More actions' });
    const parallelLabel = t('table.open_parallel', { defaultValue: 'Open in parallel' });
    const deleteLabel = t('common.delete', { defaultValue: 'Delete' });
    const hasMenuActions = Boolean((onOpenParallel && pageId) || onDelete);
    const position = inline ? 'ms-auto shrink-0' : 'absolute right-2 top-2 z-20';
    const touchSize = inline ? 'max-[769px]:size-[var(--control-height-touch)]' : '';

    const dismiss = (): void => {
        setAnchor(null);
        triggerRef.current?.focus({ preventScroll: true });
    };
    useModalKeyboard({ isOpen: menuOpen, onClose: dismiss, containerRef: menuRef, trapFocus: true });
    useEffect(() => {
        if (!menuOpen) return undefined;
        menuRef.current?.querySelector('button')?.focus({ preventScroll: true });
        const outside = (event: Event): void => {
            if (event.target instanceof Node && !menuRef.current?.contains(event.target)
                && !containerRef.current?.contains(event.target)) setAnchor(null);
        };
        const stopPointer = subscribeDocumentEvent('pointerdown', outside, true);
        const stopScroll = subscribeWindowEvent('scroll', outside, true);
        const stopResize = subscribeWindowEvent('resize', () => { setAnchor(null); });
        return () => { stopPointer(); stopScroll(); stopResize(); };
    }, [menuOpen]);

    const triggerOpenInNewTab = (): void => {
        if (onOpen && pageId) {
            onOpen(pageId);
        } else if (pageId) {
            openGalleryPageWindow(pageId);
        }
    };

    if (!hasMenuActions) {
        return (
            <a
                href={getGalleryPageUrl(pageId)}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={label}
                title={label}
                onClick={(event) => {
                    event.stopPropagation();
                    if (onOpen && pageId) {
                        event.preventDefault();
                        onOpen(pageId);
                    }
                }}
                className={`${position} ${touchSize} inline-flex h-7 w-7 items-center justify-center rounded-md bg-[var(--bg-primary)]/90 text-[var(--text-secondary)] transition hover:text-[var(--gnosi-primary)] hover:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[var(--gnosi-primary)]`}
            >
                <ExternalLink size={13} aria-hidden="true" />
            </a>
        );
    }

    return (
        <div
            ref={containerRef}
            onKeyDown={(event) => { event.stopPropagation(); }}
            className={`${position} flex`}
            onClick={(event) => { event.stopPropagation(); }}
            onMouseDown={(event) => { event.stopPropagation(); }}
        >
            <div className={`inline-flex h-7 ${inline ? 'max-[769px]:h-[var(--control-height-touch)]' : ''} items-center overflow-hidden rounded-md bg-[var(--bg-primary)]/90 text-[var(--text-secondary)] transition hover:opacity-100`}>
                <a
                    href={getGalleryPageUrl(pageId)}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={label}
                    title={label}
                    onClick={(event) => {
                        event.stopPropagation();
                        dismiss();
                        if (onOpen && pageId) {
                            event.preventDefault();
                            onOpen(pageId);
                        }
                    }}
                    className={`${touchSize} inline-flex h-full w-7 items-center justify-center transition hover:bg-[var(--bg-hover)] hover:text-[var(--gnosi-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[var(--gnosi-primary)]`}
                >
                    <ExternalLink size={13} aria-hidden="true" />
                </a>
                <button
                    type="button"
                    ref={triggerRef}
                    aria-label={moreLabel}
                    title={moreLabel}
                    aria-haspopup="menu"
                    aria-expanded={menuOpen}
                    onClick={(event) => {
                        event.stopPropagation();
                        setAnchor(menuOpen ? null : event.currentTarget.getBoundingClientRect());
                    }}
                    className={`${touchSize} inline-flex h-full w-6 items-center justify-center transition hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[var(--gnosi-primary)]`}
                >
                    <ChevronDown size={11} aria-hidden="true" />
                </button>
            </div>
            {anchor ? createPanePortal(
                <div
                    ref={menuRef}
                    role="menu"
                    aria-label={moreLabel}
                    style={cardMenuPosition(anchor)}
                    onKeyDown={(event) => {
                        if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
                        event.preventDefault();
                        const items = [...event.currentTarget.querySelectorAll('button')];
                        const index = items.findIndex(item => item === event.target);
                        items[(index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]?.focus();
                    }}
                    className="fixed z-[var(--z-popover)] overflow-y-auto rounded-md border border-[var(--border-primary)] bg-[var(--bg-primary)] py-1 shadow-lg"
                >
                    <button
                        type="button"
                        role="menuitem"
                        onClick={() => {
                            dismiss();
                            triggerOpenInNewTab();
                        }}
                        className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                    >
                        <ExternalLink size={13} aria-hidden="true" />
                        <span>{label}</span>
                    </button>
                    {onOpenParallel && pageId ? (
                        <button
                            type="button"
                            role="menuitem"
                            onClick={() => {
                                dismiss();
                                onOpenParallel(pageId);
                            }}
                            className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]"
                        >
                            <Columns2 size={13} aria-hidden="true" />
                            <span>{parallelLabel}</span>
                        </button>
                    ) : null}
                    {onDelete ? (
                        <>
                            <div className="my-1 border-t border-[var(--border-primary)]" role="separator" />
                            <button
                                type="button"
                                role="menuitem"
                                onClick={() => {
                                    dismiss();
                                    onDelete();
                                }}
                                className="flex w-full items-center gap-2 px-3 py-1.5 text-left text-xs text-red-600 hover:bg-red-500/10 dark:text-red-400"
                            >
                                <Trash2 size={13} aria-hidden="true" />
                                <span>{deleteLabel}</span>
                            </button>
                        </>
                    ) : null}
                </div>,
                browserDocumentBody(),
            ) : null}
        </div>
    );
}

export function GalleryContentPreview({
    scrollMode = 'card',
    note,
    idToTitle = {},
    onNoteSelect,
    onOpenParallel,
}: GalleryContentPreviewProps) {
    const { t } = useTranslation();
    const previewRef = useRef<HTMLDivElement>(null);
    const fallbackMarkdown = getGalleryMarkdown(note);
    const [visiblePageId, setVisiblePageId] = useState<string | null>(null);
    const [fullContent, setFullContent] = useState<LoadedGalleryContent | null>(null);
    const pageId = note?.id || null;
    const markdown = fullContent?.pageId === pageId
        ? fullContent.markdown
        : fallbackMarkdown;

    useEffect(() => {
        const element = previewRef.current;
        if (!pageId || !element) return undefined;
        if (typeof IntersectionObserver === 'undefined') {
            const timer = window.setTimeout(() => {
                setVisiblePageId(pageId);
            }, 0);
            return () => {
                window.clearTimeout(timer);
            };
        }

        const observer = new IntersectionObserver((entries) => {
            if (entries.some((entry) => entry.isIntersecting)) {
                setVisiblePageId(pageId);
                observer.disconnect();
            }
        }, { rootMargin: '160px' });
        observer.observe(element);
        return () => {
            observer.disconnect();
        };
    }, [pageId]);

    useEffect(() => {
        if (!pageId || visiblePageId !== pageId || fullContent?.pageId === pageId) return undefined;
        const controller = new AbortController();
        void fetchVaultPagePreview(pageId, { full: true }, controller.signal).then((preview) => {
            const fullMarkdown = getFullPreviewMarkdown(preview);
            if (fullMarkdown) {
                setFullContent({ pageId, markdown: getGalleryMarkdown({ body_md: fullMarkdown }) });
            }
        }).catch((error: unknown) => {
            if (!isCanceledRequest(error)) {
                // The summary remains usable when the lazy full-content request fails.
            }
        });
        return () => {
            controller.abort();
        };
    }, [fullContent?.pageId, pageId, visiblePageId]);

    return (
        <div
            ref={previewRef}
            tabIndex={0}
            aria-label={t('common.gallery_content_preview', { defaultValue: 'Page content preview' })}
            data-gallery-content-source={fullContent?.pageId === pageId ? 'full' : 'summary'}
            onClick={(event) => {
                event.stopPropagation();
            }}
            onKeyDown={(event) => {
                if (['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '].includes(event.key)) {
                    event.stopPropagation();
                }
            }}
            className={`gallery-card-preview ${scrollMode === 'page' ? 'overflow-x-clip text-sm' : 'h-full overflow-x-hidden overflow-y-auto overscroll-contain text-xs custom-scrollbar'} rounded-md px-1 leading-relaxed text-[var(--text-secondary)] outline-none focus-visible:ring-1 focus-visible:ring-[var(--gnosi-primary)] feed-md break-words [overflow-wrap:anywhere] [&_*]:max-w-full [&_h1]:text-base [&_h2]:text-sm [&_h3]:text-xs [&_img]:max-h-40 [&_img]:object-contain [&_pre]:whitespace-pre-wrap [&_pre]:break-words [&_pre]:[overflow-wrap:anywhere] [&_code]:whitespace-pre-wrap [&_code]:break-words [&_code]:[overflow-wrap:anywhere] [&_code]:overflow-x-hidden [&_table]:table [&_table]:w-full [&_table]:table-fixed [&_th]:break-words [&_td]:break-words`}
        >
            {markdown ? (
                <VaultMarkdown
                    md={markdown}
                    imageTitle={note?.title ? String(note.title) : ''}
                    idToTitle={idToTitle}
                    onActivate={() => onNoteSelect?.(note?.id)}
                    onOpenInCurrentTab={onOpenParallel || onNoteSelect}
                    onOpenInNewTab={openGalleryPageWindow}
                    onOpenParallel={onOpenParallel}
                />
            ) : (
                <div className="flex h-full items-center justify-center text-[var(--text-tertiary)] opacity-40">
                    <FileText size={24} strokeWidth={1.5} aria-hidden="true" />
                </div>
            )}
        </div>
    );
}

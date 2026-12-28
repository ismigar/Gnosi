import { useEffect, useRef, useState } from 'react';
import { Link as LinkIcon, Pencil, Plus, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { toAssetPreviewUrl, toServedAssetUrl } from '../../../shared/resources/fileResource';
import { ImageHoverPreview } from '../../../shared/ui/previews/ImageHoverPreview';

import { attachmentActionClass, attachmentAddClass, attachmentLabelClass, attachmentListClass, attachmentRemoveClass, attachmentRowClass } from './attachmentFieldStyles';
import { readUrlField, storeUrlField, type StoredUrls } from './urlFieldValues';

function safeFieldHref(value: string): string {
    for (const char of value) {
        const code = char.charCodeAt(0);
        if (code < 32 || code === 127 || char === '\\') return '';
    }
    if (/^(?:(?:\.\.?\/)?Assets\/|\/api\/vault\/(?:assets|local-file)\/)/u.test(value)) {
        return toServedAssetUrl(value);
    }
    if (/\s/u.test(value)) return '';
    try {
        const url = new URL(value);
        return ['http:', 'https:', 'mailto:', 'tel:', 'ftp:'].includes(url.protocol) ? value : '';
    } catch {
        return '';
    }
}

function UrlLink({ value, field, thumbnail = false, attachment = false }: { value: string; field: string; thumbnail?: boolean; attachment?: boolean }) {
    const href = safeFieldHref(value);
    if (!href) return <span className="min-w-0 flex-1 truncate" title={value}>{value}</span>;
    const image = toAssetPreviewUrl(value);
    if (image && thumbnail) return <ImageHoverPreview src={image} alt={field} href={href} />;
    const link = <a href={href} target="_blank" rel="noopener noreferrer" title={value}
        onClick={event => { event.stopPropagation(); }}
        className={`gnosi-content-link ${attachment ? attachmentLabelClass : 'flex min-w-0 items-center gap-1 text-[var(--gnosi-primary)] hover:underline'}`}>
        {!attachment && <LinkIcon size={12} aria-hidden="true" />}<span className="truncate">{value}</span>
    </a>;
    return image ? (
        <ImageHoverPreview src={image} alt={field} className={attachment ? 'flex min-w-0 flex-1 items-center' : undefined}>
            {link}
        </ImageHoverPreview>
    ) : link;
}

export function UrlFieldValue({ value, field, thumbnail = false, detail = false }: {
    value: unknown; field: string; thumbnail?: boolean; detail?: boolean;
}) {
    if (detail) return <div className={attachmentListClass}>
        {readUrlField(value).map(url => <div key={url} className={attachmentRowClass}>
            <LinkIcon size={13} className="shrink-0 text-[var(--gnosi-primary)]" aria-hidden="true" />
            <UrlLink value={url} field={field} attachment />
        </div>)}
    </div>;
    return <span className="flex min-w-0 flex-col gap-1 text-xs">
        {readUrlField(value).map(url => <UrlLink key={url} value={url} field={field} thumbnail={thumbnail} />)}
    </span>;
}

interface UrlFieldEditorProps {
    value: unknown;
    field: string;
    onChange: (value: StoredUrls) => boolean | undefined | Promise<boolean | undefined>;
    initialDraft?: string;
    autoFocus?: boolean;
    onExit?: () => void;
}

export function UrlFieldEditor({ value, field, onChange, initialDraft = '', autoFocus = false, onExit }: UrlFieldEditorProps) {
    const links = readUrlField(value);
    const { t } = useTranslation();
    const [draft, setDraft] = useState(initialDraft);
    const [composerOpen, setComposerOpen] = useState(Boolean(initialDraft));
    const [editing, setEditing] = useState<string | null>(null);
    const [error, setError] = useState('');
    const [saving, setSaving] = useState(false);
    const input = useRef<HTMLInputElement>(null);
    const pending = useRef(false);
    const addButton = useRef<HTMLButtonElement>(null);
    useEffect(() => {
        if (composerOpen) input.current?.focus({ preventScroll: true });
        else if (autoFocus) addButton.current?.focus({ preventScroll: true });
    }, [autoFocus, composerOpen]);
    const reset = () => {
        setEditing(null); setDraft(''); setError(''); setComposerOpen(false);
        addButton.current?.focus({ preventScroll: true });
    };
    const persist = async (next: string[]) => {
        if (pending.current) return false;
        pending.current = true;
        setSaving(true);
        try {
            // Keep the historic scalar representation for zero/one URL.
            const accepted = await onChange(storeUrlField(next)) !== false;
            if (!accepted) setError(t('common.status.error_saving'));
            return accepted;
        } catch {
            setError(t('common.status.error_saving'));
            return false;
        } finally {
            pending.current = false;
            setSaving(false);
        }
    };
    const submit = async () => {
        const next = draft.trim();
        if (!next || pending.current) return;
        if (!safeFieldHref(next)) { setError(t('editor.url_field_invalid')); return; }
        if (links.includes(next) && next !== editing) { setError(t('editor.url_field_duplicate')); return; }
        const updated = editing ? links.map(url => url === editing ? next : url) : [...links, next];
        if (await persist(updated)) reset();
    };
    const addTitle = t('editor.url_field_add');
    return <div className={attachmentListClass} onClick={event => { event.stopPropagation(); }}>
        {links.map(url => <div key={url} className={attachmentRowClass}>
            <LinkIcon size={13} className="shrink-0 text-[var(--gnosi-primary)]" aria-hidden="true" />
            <UrlLink value={url} field={field} attachment />
            <button type="button" className={attachmentActionClass} disabled={saving}
                title={t('editor.url_field_edit', { url })} aria-label={t('editor.url_field_edit', { url })} onClick={() => {
                    setEditing(url); setDraft(url); setError(''); setComposerOpen(true);
                    input.current?.focus({ preventScroll: true });
                }}><Pencil size={13} aria-hidden="true" /></button>
            <button type="button" className={attachmentRemoveClass} disabled={saving}
                title={t('editor.url_field_remove', { url })} aria-label={t('editor.url_field_remove', { url })} onClick={() => {
                    void persist(links.filter(item => item !== url)).then(success => {
                        if (success && editing === url) reset();
                    });
                }}><X size={13} aria-hidden="true" /></button>
        </div>)}
        <button ref={addButton} type="button" className={attachmentAddClass} title={addTitle} aria-label={addTitle}
            aria-expanded={composerOpen} disabled={saving} onClick={() => {
                setEditing(null); setDraft(''); setError(''); setComposerOpen(true);
                input.current?.focus({ preventScroll: true });
            }} onKeyDown={event => {
                if (event.key === 'Escape' && onExit) { event.stopPropagation(); onExit(); }
            }}>
            <Plus size={15} aria-hidden="true" />
        </button>
        {composerOpen && <div className={attachmentRowClass}>
            <input ref={input} aria-label={field} aria-invalid={Boolean(error)} type="text" inputMode="url"
                readOnly={saving} value={draft} placeholder="https://…"
                className="min-w-0 flex-1 bg-transparent px-1 py-1 text-sm"
                onChange={event => { setDraft(event.currentTarget.value); setError(''); }}
                onKeyDown={event => {
                    if (event.key === 'Enter') { event.preventDefault(); event.stopPropagation(); void submit(); }
                    if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); if (!pending.current) reset(); }
                }} />
            <button type="button" disabled={saving} className={attachmentActionClass} onClick={reset}>{t('common.cancel')}</button>
            <button type="button" disabled={saving || !draft.trim()} className={attachmentActionClass} aria-busy={saving}
                onClick={() => { void submit(); }}>{t('common.save')}</button>
        </div>}
        {error && <span role="alert" className="text-xs text-[var(--text-secondary)]">{error}</span>}
    </div>;
}

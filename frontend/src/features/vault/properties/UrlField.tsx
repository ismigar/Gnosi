import { useEffect, useRef, useState } from 'react';
import { Link as LinkIcon, Pencil, Plus, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { toAssetPreviewUrl, toServedAssetUrl } from '../../../shared/resources/fileResource';
import { ImageHoverPreview } from '../../../shared/ui/previews/ImageHoverPreview';

import { readUrlField, storeUrlField, type StoredUrls } from './urlFieldValues';
export { readUrlField } from './urlFieldValues';

function safeFieldHref(value: string): string {
    if (/[\u0000-\u001f\u007f\\]/u.test(value)) return '';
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

function UrlLink({ value, field, thumbnail = false }: { value: string; field: string; thumbnail?: boolean }) {
    const href = safeFieldHref(value);
    if (!href) return <span className="truncate" title={value}>{value}</span>;
    const image = toAssetPreviewUrl(value);
    if (image && thumbnail) return <ImageHoverPreview src={image} alt={field} href={href} />;
    const link = <a href={href} target="_blank" rel="noopener noreferrer" title={value}
        onClick={event => { event.stopPropagation(); }}
        className="flex min-w-0 items-center gap-1 text-[var(--gnosi-primary)] hover:underline">
        <LinkIcon size={12} aria-hidden="true" /><span className="truncate">{value}</span>
    </a>;
    return image ? <ImageHoverPreview src={image} alt={field}>{link}</ImageHoverPreview> : link;
}

export function UrlFieldValue({ value, field, thumbnail = false }: { value: unknown; field: string; thumbnail?: boolean }) {
    return <span className="flex min-w-0 flex-col gap-1 text-xs">
        {readUrlField(value).map(url => <UrlLink key={url} value={url} field={field} thumbnail={thumbnail} />)}
    </span>;
}

interface UrlFieldEditorProps {
    value: unknown;
    field: string;
    onChange: (value: StoredUrls) => boolean | void | Promise<boolean | void>;
    initialDraft?: string;
    autoFocus?: boolean;
    onExit?: () => void;
}

export function UrlFieldEditor({ value, field, onChange, initialDraft = '', autoFocus = false, onExit }: UrlFieldEditorProps) {
    const links = readUrlField(value);
    const { t } = useTranslation();
    const [draft, setDraft] = useState(initialDraft);
    const [editing, setEditing] = useState<string | null>(null);
    const [error, setError] = useState('');
    const [saving, setSaving] = useState(false);
    const input = useRef<HTMLInputElement>(null);
    const pending = useRef(false);
    useEffect(() => { if (autoFocus) input.current?.focus({ preventScroll: true }); }, [autoFocus]);
    const reset = () => { setEditing(null); setDraft(''); setError(''); };
    const persist = async (next: string[]) => {
        if (pending.current) return false;
        pending.current = true;
        setSaving(true);
        try {
            // Keep the historic scalar representation for zero/one URL.
            return await onChange(storeUrlField(next)) !== false;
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
        if (await persist(updated)) { reset(); input.current?.focus({ preventScroll: true }); }
    };
    return <div className="flex w-full min-w-0 flex-col gap-1 py-1 text-sm" onClick={event => { event.stopPropagation(); }}>
        {links.map(url => <div key={url} className="flex min-w-0 items-center gap-1">
            <div className="min-w-0 flex-1"><UrlLink value={url} field={field} /></div>
            <button type="button" aria-disabled={saving} aria-label={t('editor.url_field_edit', { url })} onClick={() => {
                if (pending.current) return;
                setEditing(url); setDraft(url); setError(''); input.current?.focus({ preventScroll: true });
            }}><Pencil size={13} aria-hidden="true" /></button>
            <button type="button" aria-disabled={saving} aria-label={t('editor.url_field_remove', { url })} onClick={() => {
                void persist(links.filter(item => item !== url)).then(success => {
                    if (success && editing === url) reset();
                    if (success) input.current?.focus({ preventScroll: true });
                });
            }}><X size={15} aria-hidden="true" /></button>
        </div>)}
        <div className="flex min-w-0 items-center gap-1">
            <input ref={input} aria-label={field} aria-invalid={Boolean(error)} type="text" inputMode="url"
                readOnly={saving} value={draft} placeholder="https://…"
                className="min-w-0 flex-1 rounded bg-[var(--bg-secondary)] px-2 py-1 text-sm"
                onChange={event => { setDraft(event.currentTarget.value); setError(''); }}
                onKeyDown={event => {
                    if (event.key === 'Enter') { event.preventDefault(); event.stopPropagation(); void submit(); }
                    if (event.key === 'Escape') {
                        event.preventDefault(); event.stopPropagation();
                        if (editing || draft) reset(); else onExit?.();
                    }
                }} />
            {editing && <button type="button" aria-disabled={saving} onClick={reset}>{t('common.cancel')}</button>}
            <button type="button" disabled={!draft.trim()} aria-busy={saving} onMouseDown={event => { event.preventDefault(); }} onClick={() => { void submit(); }}
                aria-label={t(editing ? 'common.save' : 'editor.url_field_add')}>
                {editing ? t('common.save') : <Plus size={16} aria-hidden="true" />}
            </button>
        </div>
        {error && <span role="alert" className="text-xs text-[var(--text-secondary)]">{error}</span>}
    </div>;
}

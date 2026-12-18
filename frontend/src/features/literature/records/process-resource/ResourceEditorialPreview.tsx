import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { fetchEditorialPreview, type EditorialPreview, type EditorialPreviewNote } from '../../../../shared/api/resource-processing';
import { BusySpinner } from '../../../../shared/ui/loading/ActivityIndicator';

function Entry({ note }: { readonly note: EditorialPreviewNote }) {
    const { t } = useTranslation();
    return <article className="space-y-1">
        <h4 className="font-semibold">{note.title}</h4>
        <p className="text-[var(--text-secondary)]">
            {note.references.filter(ref => Boolean(ref.page)).map(ref => t('llm_wiki.editorial_preview_ref', {
                page: ref.page, paragraph: ref.paragraph ?? '–',
            })).join(' · ')}
        </p>
        <p className="whitespace-pre-wrap break-words">{note.body}</p>
    </article>;
}

export function ResourceEditorialPreview({ resourceId, tableId }: {
    readonly resourceId: string; readonly tableId: string;
}) {
    const { t } = useTranslation();
    const [preview, setPreview] = useState<EditorialPreview | null>(null);
    const [busy, setBusy] = useState(false);
    const [error, setError] = useState(false);

    async function open(): Promise<void> {
        setBusy(true);
        setError(false);
        try {
            setPreview(await fetchEditorialPreview(resourceId, tableId));
        } catch {
            setError(true);
        } finally {
            setBusy(false);
        }
    }

    return <section className="space-y-3 rounded-lg border border-[var(--border-primary)] p-3 text-xs" aria-label={t('llm_wiki.editorial_preview_title')}>
        <button type="button" className="px-3 py-2 rounded-md border border-[var(--border-primary)] font-bold"
            disabled={busy} onClick={() => { if (preview) setPreview(null); else void open(); }}>
            {preview ? t('llm_wiki.editorial_preview_hide') : t('llm_wiki.editorial_preview_title')}
        </button>
        {busy && <p className="flex items-center gap-2" role="status"><BusySpinner size={14} />{t('llm_wiki.editorial_preview_loading')}</p>}
        {error && <p role="alert">{t('llm_wiki.editorial_preview_error')}</p>}
        {preview && <div className="space-y-3">
            <p>{t('llm_wiki.editorial_preview_intro', { total: preview.published })}</p>
            <details open>
                <summary className="cursor-pointer font-semibold">{t('llm_wiki.editorial_preview_compare', { total: preview.groups.length })}</summary>
                <ol className="space-y-2 mt-2">
                    {preview.groups.map(group => <li key={group.notes.map(note => note.id).join(':')}>
                        <details className="rounded border border-[var(--border-primary)] p-2">
                            <summary className="cursor-pointer">
                                <strong>{t(`llm_wiki.editorial_preview_kind_${group.kind}`)}</strong>{': '}
                                {group.notes.map(note => note.title).join(' / ')}
                            </summary>
                            <div className="space-y-2 mt-2">{group.notes.map(note => <Entry key={note.id} note={note} />)}</div>
                        </details>
                    </li>)}
                </ol>
            </details>
            <details>
                <summary className="cursor-pointer font-semibold">{t('llm_wiki.editorial_preview_keep', { total: preview.keep.length })}</summary>
                <ul className="space-y-1 mt-2">{preview.keep.map(note => <li key={note.id}>{note.title}</li>)}</ul>
            </details>
            <details>
                <summary className="cursor-pointer font-semibold">{t('llm_wiki.editorial_preview_excluded', { total: preview.excluded.length })}</summary>
                <ul className="space-y-2 mt-2">{preview.excluded.map(note => <li key={note.id}>
                    <strong>{note.title}</strong>{': '}{t(`llm_wiki.editorial_preview_${note.reason}`)}
                </li>)}</ul>
            </details>
            <details>
                <summary className="cursor-pointer font-semibold">{t('llm_wiki.editorial_preview_pending', { total: preview.pending_passages.length })}</summary>
                <ul className="space-y-2 mt-2">{preview.pending_passages.map((passage, i) => <li key={`${passage.page ?? ''}:${passage.paragraph ?? ''}:${String(i)}`}>
                    <h4 className="font-semibold">{t('llm_wiki.editorial_preview_ref', { page: passage.page ?? '–', paragraph: passage.paragraph ?? '–' })}</h4>
                    <blockquote>{passage.excerpt}</blockquote>
                    <p className="break-words">{passage.reason}</p>
                </li>)}</ul>
            </details>
        </div>}
    </section>;
}

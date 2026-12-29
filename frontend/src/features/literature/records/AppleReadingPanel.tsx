import { readerFile, valid } from '../../../shared/resources/appleReading';
import { openFileResource } from '../../../shared/resources/fileResourceOpen';
import { BookOpen, ExternalLink } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { readAppleBook, type AppleReading, type ReadingResult } from '../../../shared/api/apple-books';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { assertLiteraturePdfScope } from '../workspace/literaturePdf';
import './AppleReadingPanel.css';

interface ReadingProps {
    readonly pageId: string;
    readonly tableId: string;
    readonly source: string;
    readonly library?: unknown;
    readonly stored: unknown;
    readonly editable: boolean;
    readonly onSave: (name: string, value: unknown) => void;
}

export function AppleReadingPanel(props: ReadingProps) {
    const scope = useRequestContext();
    return <ReadingPanel {...props} key={JSON.stringify([scope, props.pageId, props.tableId, props.source])} />;
}

function ReadingPanel({ pageId, tableId, library, stored, editable, onSave }: ReadingProps) {
    const { t } = useTranslation();
    const scope = useRequestContext();
    const [busy, setBusy] = useState<'preview' | 'open' | null>(null);
    const [status, setStatus] = useState<ReadingResult['status'] | 'error' | null>(null);
    const [preview, setPreview] = useState<AppleReading | null>(null);
    const saved = valid(stored) ? stored : null;
    const native = Boolean(window.electronAPI) && /Macintosh|MacIntel/u.test(navigator.userAgent);
    const reading = preview ?? saved;
    const notes = reading?.annotations;
    const progress = reading?.progress;
    const controls = native && editable;
    if (!controls && !saved && !readerFile(library)) return null;

    async function request(action: 'preview' | 'open') {
        setBusy(action);
        setStatus(null);
        if (action === 'preview') setPreview(null);
        try {
            assertLiteraturePdfScope(scope);
            const response = await readAppleBook({ page_id: pageId, table_id: tableId, action }, scope);
            assertLiteraturePdfScope(scope);
            if (response.status === 'ready' && valid(response.snapshot)) {
                if (saved && response.snapshot.asset !== saved.asset) {
                    setStatus('changed');
                    return;
                }
                setPreview(response.snapshot);
            }
            setStatus(response.status);
        } catch { setStatus('error'); }
        finally { setBusy(null); }
    }

    function save() {
        if (!preview || !controls || (saved && saved.asset !== preview.asset)) return;
        try {
            assertLiteraturePdfScope(scope);
            onSave('apple_books_reading', {
                asset: preview.asset,
                progress: preview.progress ?? saved?.progress ?? null,
                finished: preview.finished ?? saved?.finished ?? null,
                annotations: preview.annotations ?? saved?.annotations ?? null,
            });
            setPreview(null);
            setStatus(null);
        } catch { setStatus('error'); }
    }

    return <section className="apple-reading" aria-label={t('apple_books.title')}>
        <div className="apple-reading-row">
            <BookOpen size={16} /><strong>{t('apple_books.title')}</strong>
            {reading && <span>{reading.finished && t('apple_books.finished')}
                {progress != null && <> <progress value={progress} max={1} aria-label={t('apple_books.progress')} /> {Math.round(progress * 100)}%</>}
            </span>}
            {readerFile(library) && <button type="button" className="btn-gnosi btn-gnosi-primary"
                onClick={() => { openFileResource(library); }}>{t('apple_books.local_reader')}</button>}
            {controls && <>
                <button type="button" className="btn-gnosi btn-gnosi-secondary" disabled={Boolean(busy)}
                    onClick={() => { void request('open'); }}><ExternalLink size={14} />{t('apple_books.open')}</button>
                <RefreshButton disabled={Boolean(busy)} loading={busy === 'preview'} label={t('apple_books.preview')}
                    onClick={() => { void request('preview'); }} />
            </>}
        </div>
        {!preview && controls && !saved && !status && <p>{t('apple_books.hint')}</p>}
        {status && status !== 'ready' && status !== 'opened' && <p role="alert">{t(`apple_books.read.${status}`)}</p>}
        {preview && <p>{t('apple_books.privacy')}</p>}
        {preview && notes === null && <p role="status">{t('apple_books.partial')}</p>}
        {notes && <details key={preview ? 'preview' : 'stored'} open={Boolean(preview)}>
            <summary>{t('apple_books.annotations', { total: notes.length })}</summary>
            <div className="apple-reading-list">
                {notes.map(item => <article key={item.key}>
                    {item.quote && <blockquote>{item.quote}</blockquote>}
                    {item.note && <p>{item.note}</p>}
                    {item.location && <small>{item.location}</small>}
                </article>)}
            </div>
        </details>}
        {preview && controls && <div className="apple-reading-row">
            <button type="button" className="btn-gnosi btn-gnosi-secondary" onClick={() => { setPreview(null); setStatus(null); }}>
                {t('common.cancel')}</button>
            <button type="button" disabled={Boolean(busy)} className="btn-gnosi btn-gnosi-primary" onClick={save}>
                {t('apple_books.sync')}</button>
        </div>}
    </section>;
}

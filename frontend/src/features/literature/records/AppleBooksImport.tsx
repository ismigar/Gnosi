import { BookOpen, X } from 'lucide-react';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { appleBooks, type AppleBook, type BooksSelection } from '../../../shared/api/apple-books';
import { currentRequestContext } from '../../../shared/api/request-context';
import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { ModalPortal } from '../../../shared/ui/ModalPortal';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';
import { assertLiteraturePdfScope } from '../workspace/literaturePdf';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { setSyncTable, syncTable } from './appleReadingSync';
import { channels, configure, enabled, onlyPending, setOnlyPending } from './appleArrivals';
import './AppleBooksImport.css';

interface Props {
    readonly tableId: string;
    readonly onImported?: () => void;
    readonly className?: string;
}

export function AppleBooksImport(props: Props) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    if (!window.electronAPI || !/Macintosh|MacIntel/u.test(navigator.userAgent)) return null;
    return <>
        <button type="button" className={props.className} onClick={() => { setOpen(true); }}>
            <BookOpen size={15} />{t('apple_books.title')}
        </button>
        {open && <BooksDialog key={props.tableId} {...props} close={() => { setOpen(false); }} />}
    </>;
}

function BooksDialog({ tableId, close, onImported }: Props & { readonly close: () => void }) {
    const { t } = useTranslation();
    const ref = useRef<HTMLDivElement>(null);
    const [scope] = useState(currentRequestContext);
    const [automatic, setAutomatic] = useState(() => syncTable(scope) === tableId);
    const [pending, setPending] = useState(() => onlyPending(scope));
    const [options, setOptions] = useState(() => ({
        files: enabled(scope, tableId, 'files'), purchases: enabled(scope, tableId, 'purchases'),
    }));
    const [books, setBooks] = useState<AppleBook[]>([]);
    const [selected, setSelected] = useState<string[]>([]);
    const [mode, setMode] = useState<BooksSelection['mode']>('auto');
    const [catalog, setCatalog] = useState(false);
    const [covers, setCovers] = useState(true);
    const [download, setDownload] = useState(false);
    const [search, setSearch] = useState('');
    const [busy, setBusy] = useState<'scan' | 'import' | 'configure' | null>('scan');
    const [message, setMessage] = useState('');
    const [error, setError] = useState(false);
    const importing = busy === 'import' || busy === 'configure';
    useModalKeyboard({ isOpen: true, containerRef: ref, trapFocus: true, onClose: close, closeOnEscape: !importing });

    const scan = useCallback(async (signal?: AbortSignal) => {
        try {
            assertLiteraturePdfScope(scope);
            const rows = await appleBooks({ table_id: tableId, mode: 'auto', download: false, covers: false, catalog }, scope, signal);
            assertLiteraturePdfScope(scope);
            if (!signal?.aborted) setBooks(rows.sort((a, b) => a.title.localeCompare(b.title)));
        } catch {
            if (!signal?.aborted) { setBooks([]); setError(true); }
        } finally {
            if (!signal?.aborted) setBusy(null);
        }
    }, [scope, tableId, catalog]);
    useEffect(() => {
        const controller = new AbortController();
        void Promise.resolve().then(() => controller.signal.aborted ? undefined : scan(controller.signal));
        return () => { controller.abort(); };
    }, [scan]);

    function selectable(book: AppleBook) {
        if (book.duplicate || book.outcome === 'changed') return false;
        if (mode === 'reference' || book.status === 'local') return true;
        if (book.status === 'unavailable') return false;
        return mode === 'auto' || (book.status === 'cloud' && download);
    }
    async function change(channel: typeof channels[number]) {
        setBusy('configure');
        setError(false);
        setMessage('');
        try {
            const active = !options[channel];
            if (await configure(scope, tableId, channel, active)) setOptions({ ...options, [channel]: active });
            else setError(true);
        } catch { setError(true); }
        finally { setBusy(null); }
    }

    const filtered = pending ? books.filter(book => !book.duplicate) : books;
    const visible = filtered.filter(book => [book.title, book.author, book.kind].join(' ').toLocaleLowerCase()
        .includes(search.trim().toLocaleLowerCase()));
    const available = visible.filter(selectable).map(book => book.source);
    const chosen = books.filter(book => selected.includes(book.source) && selectable(book));
    const all = available.length > 0 && available.every(id => selected.includes(id));
    const toggle = (ids: string[], remove: boolean) => {
        setSelected(prev => remove ? prev.filter(id => !ids.includes(id)) : [...new Set([...prev, ...ids])]);
    };

    async function submit() {
        if (busy || !chosen.length) return;
        setBusy('import');
        setError(false);
        setMessage('');
        try {
            assertLiteraturePdfScope(scope);
            const rows = await appleBooks({ table_id: tableId, selected: chosen.map(b => b.source),
                mode, covers, ...(catalog ? { catalog } : {}), download: mode !== 'reference' && download }, scope);
            assertLiteraturePdfScope(scope);
            const results = new Map(rows.map(row => [row.source, row]));
            const count = (outcome: AppleBook['outcome']) => rows.filter(row => row.outcome === outcome).length;
            setBooks(prev => prev.map(book => {
                const row = results.get(book.source);
                return row ? { ...book, outcome: row.outcome, duplicate: ['reference', 'copied', 'duplicate'].includes(row.outcome) } : book;
            }));
            setSelected([]);
            setMessage(t('apple_books.result', { copies: count('copied'), references: count('reference'),
                duplicates: count('duplicate'), failures: count('failed') + count('changed') }));
            if (count('copied') + count('reference')) {
                if (syncTable(scope) === tableId) emitAppEvent('gnosi:apple-books-sync');
                onImported?.();
            }
        } catch { setError(true); }
        finally { setBusy(null); }
    }

    return <ModalPortal><div className="apple-books-overlay">
        <div className="apple-books" ref={ref} role="dialog" aria-modal="true" aria-label={t('apple_books.title')}>
            <header><BookOpen size={20} /><strong>{t('apple_books.title')}</strong>
                <RefreshButton loading={busy === 'scan'} disabled={importing} onClick={() => {
                    setBusy('scan'); setError(false); setMessage(''); setSelected([]); void scan();
                }} />
                <button type="button" aria-label={t('common.close')} disabled={importing} onClick={close}><X size={17} /></button>
            </header>
            <div className="apple-books-options">
                <select aria-label={t('apple_books.mode')} disabled={Boolean(busy)} value={mode}
                    onChange={event => {
                        const value = event.target.value;
                        if (value === 'auto' || value === 'reference' || value === 'copy') setMode(value);
                        setSelected([]);
                    }}>
                    {(['auto', 'reference', 'copy'] as const).map(key => <option key={key} value={key}>{t(`apple_books.${key}`)}</option>)}
                </select>
                <span><GnosiToggle active={covers} disabled={Boolean(busy)} label={t('apple_books.covers')}
                    onChange={() => { setCovers(!covers); }} />{t('apple_books.covers')}</span>
                {mode !== 'reference' && <span><GnosiToggle active={download} disabled={Boolean(busy)} label={t('apple_books.download')}
                    onChange={() => { setDownload(!download); setSelected([]); }} />{t('apple_books.download')}</span>}
            </div>
            <div className="apple-books-options">
                <GnosiToggle active={catalog} disabled={Boolean(busy)} label={t('apple_books.catalog')} onChange={() => {
                    setBusy('scan'); setError(false); setMessage(''); setSelected([]); setBooks([]); setCatalog(!catalog);
                }} />
                {t('apple_books.catalog')}
            </div>
            <p>{t(`apple_books.${mode}_help`)}</p>
            <div className="apple-books-options">
                <GnosiToggle active={automatic} label={t('apple_books.automatic')} onChange={() => {
                    if (setSyncTable(scope, automatic ? '' : tableId)) setAutomatic(!automatic);
                    else setError(true);
                }} />
                <div className="apple-sync-description">
                    <strong>{t('apple_books.automatic')}</strong>
                    <small>{t('apple_books.sync_hint')}</small>
                </div>
            </div>
            <div className="apple-books-options">
                {channels.map(channel => <span key={channel}>
                    <GnosiToggle active={options[channel]} disabled={Boolean(busy)} label={t(`apple_books.${channel}`)}
                        onChange={() => { void change(channel); }} />{t(`apple_books.${channel}`)}
                </span>)}
                <small>{t('apple_books.arrivals_hint')}</small>
            </div>
            <input type="search" placeholder={t('apple_books.filter')} aria-label={t('apple_books.filter')} value={search}
                onChange={event => { setSearch(event.target.value); }} />
            <div className="apple-books-options">
                <span><GnosiToggle active={pending} label={t('apple_books.pending')} onChange={() => {
                    if (setOnlyPending(scope, !pending)) setPending(!pending);
                    else setError(true);
                }} />{t('apple_books.pending')}</span>
                <label><input type="checkbox" checked={all} disabled={Boolean(busy) || !available.length}
                onChange={() => { toggle(available, all); }} />{t('apple_books.all', { total: available.length })}</label>
            </div>
            <div className="apple-books-list" aria-busy={Boolean(busy)}>
                {busy === 'scan' ? <p>{t('common.loading')}</p> : visible.map(book => {
                    const status = book.outcome !== 'preview' ? book.outcome : book.duplicate ? 'duplicate' : book.status;
                    return <label key={book.source} className={selectable(book) ? '' : 'is-disabled'}>
                        <input type="checkbox" checked={selected.includes(book.source)} disabled={Boolean(busy) || !selectable(book)}
                            onChange={event => { toggle([book.source], !event.target.checked); }} />
                        <span><strong>{book.title}</strong><small>{[book.author, book.kind.toUpperCase()].filter(Boolean).join(' · ')}</small></span>
                        <small>{t(`apple_books.status.${status}`)}</small>
                    </label>;
                })}
                {!busy && !visible.length && !error && <p>{t('apple_books.empty')}</p>}
            </div>
            {chosen.length > 500 && <p role="alert">{t('apple_books.limit')}</p>}
            {error && <p role="alert">{t(catalog && !books.length ? 'apple_books.catalog_error' : 'apple_books.error')}</p>}
            {message && <p role="status">{message}</p>}
            <footer>
                <span>{t('apple_books.selected', { selected: chosen.length, total: filtered.length })}</span>
                <button type="button" className="btn-gnosi btn-gnosi-secondary" disabled={importing} onClick={close}>{t('common.close')}</button>
                <button type="button" className="btn-gnosi btn-gnosi-primary" disabled={Boolean(busy) || !chosen.length || chosen.length > 500}
                    onClick={() => { void submit(); }}>{t(busy === 'import' ? 'apple_books.busy' : 'apple_books.import')}</button>
            </footer>
        </div>
    </div></ModalPortal>;
}

import { BookMarked, Check, ChevronRight, ExternalLink, Heart, LibraryBig, Paperclip, Search, Settings2 } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router-dom';
import { libraryBooks, searchBooks, type BookSearch, type Edition, type Offer, type Shelf, type ShelfBook } from '../../../shared/api/bookshop';
import { GnosiApiError } from '../../../shared/api/errors';
import type { RequestContext } from '../../../shared/api/request-context';
import { useApi } from '../../../shared/api/use-api';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { knowledgeDocumentPath } from '../../../shared/routing/vaultRouting';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { Rights, ShopSettings, Shortcuts } from './ShopSettings';
import { readShops, saveShops, selectedCatalogues, shopsKey, type Shop } from './sources';
import { AppleBooksImport } from '../records/AppleBooksImport';
import { identity } from '../records/appleReadingSync';
import { assertLiteraturePdfScope, attachBookFile } from '../workspace/literaturePdf';
import { groupBooks, matches, normalize, offerLink, registerEdition, setWish, wishes, workKey } from './books';
import { discardConflict, drain, enqueue, observePending } from './pending';
import { listPending, type PendingBook } from './pendingStore';
import './Bookshop.css';

const nativeQueue = Boolean(window.electronAPI) && /Macintosh|MacIntel/u.test(navigator.userAgent);

const formats: Edition['format'][] = ['ebook', 'EPUB', 'PDF', 'Kindle', 'paper', 'unknown'];

function RecordLink({ book }: { readonly book: ShelfBook }) {
    const { t } = useTranslation();
    return <Link to={knowledgeDocumentPath(book.id)}><Check size={14} />{t('bookshop.owned')}<ChevronRight size={14} /></Link>;
}

function AcquisitionForm({ offer, save, cancel, busy }: {
    readonly offer?: Offer;
    readonly save: (edition: Edition, file?: File) => void;
    readonly cancel: () => void;
    readonly busy: boolean;
}) {
    const { t } = useTranslation();
    const [origin, setOrigin] = useState<string>(offer && offer.source !== 'Open Library' ? offer.source : '');
    const [format, setFormat] = useState<Edition['format']>(offer?.ebook ? 'ebook' : 'unknown');
    return <form className="bookshop-form" onSubmit={event => {
        event.preventDefault();
        const form = new FormData(event.currentTarget);
        const value = (name: string) => { const raw = form.get(name); return typeof raw === 'string' ? raw.trim() : ''; };
        const file = form.get('file');
        const vendor = origin.trim() || 'Other';
        save({ title: value('title'), author: value('author'), isbn: value('isbn').replace(/[\s-]/gu, '').toUpperCase(),
            year: value('year'), vendor, format, code: offer?.source === vendor && offer.title === value('title')
                && offer.author === value('author') && offer.isbn === value('isbn') ? offer.code : '' },
        file instanceof File && file.name ? file : undefined);
    }}>
        <strong>{t('bookshop.acquired')}</strong>
        <small>{t('bookshop.confirm')}</small>
        <fieldset disabled={busy}>
            <label>{t('bookshop.book')}<input name="title" required maxLength={400} defaultValue={offer?.title} /></label>
            <label>{t('bookshop.author')}<input name="author" maxLength={400} defaultValue={offer?.author} /></label>
            <label>ISBN<input name="isbn" maxLength={24} defaultValue={offer?.isbn} /></label>
            <label>{t('bookshop.year')}<input name="year" pattern="[0-9]{4}" defaultValue={offer?.year} /></label>
            <label>{t('bookshop.vendor')}<input maxLength={80} value={origin}
                onChange={event => { setOrigin(event.target.value); }} /></label>
            <label>{t('bookshop.format')}<select value={format} onChange={event => {
                const next = formats.find(f => f === event.target.value);
                if (next) setFormat(next);
            }}>{formats.map(f => <option key={f} value={f}>{t(`bookshop.formats.${f}`)}</option>)}</select></label>
            <label className="bookshop-file"><span><Paperclip size={13} /> {t('bookshop.file')}</span>
                <input type="file" name="file" accept=".epub,.pdf" /></label>
        </fieldset>
        <div className="bookshop-actions">
            <button type="button" disabled={busy} onClick={cancel}>{t('bookshop.cancel')}</button>
            <button className="bookshop-primary" disabled={busy}>{t(busy ? 'common.loading' : 'bookshop.save')}</button>
        </div>
    </form>;
}

export default function Bookshop() {
    const scope = useRequestContext();
    return <Workspace key={identity(scope)} scope={scope} />;
}

function Workspace({ scope }: { readonly scope: RequestContext }) {
    const { t, i18n } = useTranslation();
    const { role } = useApi();
    const edit = ['owner', 'admin', 'editor'].includes(role);
    const [shelf, setShelf] = useState<Shelf>();
    const [revision, refresh] = useState(0);
    const [failed, setFailed] = useState(false);
    const [query, setQuery] = useState('');
    const [term, setTerm] = useState('');
    const [results, setResults] = useState<BookSearch>();
    const [loading, setLoading] = useState(false);
    const [view, setView] = useState<'discover' | 'wishes' | 'collection'>('discover');
    const [desired, setDesired] = useState(() => wishes(scope));
    const [form, setForm] = useState<Offer | 'manual'>();
    const [saving, setSaving] = useState(false);
    const [notice, setNotice] = useState('');
    const [saved, setSaved] = useState<ShelfBook>();
    const [pending, setPending] = useState<PendingBook[]>([]);
    useEffect(() => {
        if (!edit || !nativeQueue) return;
        let active = true;
        let generation = 0;
        function read() {
            const ticket = ++generation;
            void listPending(identity(scope)).then(rows => {
                if (active && generation === ticket) setPending(rows);
            }).catch(() => { if (active) setNotice(t('bookshop.localError')); });
        }
        read();
        const stop = observePending(scope, result => {
            read();
            if (!result) return;
            const { book, attached } = result;
            setShelf(previous => previous && { ...previous, books: [book, ...previous.books.filter(b => b.id !== book.id)] });
            setDesired(wishes(scope));
            setSaved(book);
            setNotice(t(attached ? 'bookshop.attached' : 'bookshop.exists'));
        });
        return () => { active = false; stop(); };
    }, [edit, scope, t]);
    const request = useRef<AbortController | null>(null);
    useEffect(() => () => { request.current?.abort(); }, []);
    const [shops, setShops] = useState(() => readShops(scope));
    const [managing, setManaging] = useState(false);
    const catalogues = selectedCatalogues(shops);
    const links = shops.filter(shop => shop.kind === 'web').filter(shop => shop.enabled);
    const available = Boolean(catalogues.length || links.length);

    function replaceShops(next: Shop[]) {
        request.current?.abort();
        setShops(next); setTerm(''); setLoading(false); setResults(undefined);
    }

    useEffect(() => subscribeWindowEvent('storage', event => {
        if (!event.key || event.key === shopsKey(scope).name) replaceShops(readShops(scope));
    }), [scope]);

    function updateShops(next: Shop[]) {
        try {
            if (!saveShops(scope, next)) return false;
            replaceShops(next);
            return true;
        } catch { return false; }
    }

    function reload() {
        setFailed(false); setShelf(undefined); refresh(n => n + 1);
    }
    useEffect(() => {
        const controller = new AbortController();
        void libraryBooks(scope, controller.signal).then(data => {
            if (!controller.signal.aborted) setShelf(data);
        }).catch(() => { if (!controller.signal.aborted) setFailed(true); });
        return () => { controller.abort(); };
    }, [scope, revision]);

    async function search(value: string) {
        const text = value.trim().slice(0, 180);
        if (!text || saving || !available) return;
        const latest = readShops(scope);
        if (JSON.stringify(latest) !== JSON.stringify(shops)) { replaceShops(latest); return; }
        request.current?.abort();
        const controller = new AbortController();
        request.current = controller;
        setLoading(Boolean(catalogues.length)); setQuery(text); setTerm(text); setView('discover'); setResults(undefined);
        setForm(undefined); setNotice(''); setSaved(undefined);
        try {
            assertLiteraturePdfScope(scope);
            if (!catalogues.length) return;
            const data = await searchBooks(text, catalogues, scope, controller.signal);
            if (!controller.signal.aborted) setResults(data);
        } catch { if (!controller.signal.aborted) setNotice(t('bookshop.searchError')); }
        finally { if (!controller.signal.aborted) setLoading(false); }
    }

    async function acquire(edition: Edition, file?: File) {
        if (!shelf || saving) return;
        if (!normalize(edition.title) || (edition.isbn && !/^(?:\d{9}[\dX]|\d{13})$/u.test(edition.isbn))) {
            setNotice(t('bookshop.invalid')); return;
        }
        setSaving(true); setNotice(''); setSaved(undefined);
        try {
            if (file && nativeQueue) {
                try {
                    const added = await enqueue(scope, shelf.table_id, edition, file);
                    assertLiteraturePdfScope(scope);
                    setForm(undefined);
                    if (!added) setNotice(t('bookshop.queuedAlready'));
                } catch { setNotice(t('bookshop.localError')); }
                return;
            }
            const book = await registerEdition(scope, shelf.table_id, edition);
            assertLiteraturePdfScope(scope);
            setShelf({ ...shelf, books: [book, ...shelf.books.filter(b => b.id !== book.id)] });
            setSaved(book); setForm(undefined); setNotice(t('bookshop.saved'));
            const found = desired.filter(o => matches([o], book));
            if (found.length) {
                try { setDesired(setWish(scope, found, false)); } catch { setNotice(t('bookshop.storage')); }
            }
            if (file) {
                try {
                    const attached = await attachBookFile(scope, shelf.table_id, book.id, file);
                    setNotice(t(attached ? 'bookshop.attached' : 'bookshop.exists'));
                } catch { setNotice(t('bookshop.fileError')); }
            }
        } catch (error) {
            setNotice(t(error instanceof GnosiApiError && error.status === 409 ? 'bookshop.conflict' : 'bookshop.error'));
        } finally { setSaving(false); }
    }

    const groups = groupBooks(view === 'wishes' ? desired : results?.offers ?? []);
    const cards = edit ? pending : [];
    const items = view === 'collection' ? shelf?.books.filter(b =>
        (b.editions.length || b.apple) && !cards.some(row => row.book?.id === b.id)) ?? [] : [];
    const count = groupBooks(desired).length;
    const currency = new Intl.NumberFormat(i18n.language, { style: 'currency', currency: 'EUR' });
    return <section className="bookshop">
        <header><div><h2>{t('bookshop.title')}</h2><p>{t('bookshop.description')}</p></div>
            <div className="bookshop-actions">
                <button type="button" aria-expanded={managing} disabled={saving} onClick={() => { setManaging(!managing); }}>
                    <Settings2 size={16} />{t('bookshop.manage')}</button>
                {edit && <button type="button" disabled={!shelf || saving} onClick={() => { setForm('manual'); setNotice(''); setSaved(undefined); }}>
                    <BookMarked size={16} />{t('bookshop.acquired')}</button>}</div>
        </header>
        {managing && <ShopSettings list={shops} update={updateShops} close={() => { setManaging(false); }} />}
        {available && !managing && <><form className="bookshop-query" onSubmit={e => { e.preventDefault(); void search(query); }}>
            <Search size={18} /><input type="search" aria-label={t('bookshop.query')} placeholder={t('bookshop.query')}
                maxLength={180} value={query} onChange={e => {
                    setQuery(e.target.value);
                    if (term) { request.current?.abort(); setLoading(false); setTerm(''); setResults(undefined); }
                }} />
            <button className="bookshop-primary" disabled={saving || !query.trim()}>{t('bookshop.search')}</button>
        </form>
        <small>{catalogues.length > 0 && t('bookshop.privacy', { names: catalogues.join(', ') })} {links.length > 0 && t('bookshop.external')}</small></>}
        <nav>{(['discover', 'wishes', 'collection'] as const).map(key => <button key={key} type="button" disabled={saving}
            aria-pressed={key === view} onClick={() => { setManaging(false); setView(key); setForm(undefined); setNotice(''); setSaved(undefined); }}>
            {t(`bookshop.${key}`)}{key === 'wishes' && ' · ' + String(count)}</button>)}
            <RefreshButton disabled={saving} onClick={reload} label={t('bookshop.refresh')} />
        </nav>
        {view === 'collection' && edit && shelf && !saving && <div className="bookshop-actions">
            <AppleBooksImport tableId={shelf.table_id} onImported={reload} /></div>}
        {failed && <p role="alert">{t('bookshop.shelfError')}</p>}
        {!failed && !shelf && <p role="status">{t('bookshop.checking')}</p>}
        {notice && <p className="bookshop-notice" role="status">{notice} {saved && <RecordLink book={saved} />}</p>}
        {cards.map(row => <article key={row.key} aria-live="polite">
            <div><h3>{row.edition.title}</h3>
                <p>{[row.edition.author, row.file.name].filter(Boolean).join(' · ')}</p>
                <small>{row.uploading && row.retryAt ? t('bookshop.uncertain') : row.conflict ? t('bookshop.conflict') : row.retryAt ? t('bookshop.waiting')
                    : row.book ? t('bookshop.attaching') : t('bookshop.pending')}</small>
            </div>
            <div className="bookshop-actions">
                {row.book && <RecordLink book={row.book} />}
                {row.retryAt && <button type="button" onClick={() => {
                    void drain(scope, () => true, row.key, row.uploading).catch(() => { setNotice(t('bookshop.localError')); });
                }}>{t(row.uploading ? 'bookshop.reupload' : 'bookshop.retry')}</button>}
                {row.conflict && !row.book && <button type="button" onClick={() => {
                    void discardConflict(scope, row.key).catch(() => { setNotice(t('bookshop.localError')); });
                }}>{t('bookshop.discard')}</button>}
            </div>
        </article>)}
        {form && <AcquisitionForm key={form === 'manual' ? form : form.code} offer={form === 'manual' ? undefined : form}
            busy={saving} cancel={() => { setForm(undefined); setNotice(''); }} save={(e, f) => { void acquire(e, f); }} />}
        {view === 'discover' && <>
            {term && <Shortcuts list={links} target={term} />}
            {loading && <p role="status">{t('common.loading')}</p>}
            {results && results.unavailable.length > 0 && <small>{t('bookshop.unavailable')} {results.unavailable.join(', ')}</small>}
            {results && results.offers.length > 0 && <small>{t('bookshop.prices')}</small>}
        </>}
        {view === 'wishes' && count > 0 && <small>{t('bookshop.emptyWishes')}</small>}
        {view === 'collection' ? items.map(book => <article key={book.id}>
            <div><h3>{book.title}</h3><p>{book.author}</p>
                {book.apple && <small>Apple Books</small>}
                {book.editions.map((e, i) => <small key={i}>{[e.vendor === 'Other' ? t('bookshop.other') : e.vendor,
                    t(`bookshop.formats.${e.format}`), e.year, e.isbn].filter(Boolean).join(' · ')}</small>)}
            </div><RecordLink book={book} /></article>) : groups.map(group => {
            const first = group[0];
            if (!first) return null;
            const owned = shelf?.books.filter(b => matches(group, b)) ?? [];
            const wished = desired.some(row => group.some(o => o.source === row.source && o.code === row.code
                || o.author && workKey(o) === workKey(row)));
            return <article key={first.source + first.code}>
                <div><h3>{first.title}</h3><p>{first.author}</p>
                    <div className="bookshop-actions">
                        <button type="button" aria-pressed={wished} disabled={saving} onClick={() => {
                            try { setDesired(setWish(scope, group, !wished)); } catch { setNotice(t('bookshop.storage')); }
                        }}><Heart size={14} fill={wished ? 'currentColor' : 'none'} />{t(wished ? 'bookshop.remove' : 'bookshop.wish')}</button>
                        {owned.map(book => <RecordLink key={book.id} book={book} />)}
                        {view === 'wishes' && catalogues.length > 0 && <button type="button" disabled={saving} onClick={() => { void search(first.isbn || first.title); }}>{t('bookshop.compare')}</button>}
                    </div>
                </div>
                <div className="bookshop-offers">{group.map(o => <div key={o.source + o.code}>
                    {catalogues.includes(o.source)
                        ? <a href={offerLink(o)} target="_blank" rel="noopener noreferrer">{o.source}<ExternalLink size={12} /></a>
                        : <span>{o.source}</span>}
                    <small>{[o.ebook ? 'eBook' : t('bookshop.catalogue'), o.year, o.isbn].filter(Boolean).join(' · ')}</small>
                    <strong>{o.price === null ? '—' : currency.format(o.price)}</strong>
                    {edit && <button type="button" disabled={!shelf || saving} onClick={event => {
                        setForm(o); setNotice(''); setSaved(undefined);
                        event.currentTarget.closest('.bookshop')?.scrollIntoView({ block: 'start' });
                    }}>{t(owned.length ? 'bookshop.edition' : 'bookshop.register')}</button>}
                </div>)}
                <Shortcuts list={links} target={group} /></div>
            </article>;
        })}
        {view === 'discover' && !available && !managing && !form && <div className="bookshop-empty">
            <LibraryBig size={32} /><h3>{t(shops.length ? 'bookshop.off' : 'bookshop.empty')}</h3>
            <p>{t('bookshop.start')}</p>
            <button type="button" className="bookshop-primary" onClick={() => { setManaging(true); }}>
                {t(shops.length ? 'bookshop.manage' : 'bookshop.add')}</button>
        </div>}
        {!managing && !cards.length && !loading && (view === 'collection' ? !items.length : view === 'wishes' ? !groups.length
            : term && results && !groups.length) && <div className="bookshop-empty">
            <LibraryBig size={32} /><p>{t(view === 'collection' ? 'bookshop.emptyCollection' : view === 'wishes'
                ? 'bookshop.emptyWishes' : 'bookshop.noResults')}</p></div>}
        <Rights />
    </section>;
}

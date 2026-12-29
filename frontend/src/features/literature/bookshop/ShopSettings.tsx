import { ArrowDown, ArrowUp, ExternalLink, Pencil, Plus, Trash2 } from 'lucide-react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Offer } from '../../../shared/api/bookshop';
import { GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';
import { catalogues, conflicts, destination, shortcutDestinations, type Shop } from './sources';

type WebShop = Extract<Shop, { kind: 'web' }>;

export function Shortcuts({ list, target }: {
    readonly list: WebShop[];
    readonly target: string | readonly Offer[];
}) {
    const { t } = useTranslation();
    const links = list.flatMap(shop => {
        const destinations = shortcutDestinations(shop.template, target);
        return destinations.map(({ url, isbn }) =>
            <a key={JSON.stringify([shop.name, url.href])} href={url.href} target="_blank" rel="noopener noreferrer">
                <span>{shop.name} <small>{url.host}{destinations.length > 1 && isbn && ' · ' + isbn}</small></span>
                <ExternalLink size={13} />
            </a>);
    });
    if (!links.length) return null;
    return <div className="bookshop-actions bookshop-links">
        <small>{t('bookshop.more')}</small>{links}
    </div>;
}

export function Rights() {
    const { t } = useTranslation();
    return <details className="bookshop-rights">
        <summary>{t('bookshop.rights')}</summary>
        <p>{t('bookshop.policy')}</p>
        <p>{t('bookshop.publicNotice')} <a href="https://github.com/ismigar/Gnosi/issues/new"
            target="_blank" rel="noopener noreferrer">{t('bookshop.issue')} <ExternalLink size={13} /></a></p>
        <p>{t('bookshop.githubNotice')} <a href="https://github.com/contact/dmca"
            target="_blank" rel="noopener noreferrer">{t('bookshop.claim')} <ExternalLink size={13} /></a></p>
    </details>;
}

export function ShopSettings({ list, update, close }: {
    readonly list: Shop[];
    readonly update: (next: Shop[]) => boolean;
    readonly close: () => void;
}) {
    const { t } = useTranslation();
    const [editing, setEditing] = useState<string>();
    const [kind, setKind] = useState('web');
    const [name, setName] = useState('');
    const [template, setTemplate] = useState('');
    const [error, setError] = useState('');
    const url = destination(template.trim(), 'test');

    function reset(item?: WebShop) {
        setEditing(item?.name);
        setName(item?.name ?? '');
        setTemplate(item?.template ?? '');
        setKind('web');
        setError('');
    }

    function change(next: Shop[]) {
        if (!update(next)) { setError(t('bookshop.settingsError')); return false; }
        setError('');
        return true;
    }

    function move(index: number, direction: number) {
        const next = [...list];
        const removed = next.splice(index, 1)[0];
        if (removed) { next.splice(index + direction, 0, removed); change(next); }
    }

    function submit() {
        const previous = list.find(entry => entry.name === editing);
        if (editing && !previous) { reset(); return; }
        const catalogue = catalogues.find(label => label === kind);
        if (!catalogue && (!name.trim() || !url)) { setError(t('bookshop.badTemplate')); return; }
        const entry: Shop = catalogue ? { kind: 'catalogue', name: catalogue, enabled: true }
            : { kind: 'web', name: name.trim(), template: template.trim(), enabled: previous?.enabled ?? true };
        if (conflicts(list.filter(row => row !== previous), entry)) { setError(t('bookshop.duplicate')); return; }
        if (change(previous ? list.map(row => row === previous ? entry : row) : [...list, entry])) reset();
    }

    return <section className="bookshop-form bookshop-settings" aria-label={t('bookshop.manage')}>
        <header><h3>{t('bookshop.manage')}</h3><button type="button" onClick={close}>{t('bookshop.done')}</button></header>
        <small>{t('bookshop.device')}</small>
        {list.map((shop, index) => <div className="bookshop-source" key={shop.name}>
            <GnosiToggle active={shop.enabled} label={shop.name}
                onChange={() => { change(list.map(row => row === shop ? { ...shop, enabled: !shop.enabled } : row)); }} />
            <div><strong>{shop.name}</strong><small>{shop.kind === 'web' ? destination(shop.template, '')?.host : t('bookshop.integrated')}</small></div>
            <span>
                {list.length > 1 && <>
                    <button type="button" disabled={!index} aria-label={t('bookshop.up') + ' · ' + shop.name}
                        onClick={() => { move(index, -1); }}><ArrowUp size={15} /></button>
                    <button type="button" disabled={index === list.length - 1} aria-label={t('bookshop.down') + ' · ' + shop.name}
                        onClick={() => { move(index, 1); }}><ArrowDown size={15} /></button>
                </>}
                {shop.kind === 'web' && <button type="button" aria-label={t('bookshop.edit') + ' · ' + shop.name}
                    onClick={() => { reset(shop); }}><Pencil size={15} /></button>}
                <button type="button" aria-label={t('bookshop.delete') + ' · ' + shop.name} onClick={() => {
                    if (change(list.filter(row => row !== shop)) && editing === shop.name) reset();
                }}><Trash2 size={15} /></button>
            </span>
        </div>)}
        <form autoComplete="off" onSubmit={event => { event.preventDefault(); submit(); }}>
            <fieldset>
                {!editing && <label>{t('bookshop.sourceType')}
                    <select value={kind} onChange={event => { setKind(event.target.value); setError(''); }}>
                        <option value="web">{t('bookshop.web')}</option>
                        <optgroup label={t('bookshop.integrated')}>
                            {catalogues.map(label => <option key={label} disabled={list.some(shop => shop.name === label)}>{label}</option>)}
                        </optgroup>
                    </select>
                </label>}
                {kind === 'web' && <>
                    <label>{t('bookshop.name')}<input value={name} onChange={e => { setName(e.target.value); }}
                        required maxLength={80} /></label>
                    <label className="bookshop-template">{t('bookshop.template')}
                        <input required value={template} onChange={e => { setTemplate(e.target.value); }} spellCheck={false}
                            maxLength={2000} placeholder="https://example.org/search?q={query}" dir="ltr" />
                    </label>
                </>}
            </fieldset>
            {kind === 'web' ? <>
                <small>{t('bookshop.tokens')}</small>
                {url && <p>{t('bookshop.destination')} <strong>{url.host}</strong></p>}
                <p>{t('bookshop.external')}</p>
            </> : <p>{t('bookshop.privacy', { names: kind })}</p>}
            <small>{t('bookshop.policy')}</small>
            {error && <p role="alert">{error}</p>}
            <div className="bookshop-actions">
                {editing && <button type="button" onClick={() => { reset(); }}>{t('bookshop.cancel')}</button>}
                <button className="bookshop-primary">{!editing && <Plus size={16} />}{t(editing ? 'bookshop.saveChanges' : 'bookshop.add')}</button>
            </div>
        </form>
    </section>;
}

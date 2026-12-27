import { useTabTemplates } from './useTabTemplates';
import { ArrowLeft, Check, ChevronDown, ChevronRight, Database, FileText, Search } from 'lucide-react';
import { type RefObject, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Page, Registry, TabPageDestination } from '../../dashboard/types';
import { buildVaultSidebarTrees } from '../vaultSidebarTree';
import { foldDocumentSearch } from './vaultDocumentTabsModel';

export interface PageCreation {
    pages: Page[];
    registry: Registry;
    currentId: string | null;
    tableId: string | null;
    create: (title: string, destination: TabPageDestination) => Promise<void>;
}

const row = 'flex min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-[var(--bg-secondary)]';
const field = 'w-full rounded-md border border-[var(--border-primary)] bg-[var(--bg-primary)] px-2 py-1.5 text-sm';

export function CreatePageForm({ creation, titleRef, title, setTitle, back, close }: {
    creation: PageCreation;
    titleRef?: RefObject<HTMLInputElement | null>;
    title: string;
    setTitle: (value: string) => void;
    back: () => void;
    close: () => void;
}) {
    const { t } = useTranslation();
    const { pages, registry, currentId, tableId } = creation;
    const { rootPages, childrenMap } = useMemo(() => buildVaultSidebarTrees(pages), [pages]);
    const wiki = useMemo(() => [...rootPages, ...Object.values(childrenMap).flat()], [rootPages, childrenMap]);
    const current = wiki.find(page => page.id === currentId);
    const [parent, setParent] = useState<string | null>(current?.id ?? null);
    const templates = useTabTemplates(tableId);
    const table = templates.tableId;
    const [database, setDatabase] = useState(Boolean(tableId));
    const [search, setSearch] = useState('');
    const [expanded, setExpanded] = useState(() => {
        const ancestors = new Set<string>();
        const byId = new Map(wiki.map(page => [page.id, page]));
        let id = current?.parent_id;
        while (id && !ancestors.has(id)) {
            ancestors.add(id);
            id = byId.get(id)?.parent_id;
        }
        return ancestors;
    });
    const list = useRef<HTMLDivElement>(null);
    useLayoutEffect(() => {
        const node = list.current;
        const choice = node?.querySelector('[aria-pressed="true"]');
        if (node && choice) {
            node.scrollTop += choice.getBoundingClientRect().top - node.getBoundingClientRect().top - node.clientHeight / 2;
        }
    }, [database]);
    const [saving, setSaving] = useState(false);
    const [failed, setFailed] = useState(false);
    const filter = foldDocumentSearch(search.trim());
    const selected = database
        ? registry.tables.find(item => item.id === table)?.name
        : parent === null ? t('doc_tabs.root') : wiki.find(item => item.id === parent)?.title || (parent === current?.id ? t('common.untitled') : undefined);
    const valid = Boolean(title.trim() && selected && !saving && !(database && templates.error));
    const canSubmit = valid && (!database || templates.ready);
    const groups = useMemo(() => {
        const names = new Map(registry.databases.map(db => [db.id, db.name]));
        const result = new Map<string, { name: string; tables: Registry['tables'] }>();
        for (const item of registry.tables) {
            const name = names.get(item.database_id) || t('common.no_base');
            if (!foldDocumentSearch(name + ' ' + item.name).includes(filter)) continue;
            const group = result.get(item.database_id) ?? { name, tables: [] };
            group.tables.push(item);
            result.set(item.database_id, group);
        }
        return [...result.entries()];
    }, [registry, filter, t]);
    const visiblePages = filter ? wiki.filter(page => foldDocumentSearch(page.title).includes(filter)) : rootPages;

    function pageRow(page: Page, depth = 0): React.ReactNode {
        const children = childrenMap[page.id];
        const open = expanded.has(page.id);
        return <div key={page.id}>
            <div className="flex items-center" style={{ paddingLeft: Math.min(depth, 8) * 14 }}>
                {!filter && children?.length ? <button type="button" className="p-1" aria-expanded={open}
                    aria-label={page.title} onClick={() => {
                        const next = new Set(expanded);
                        if (open) next.delete(page.id);
                        else next.add(page.id);
                        setExpanded(next);
                    }}>{open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}</button> : <span className="w-5" />}
                <button type="button" className={row + ' flex-1'} aria-pressed={parent === page.id}
                    onClick={() => { setParent(page.id); }}>
                    <span className="truncate">{page.title || t('common.untitled')}</span>
                    {parent === page.id && <Check size={15} className="ml-auto shrink-0" />}
                </button>
            </div>
            {!filter && open && children?.map(child => pageRow(child, depth + 1))}
        </div>;
    }

    async function submit() {
        const name = title.trim();
        if (!valid) return;
        setSaving(true);
        setFailed(false);
        try {
            if (database && table) {
                const choice = templates.ready ? templates : await templates.waitForDefault();
                if (!choice) {
                    setSaving(false);
                    return;
                }
                await creation.create(name, { tableId: table, templateId: choice.selected });
            } else {
                await creation.create(name, { parentId: parent });
            }
            close();
        } catch {
            setSaving(false);
            setFailed(true);
        }
    }

    return <fieldset disabled={saving} className="min-w-0 space-y-3 p-3 text-sm text-[var(--text-primary)]">
        <button type="button" className="flex items-center gap-2 font-semibold" onClick={back}>
            <ArrowLeft size={16} />{t('common.new_page')}
        </button>
        <input ref={titleRef} autoFocus className={field} aria-label={t('doc_tabs.title')} placeholder={t('doc_tabs.title')}
            value={title} onChange={event => { setTitle(event.target.value); }}
            onKeyDown={event => {
                if (event.key === 'Enter' && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    event.stopPropagation();
                    if (!event.repeat) void submit();
                }
            }} />
        <div className="flex gap-1 rounded-lg bg-[var(--bg-secondary)] p-1">
            {[false, true].map(isDb => <button key={String(isDb)} type="button"
                className={row + ' flex-1 justify-center aria-pressed:bg-[var(--bg-primary)] aria-pressed:shadow-sm'}
                aria-pressed={isDb === database} onClick={() => { setDatabase(isDb); setSearch(''); }}>
                {isDb ? <Database size={15} /> : <FileText size={15} />}
                {isDb ? t('doc_tabs.database') : t('doc_tabs.wiki')}
            </button>)}
        </div>
        <div className="flex gap-2">
            <span className="shrink-0 text-[var(--text-secondary)]">{database ? t('doc_tabs.destination') : t('doc_tabs.parent')}</span>
            <strong className="truncate" title={selected}>{selected || t('doc_tabs.pick_table')}</strong>
        </div>
        <div className="rounded-md border border-[var(--border-primary)]">
            <label className="flex items-center gap-2 border-b border-[var(--border-primary)] px-2 py-1.5">
                <Search size={14} />
                <input className="min-w-0 flex-1 bg-transparent" value={search}
                    placeholder={database ? t('doc_tabs.find_table') : t('doc_tabs.find_parent')}
                    onChange={event => { setSearch(event.target.value); }} />
            </label>
            <div ref={list} className="max-h-40 overflow-y-auto p-1">
                {database ? groups.map(([id, group]) => <div key={id}>
                    <div className="px-2 py-1 text-xs font-semibold text-[var(--text-secondary)]">{group.name}</div>
                    {group.tables.map(item => <button key={item.id} type="button" aria-pressed={table === item.id}
                        className={row + ' w-full'} onClick={() => { templates.changeTable(item.id); }}>
                        <span className="truncate">{item.name}</span>
                        {table === item.id && <Check size={15} className="ml-auto shrink-0" />}
                    </button>)}
                </div>) : <>
                    <button className={row + ' w-full'} type="button" aria-pressed={parent === null}
                        onClick={() => { setParent(null); }}>
                        {t('doc_tabs.root')}{parent === null && <Check size={15} className="ml-auto" />}
                    </button>
                    {current && !filter && <button className={row + ' w-full'} type="button"
                        onClick={() => { setParent(current.id); }}>
                        <span className="truncate">{t('doc_tabs.current', { title: current.title })}</span>
                    </button>}
                    {visiblePages.map(page => pageRow(page))}
                </>}
                {(database ? !groups.length : !visiblePages.length) && <div className="p-2 text-xs">{t('doc_tabs.no_results')}</div>}
            </div>
        </div>
        {database && table && selected && <div className="space-y-1">
            <label className="block space-y-1">
                <span className="text-[var(--text-secondary)]">{t('doc_tabs.template')}</span>
                <select className={field} disabled={!templates.ready} value={templates.selected ?? ''}
                    onChange={event => { templates.select(event.target.value || null); }}>
                    {templates.ready ? <>
                        <option value="">{t('doc_tabs.blank')}</option>
                        {templates.items.map(item => <option key={item.id} value={item.id}>
                            {item.isDefault ? t('doc_tabs.default_template', { title: item.title || t('common.untitled') })
                                : item.title || t('common.untitled')}
                        </option>)}
                    </> : <option value="">{templates.error ? t('doc_tabs.template_error') : t('common.loading')}</option>}
                </select>
            </label>
            {templates.error && <button className="btn btn-gnosi-secondary" type="button" onClick={templates.retry}>
                {t('common.retry')}
            </button>}
        </div>}
        {failed && <div role="alert">{t('errors.create_content')}</div>}
        <div className="flex justify-end gap-2">
            <button type="button" className="btn btn-gnosi-secondary" onClick={close}>{t('common.cancel')}</button>
            <button type="button" className="btn btn-gnosi-primary" disabled={!canSubmit}
                onClick={() => { void submit(); }}>{saving ? t('common.loading') : t('common.create')}</button>
        </div>
    </fieldset>;
}

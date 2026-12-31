import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { ReaderArticle, ReaderSource } from '../../../shared/api/reader';
import {
    readerArticleMeta,
    type ReaderArticleGroup,
} from './readerDashboardModel';

interface ReaderArticleListProps {
    readonly articlesLoading: boolean;
    readonly groups: readonly ReaderArticleGroup[];
    readonly locale: string;
    readonly onClose: () => void;
    readonly onEnter: (article: ReaderArticle, detached: boolean) => void;
    readonly onSelectArticle: (article: ReaderArticle) => void;
    readonly selectedArticle: ReaderArticle | null;
    readonly selectedSource: ReaderSource | null;
    readonly totalArticles: number;
}

export function ReaderArticleList({
    articlesLoading,
    groups,
    locale,
    onClose,
    onEnter,
    onSelectArticle,
    selectedArticle,
    selectedSource,
    totalArticles,
}: ReaderArticleListProps) {
    const { t } = useTranslation();
    const dateFormatter = useMemo(
        () => new Intl.DateTimeFormat(locale, { day: 'numeric', month: 'short' }),
        [locale],
    );
    const [focusedId, setFocusedId] = useState<number | null>(null);
    const listRef = useRef<HTMLDivElement>(null);
    const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
    const onSelectRef = useRef(onSelectArticle);
    useEffect(() => { listRef.current?.focus({ preventScroll: true }); }, []);
    useEffect(() => { onSelectRef.current = onSelectArticle; }, [onSelectArticle]);
    const cancelOpen = (): void => {
        if (timerRef.current !== null) clearTimeout(timerRef.current);
        timerRef.current = null;
    };
    useEffect(() => cancelOpen, [selectedSource?.id]);
    const previousId = useRef(selectedArticle?.id);
    useLayoutEffect(() => {
        const id = previousId.current;
        previousId.current = selectedArticle?.id;
        if (selectedArticle || id === undefined) return;
        const list = listRef.current;
        const row = list?.querySelector<HTMLElement>(`[data-article-id="${String(id)}"]`);
        (row ?? list)?.focus({ preventScroll: true });
        cancelOpen();
    }, [selectedArticle]);
    const focusArticle = (article: ReaderArticle): void => {
        cancelOpen();
        setFocusedId(article.id);
        timerRef.current = setTimeout(() => { onSelectRef.current(article); }, 500);
    };
    const handleKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
        if (event.key === 'Escape' && selectedArticle && !event.repeat && !event.nativeEvent.isComposing
            && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
            event.preventDefault();
            cancelOpen();
            onClose();
            return;
        }
        if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        const buttons = Array.from(listRef.current?.querySelectorAll<HTMLButtonElement>('[data-article-id]') ?? []);
        if (!buttons.length) return;
        event.preventDefault();
        const current = buttons.findIndex((button) => button === document.activeElement);
        const next = current < 0 ? (event.key === 'ArrowDown' ? 0 : buttons.length - 1)
            : Math.max(0, Math.min(buttons.length - 1, current + (event.key === 'ArrowDown' ? 1 : -1)));
        const button = buttons[next];
        button?.focus({ preventScroll: true });
        button?.scrollIntoView({ block: 'nearest' });
    };
    const countLabel = t(
        totalArticles === 1 ? 'reader_articles_count_one' : 'reader_articles_count_other',
        {
            count: totalArticles,
            defaultValue: totalArticles === 1 ? '{{count}} article' : '{{count}} articles',
        },
    );
    return <div ref={listRef} onKeyDown={handleKeyDown} tabIndex={0} aria-label={t('reader_all_articles')} className={`w-full md:w-[360px] lg:w-[400px] border-r border-[var(--border-primary)] bg-[var(--bg-primary)] flex flex-col flex-shrink-0 ${selectedArticle ? 'hidden md:flex' : 'flex'}`}>
        <div className="px-6 py-5">
            <div className="flex items-start justify-between gap-3">
                <div className="min-w-0 flex-1">
                    <h2 className="text-base font-semibold text-[var(--text-primary)] truncate">
                        {selectedSource ? selectedSource.name : t('reader_all_articles')}
                    </h2>
                    <p className="text-xs text-[var(--text-tertiary)] mt-0.5">
                        {articlesLoading && totalArticles === 0 ? <LoadingIndicator announce={false}>{t('reader_loading')}</LoadingIndicator> : countLabel}
                    </p>
                </div>
            </div>
        </div>
        <div data-visit-scroll="articles" className="overflow-y-auto flex-1">
            {totalArticles === 0 && !articlesLoading ? <div className="px-6 py-12 text-sm text-[var(--text-tertiary)]">
                {selectedSource
                    ? t('reader_no_articles_source', { source: selectedSource.name })
                    : t('reader_up_to_date')}
            </div> : groups.map((group) => <section key={group.key}>
                <h3 className="px-6 pt-6 pb-2 text-[10px] uppercase tracking-[0.1em] font-semibold text-[var(--text-tertiary)]">{group.label}</h3>
                {group.items.map((article) => {
                    const selected = (focusedId ?? selectedArticle?.id) === article.id;
                    const read = article.is_read;
                    return <button
                        key={article.id}
                        data-article-id={article.id}
                        onKeyDown={(event) => {
                            if (event.key !== 'Enter' || event.ctrlKey || event.altKey || event.shiftKey || event.nativeEvent.isComposing) return;
                            event.preventDefault();
                            cancelOpen();
                            if (!event.repeat) onEnter(article, event.metaKey);
                        }}
                        onFocus={() => { focusArticle(article); }}
                        onBlur={cancelOpen}
                        onClick={() => { cancelOpen(); onSelectArticle(article); }}
                        className={`relative block w-full px-6 py-4 border-t border-[var(--border-primary)] cursor-pointer text-left transition-colors ${selected ? 'bg-[var(--sidebar-item-active)]' : 'hover:bg-[var(--bg-secondary)]'}`}
                        type="button"
                    >
                        {selected ? <span className="absolute left-0 top-0 bottom-0 w-[2px] bg-[var(--gnosi-action-bg)]" aria-hidden="true" /> : null}
                        {!read ? <span className="absolute left-2.5 top-1/2 -translate-y-1/2 w-1.5 h-1.5 rounded-full bg-[var(--gnosi-action-bg)]" aria-hidden="true" /> : null}
                        <span className="block text-xs text-[var(--text-secondary)] mb-1.5 truncate">
                            {readerArticleMeta(article, dateFormatter)}
                        </span>
                        <span className={`block text-[15px] leading-snug line-clamp-3 ${read && !selected ? 'font-normal text-[var(--text-secondary)]' : 'font-semibold text-[var(--text-primary)]'}`}>
                            {article.title}
                        </span>
                    </button>;
                })}
            </section>)}
        </div>
    </div>;
}

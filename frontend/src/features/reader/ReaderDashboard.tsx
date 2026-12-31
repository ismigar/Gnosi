import { useVisitState } from '../../shared/routing/visits';
import { RefreshButton } from '../../shared/ui/actions/RefreshButton';
import { useEffect, useMemo, useRef, useState } from 'react';
import { BookOpen, Menu, } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { AppHeader } from '../../shared/ui/layout/AppHeader';
import { toast } from '../../shared/notifications/toast';
import { logError } from '../../shared/notifications/notifyError';
import { getIntlLocale } from '../../shared/i18n/locales/registry';
import { usePlugins } from '../../shared/plugins/usePlugins';
import { useRequestContext } from '../../shared/hooks/useRequestContext';
import type { RequestContext } from '../../shared/api/request-context';
import {
    fetchReaderArticle,
    fetchReaderPodcastStatus,
    generateReaderPodcast,
    type ReaderArticle,
    type ReaderSource,
} from '../../shared/api/reader';
import { runScheduledTask } from '../../shared/api/scheduler';
import {
    useMarkReaderArticleRead,
    useReaderArticles,
    useReaderInventory,
    useReaderPodcastInfo,
    useReaderSources,
} from '../../shared/api/useReaderData';
import { emitAppEvent } from '../../shared/platform/app-events';
import { useCloseActiveSurface } from '../../shared/platform/close-active-surface';
import { ArticlePane } from './page/ArticlePane';
import { openNewsWindow } from './page/newsWindowChannel';
import { ReaderArticleList } from './page/ReaderArticleList';
import { ReaderChannels } from './page/ReaderChannels';
import {
    groupReaderArticles,
    groupReaderSources,
    readerCountsBySource,
} from './page/readerDashboardModel';

const EMPTY_ARTICLES: readonly ReaderArticle[] = Object.freeze([]);
const EMPTY_SOURCES: readonly ReaderSource[] = Object.freeze([]);

export default function ReaderDashboard() {
    const context = useRequestContext();
    return <ReaderDashboardContent key={JSON.stringify(context)} context={context} />;
}

function ReaderDashboardContent({ context }: { readonly context: RequestContext }) {
    const { t, i18n } = useTranslation();
    const { isEnabled } = usePlugins();
    const podcastEnabled = isEnabled('ai-platform');
    const locale = getIntlLocale(i18n.resolvedLanguage || i18n.language);
    const [articleKey, setArticleKey] = useVisitState<number | null | undefined>('reader.article', undefined);
    const [selectedArticle, setSelectedArticle] = useState<ReaderArticle | null>(null);
    const [selectedArticleIsSummary, setSelectedArticleIsSummary] = useState(false);
    const [focusRequest, setFocusRequest] = useState(0);
    const [syncing, setSyncing] = useState(false);
    const [generatingPodcast, setGeneratingPodcast] = useState(false);
    const [selectedSourceId, setSelectedSourceId] = useVisitState<number | null>('reader.selectedSourceId', null);
    const readingIds = useRef(new Set<number>());
    const [collapsedCategories, setCollapsedCategories] = useState<ReadonlySet<string>>(
        () => new Set(),
    );
    const [mobileChannelsOpen, setMobileChannelsOpen] = useState(false);
    const [podcastProgress, setPodcastProgress] = useState('');
    const pollingRef = useRef<ReturnType<typeof setInterval> | null>(null);
    const mounted = useRef(true);
    const sourcesQuery = useReaderSources();
    const articlesQuery = useReaderArticles({
        includeContent: false,
        unreadOnly: false,
        sourceIds: selectedSourceId === null ? undefined : [selectedSourceId],
    });
    const inventoryQuery = useReaderInventory({ unreadOnly: true });
    const podcastInfoQuery = useReaderPodcastInfo(podcastEnabled);
    const markArticleRead = useMarkReaderArticleRead();
    const sources = sourcesQuery.data ?? EMPTY_SOURCES;
    const articles = articlesQuery.data ?? EMPTY_ARTICLES;
    const inventory = inventoryQuery.data;
    const podcastInfo = podcastInfoQuery.data?.exists ? podcastInfoQuery.data : null;

    useEffect(() => {
        if (articleKey === null || (articleKey !== undefined && selectedArticle?.id === articleKey)) return;
        const canonicalMatch = window.location.pathname.match(
            /^\/@[^/]+\/reader\/article\/([^/]+)\/?$/,
        );
        const encodedArticleId = canonicalMatch?.[1];
        const articleId = articleKey ?? (encodedArticleId
            ? decodeURIComponent(encodedArticleId)
            : new URLSearchParams(window.location.search).get('article'));
        if (!articleId) return undefined;
        const numericArticleId = Number(articleId);
        let active = true;
        if (!Number.isInteger(numericArticleId)) {
            toast.error(t(
                'reader_analysis_evidence_error',
                'The evidence article is no longer available.',
            ));
            return undefined;
        }
        void fetchReaderArticle(numericArticleId)
            .then((article) => {
                if (active) {
                    setSelectedArticle(article);
                    setSelectedArticleIsSummary(false);
                }
            })
            .catch((error: unknown) => {
                logError('reader-open-evidence', error);
                toast.error(t(
                    'reader_analysis_evidence_error',
                    'The evidence article is no longer available.',
                ));
            });
        return () => { active = false; };
    }, [articleKey, selectedArticle?.id, t]);

    useEffect(() => {
        emitAppEvent('gnosi:module-context', [{
            id: 'route-reader',
            type: 'internal',
            ref: 'reader',
            label: t('reader_title'),
            scope: { unread_only: false, read_status: 'all', source_ids: [] },
        }]);
    }, [t]);

    useEffect(() => {
        mounted.current = true;
        return () => {
            mounted.current = false;
            if (pollingRef.current) clearInterval(pollingRef.current);
        };
    }, []);

    const handleOpenArticle = (article: ReaderArticle): void => {
        setFocusRequest(0);
        setArticleKey(article.id);
        setSelectedArticle(article);
        setSelectedArticleIsSummary(true);
        markRead(article);
    };
    const markRead = (article: ReaderArticle): void => {
        if (article.is_read || readingIds.current.has(article.id)) return;
        readingIds.current.add(article.id);
        void markArticleRead.mutateAsync({ articleId: article.id, sourceId: article.source_id })
            .then(() => {
                setSelectedArticle((current) => current?.id === article.id
                    ? { ...current, is_read: true } : current);
            })
            .catch((error: unknown) => { logError('reader-mark-read', error); })
            .finally(() => { readingIds.current.delete(article.id); });
    };

    const stopPodcastGeneration = (): void => {
        if (pollingRef.current) clearInterval(pollingRef.current);
        pollingRef.current = null;
        setGeneratingPodcast(false);
        setPodcastProgress('');
    };

    const pollPodcastStatus = async (): Promise<void> => {
        try {
            const status = await fetchReaderPodcastStatus(context);
            if (!mounted.current) return;
            setPodcastProgress(status.progress || '');
            if (status.running) return;
            stopPodcastGeneration();
            const skippedArticles = Array.isArray(status.skipped_articles) ? status.skipped_articles : [];
            if (skippedArticles.length > 0) {
                const titles = skippedArticles.slice(0, 3).map((article) => {
                    const title = article.title.trim() || t('reader_podcast_untitled_article', { id: article.id });
                    return title.length > 100 ? `${title.slice(0, 100)}…` : title;
                }).join('; ');
                const more = skippedArticles.length > 3
                    ? t('reader_podcast_skipped_more', { count: skippedArticles.length - 3 }) : '';
                toast(t('reader_podcast_skipped_articles', {
                    count: skippedArticles.length,
                    titles: `${titles}${more}`,
                }), { icon: '⚠️', duration: 10_000 });
            }
            if (status.error) {
                const errorMessage = status.error === 'podcast_no_readable_articles'
                    ? t('reader_podcast_no_readable_articles') : status.error;
                toast.error(`${t('reader_podcast_error_prefix', 'Error')}: ${errorMessage}`);
            }
            else if (status.result_filename) {
                await podcastInfoQuery.refetch();
            }
        } catch (error: unknown) {
            logError('reader-podcast-status', error);
        }
    };

    const handleGeneratePodcast = async (): Promise<void> => {
        setGeneratingPodcast(true);
        setPodcastProgress(t('reader_podcast_starting'));
        try {
            const generation = await generateReaderPodcast();
            if (!mounted.current) return;
            if (generation.status === 'already_running') {
                setPodcastProgress(generation.progress || t('reader_podcast_in_progress'));
            }
            pollingRef.current = setInterval(() => { void pollPodcastStatus(); }, 5_000);
        } catch (error: unknown) {
            if (!mounted.current) return;
            toast.error(t('reader_podcast_error'));
            logError('reader-podcast-generate', error);
            stopPodcastGeneration();
        }
    };

    const handleSyncAll = async (): Promise<void> => {
        setSyncing(true);
        try {
            await Promise.all([
                runScheduledTask('fetch_feeds'),
                runScheduledTask('fetch_newsletters'),
            ]);
            await Promise.all([
                articlesQuery.refetch(),
                inventoryQuery.refetch(),
                sourcesQuery.refetch(),
            ]);
        } catch (error: unknown) {
            logError('reader-sync', error);
        } finally {
            setSyncing(false);
        }
    };

    const countsBySource = useMemo(
        () => inventory ? readerCountsBySource(inventory) : new Map<number, number>(),
        [inventory],
    );
    const sourceGroups = useMemo(
        () => groupReaderSources(sources, countsBySource, locale),
        [countsBySource, locale, sources],
    );
    const articleGroups = useMemo(() => groupReaderArticles(articles, {
        today: t('reader_today'),
        yesterday: t('reader_yesterday'),
        week: t('reader_this_week'),
        month: t('reader_this_month'),
        older: t('reader_older'),
    }), [articles, t]);
    const selectedSource = useMemo(
        () => sources.find((source) => source.id === selectedSourceId) ?? null,
        [selectedSourceId, sources],
    );
    const closeArticle = (): void => {
        setFocusRequest(0);
        setArticleKey(null);
        setSelectedArticle(null);
    };
    const handleSelectSource = (sourceId: number | null): void => {
        setSelectedSourceId(sourceId);
        closeArticle();
        setMobileChannelsOpen(false);
    };

    useCloseActiveSurface(() => {
        if (!selectedArticle) return false;
        closeArticle();
        return true;
    }, selectedArticle !== null);
    const handleToggleCategory = (category: string): void => {
        setCollapsedCategories((previous) => {
            const next = new Set(previous);
            if (next.has(category)) next.delete(category);
            else next.add(category);
            return next;
        });
    };

    return <div className="relative flex h-full min-h-0 w-full flex-col overflow-hidden bg-[var(--bg-primary)] font-sans text-[var(--text-primary)]">
        <AppHeader icon={BookOpen} title={t('reader_title')}>
            <button onClick={() => { setMobileChannelsOpen(true); }} title={t('reader_open_channels')} aria-label={t('reader_open_channels')} className="md:hidden p-1.5 rounded-md hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 transition-colors" type="button"><Menu size={16} /></button>
            <RefreshButton loading={syncing} label={t('reader_sync')} onClick={() => { void handleSyncAll(); }} />
        </AppHeader>
        <div className="flex flex-1 overflow-hidden relative">
            {mobileChannelsOpen ? <button onClick={() => { setMobileChannelsOpen(false); }} className="md:hidden fixed inset-0 bg-black/40 z-40 animate-fade-in-up" aria-label={t('reader_close_channels')} type="button" /> : null}
            <ReaderChannels
                collapsedCategories={collapsedCategories}
                countsBySource={countsBySource}
                generatingPodcast={generatingPodcast}
                groups={sourceGroups}
                mobileOpen={mobileChannelsOpen}
                onClose={() => { setMobileChannelsOpen(false); }}
                onGeneratePodcast={() => { void handleGeneratePodcast(); }}
                onSelectSource={handleSelectSource}
                onToggleCategory={handleToggleCategory}
                podcastEnabled={podcastEnabled}
                podcastInfo={podcastInfo}
                onRefreshPodcast={() => { void podcastInfoQuery.refetch(); }}
                podcastProgress={podcastProgress}
                selectedSourceId={selectedSourceId}
                sourceCount={sources.length}
                unreadCount={inventory?.count ?? 0}
            />
            <ReaderArticleList
                key={selectedSourceId ?? 'all'}
                articlesLoading={articlesQuery.isPending}
                groups={articleGroups}
                locale={locale}
                onSelectArticle={handleOpenArticle}
                onClose={closeArticle}
                onEnter={(article, detached) => {
                    if (detached) {
                        openNewsWindow(article, context, () => { markRead(article); });
                        return;
                    }
                    if (selectedArticle?.id !== article.id) handleOpenArticle(article);
                    setFocusRequest(value => value + 1);
                }}
                selectedArticle={selectedArticle}
                selectedSource={selectedSource}
                totalArticles={articles.length}
            />
            {selectedArticle ? <ArticlePane
                key={selectedArticle.id}
                article={selectedArticle}
                focusRequest={focusRequest}
                loadFullContent={selectedArticleIsSummary}
                locale={locale}
                onBack={closeArticle}
                onDetach={() => {
                    openNewsWindow(selectedArticle, context, () => { markRead(selectedArticle); });
                    closeArticle();
                }}
            /> : <div className="hidden md:flex flex-1 h-full items-center justify-center bg-[var(--bg-primary)]">
                <p className="text-sm text-[var(--text-tertiary)]">{t('reader_select_article')}</p>
            </div>}
        </div>
    </div>;
}

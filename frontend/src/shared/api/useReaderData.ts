import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useRequestContext } from '../hooks/useRequestContext';
import { prepareQuery } from './prepareQuery';
import type { RequestContext } from './request-context';

import {
  createReaderSource,
  deleteReaderSource,
  fetchNewsletterAccount,
  fetchReaderArticles,
  fetchReaderInventory,
  fetchReaderPodcastInfo,
  fetchReaderPodcastStatus,
  fetchReaderSources,
  importReaderOpml,
  markReaderArticleRead,
  updateNewsletterAccount,
  type ReaderArticlesQuery,
  type ReaderArticle,
  type ReaderInventory,
  type ReaderInventoryQuery,
  type ReaderSource,
} from './reader';


export const readerQueryKeys = {
  all: ['reader'] as const,
  articles: (query: ReaderArticlesQuery, scope: RequestContext) => ['reader', 'articles', query, scope] as const,
  inventory: (query: ReaderInventoryQuery, scope: RequestContext) => ['reader', 'inventory', query, scope] as const,
  newsletterAccount: ['reader', 'newsletter-account'] as const,
  podcastInfo: (context: RequestContext) => ['reader', 'podcast', 'info', context] as const,
  podcastStatus: (context: RequestContext) => ['reader', 'podcast', 'status', context] as const,
  sources: (scope: RequestContext) => ['reader', 'sources', scope] as const,
};


function queryUsesUnreadOnly(queryKey: readonly unknown[]): boolean {
  const query = queryKey[2];
  return typeof query === 'object'
    && query !== null
    && 'unreadOnly' in query
    && query.unreadOnly === true;
}


export function prepareNews(scope: RequestContext, owner: AbortSignal) {
  const articles = { includeContent: false, unreadOnly: false };
  const inventory = { unreadOnly: true };
  prepareQuery(scope, owner, readerQueryKeys.articles(articles, scope),
    signal => fetchReaderArticles(articles, signal, scope));
  prepareQuery(scope, owner, readerQueryKeys.inventory(inventory, scope),
    signal => fetchReaderInventory(inventory, signal, scope));
  prepareQuery(scope, owner, readerQueryKeys.sources(scope), signal => fetchReaderSources(signal, scope));
}


export function useReaderSources() {
  const scope = useRequestContext();
  return useQuery({
    queryFn: ({ signal }) => fetchReaderSources(signal, scope),
    queryKey: readerQueryKeys.sources(scope),
  });
}


export function useCreateReaderSource() {
  const scope = useRequestContext();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: createReaderSource,
    onSuccess: async (source) => {
      queryClient.setQueryData<ReaderSource[]>(readerQueryKeys.sources(scope), (sources) =>
        sources ? [...sources, source] : [source],
      );
      await queryClient.invalidateQueries({ queryKey: readerQueryKeys.all });
    },
  });
}


export function useDeleteReaderSource() {
  const scope = useRequestContext();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: deleteReaderSource,
    onSuccess: async (_result, sourceId) => {
      queryClient.setQueryData<ReaderSource[]>(readerQueryKeys.sources(scope), (sources) =>
        sources?.filter((source) => source.id !== sourceId),
      );
      await queryClient.invalidateQueries({ queryKey: readerQueryKeys.all });
    },
  });
}


export function useImportReaderOpml() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: importReaderOpml,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: readerQueryKeys.all });
    },
  });
}


export function useNewsletterAccount() {
  return useQuery({
    queryFn: fetchNewsletterAccount,
    queryKey: readerQueryKeys.newsletterAccount,
  });
}


export function useUpdateNewsletterAccount() {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: updateNewsletterAccount,
    onSuccess: (account) => {
      queryClient.setQueryData(readerQueryKeys.newsletterAccount, account);
    },
  });
}


export function useReaderArticles(query: ReaderArticlesQuery) {
  const scope = useRequestContext();
  return useQuery({
    queryFn: ({ signal }) => fetchReaderArticles(query, signal, scope),
    queryKey: readerQueryKeys.articles(query, scope),
  });
}


export function useReaderInventory(query: ReaderInventoryQuery) {
  const scope = useRequestContext();
  return useQuery({
    queryFn: ({ signal }) => fetchReaderInventory(query, signal, scope),
    queryKey: readerQueryKeys.inventory(query, scope),
  });
}


export function useMarkReaderArticleRead() {
  const scope = useRequestContext();
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: ({ articleId, read }: {
      articleId: number;
      read?: boolean;
      sourceId?: number | null;
    }) =>
      markReaderArticleRead(articleId, read),
    onMutate: async ({ articleId, read = true, sourceId }) => {
      await queryClient.cancelQueries({ queryKey: readerQueryKeys.all });
      const previousArticles = queryClient.getQueriesData<ReaderArticle[]>({
        queryKey: ['reader', 'articles', {}, scope],
      });
      const previousInventories = queryClient.getQueriesData<ReaderInventory>({
        queryKey: ['reader', 'inventory', {}, scope],
      });
      for (const [queryKey, articles] of previousArticles) {
        queryClient.setQueryData<ReaderArticle[]>(
          queryKey,
          read && queryUsesUnreadOnly(queryKey)
            ? articles?.filter((article) => article.id !== articleId)
            : articles?.map((article) =>
              article.id === articleId ? { ...article, is_read: read } : article,
            ),
        );
      }
      if (read) {
        for (const [queryKey, inventory] of previousInventories) {
          if (!inventory) continue;
          const unreadOnly = queryUsesUnreadOnly(queryKey);
          queryClient.setQueryData<ReaderInventory>(queryKey, {
            ...inventory,
            count: unreadOnly ? Math.max(0, inventory.count - 1) : inventory.count,
            feeds: unreadOnly
              ? inventory.feeds.map((feed) =>
                feed.id === sourceId
                  ? { ...feed, count: Math.max(0, feed.count - 1) }
                  : feed,
              )
              : inventory.feeds,
            read_count: unreadOnly ? inventory.read_count : inventory.read_count + 1,
            unread_count: Math.max(0, inventory.unread_count - 1),
          });
        }
      }
      return { previousArticles, previousInventories };
    },
    onError: (_error, _variables, context) => {
      for (const [key, data] of context?.previousArticles ?? []) {
        queryClient.setQueryData(key, data);
      }
      for (const [key, data] of context?.previousInventories ?? []) {
        queryClient.setQueryData(key, data);
      }
    },
    onSettled: async () => {
      await queryClient.invalidateQueries({ queryKey: readerQueryKeys.all });
    },
  });
}


export function useReaderPodcastInfo(enabled = true, refetchInterval: number | false = false) {
  const context = useRequestContext();
  return useQuery({
    enabled, refetchInterval, refetchOnWindowFocus: true,
    queryFn: ({ signal }) => fetchReaderPodcastInfo(context, signal),
    queryKey: readerQueryKeys.podcastInfo(context),
  });
}

export function useReaderPodcastStatus() {
  const context = useRequestContext();
  return useQuery({
    queryFn: ({ signal }) => fetchReaderPodcastStatus(context, signal),
    queryKey: readerQueryKeys.podcastStatus(context),
    refetchInterval: query => query.state.data?.running ? 5_000 : 60_000,
    refetchOnWindowFocus: true,
  });
}

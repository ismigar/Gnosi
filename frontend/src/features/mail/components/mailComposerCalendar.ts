import { fetchIntegrations } from '../../../shared/api/integrations';
import { queryClient } from '../../../shared/api/query-client';
import { fetchVaultPages, fetchVaultTables } from '../../../shared/api/vaults';
import type { MailComposerCalendarData } from './mailComposerTypes';

const INTEGRATIONS_QUERY_KEY = ['integrations'] as const;


function fetchCachedIntegrations() {
  return queryClient.query({
    queryFn: ({ signal }: { readonly signal: AbortSignal }) => fetchIntegrations(signal),
    queryKey: INTEGRATIONS_QUERY_KEY,
    retry: false,
    staleTime: 500,
  });
}


function pageSource(metadata: unknown): string | null {
  if (!metadata || typeof metadata !== 'object' || Array.isArray(metadata)) {
    return null;
  }
  const source = (metadata as Readonly<Record<string, unknown>>).source;
  return typeof source === 'string' && source ? source : null;
}


export function selectedSources(pages: MailComposerCalendarData['pages']): Set<string> {
  return new Set(pages.map(page => pageSource(page.metadata))
    .filter((source): source is string => source !== null));
}

export async function loadComposerCalendar(): Promise<MailComposerCalendarData> {
  const [pages, integrations, tables] = await Promise.all([
    fetchVaultPages(),
    fetchCachedIntegrations(),
    fetchVaultTables(),
  ]);
  return { integrations, pages, tables };
}

import type { RequestContext } from '../../../shared/api/request-context';

export type SidebarCounts = Readonly<Record<string, number | undefined>>;

export interface SidebarCountSnapshot {
    readonly scope: RequestContext;
    readonly counts: SidebarCounts;
}

import { addDays, formatISO, startOfDay, startOfMonth, startOfWeek, endOfMonth } from 'date-fns';
import { fetchCalendarEvents, fetchCalendarList } from '../../../shared/api/calendar';
import { prepareQuery } from '../../../shared/api/prepareQuery';
import type { RequestContext } from '../../../shared/api/request-context';
import { calendarPrincipalKey, calendarQueryKeys } from '../../../shared/api/useCalendarData';
import { readLocalSources } from './useCalendarLocalSources';

// Match CalendarCanvas: local time, variable week count, exclusive end.
// Only the registered Catalan and Spanish locales override Sunday's start.
export function firstCalendarRange(now: Date, language: string, compact: boolean) {
  const weekStartsOn = /^(ca|es)(-|$)/i.test(language) ? 1 : 0;
  const start = compact ? startOfDay(now) : startOfWeek(startOfMonth(now), { weekStartsOn });
  const end = compact ? addDays(start, 1) : addDays(startOfWeek(endOfMonth(now), { weekStartsOn }), 7);
  return { includeVault: false, timeMin: formatISO(start), timeMax: formatISO(end) };
}

export function prepareCalendar(scope: RequestContext, owner: AbortSignal, language: string) {
  const principal = calendarPrincipalKey(scope);
  const { vaultId } = scope;
  const range = firstCalendarRange(new Date(), language, window.matchMedia('(max-width: 1023px)').matches);
  prepareQuery(scope, owner, calendarQueryKeys.events(range, vaultId, principal),
    signal => fetchCalendarEvents(range, signal, scope), 30_000);
  prepareQuery(scope, owner, calendarQueryKeys.calendars(undefined, vaultId, principal),
    signal => fetchCalendarList(undefined, signal, scope));
  prepareQuery(scope, owner, calendarQueryKeys.localSources(vaultId, principal),
    signal => readLocalSources(signal, scope, true));
}

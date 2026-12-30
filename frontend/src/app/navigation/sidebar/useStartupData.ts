import { useEffect } from 'react';
import { useTranslation } from 'react-i18next';
import { isCurrentScope } from '../../../shared/api/prepareQuery';
import type { RequestContext } from '../../../shared/api/request-context';
import { vaultAppFromPath } from '../../../shared/routing/vaultRouting';
import { preloadApplicationRoute } from '../../routePreload';
import type { SidebarNavItem } from './appSidebarModel';

const features = ['mail', 'reader', 'calendar', 'graph'] as const;
type Feature = typeof features[number];

async function prepare(feature: Feature, scope: RequestContext, owner: AbortSignal, language: string) {
  const active = () => !owner.aborted && isCurrentScope(scope) && vaultAppFromPath(window.location.pathname) !== feature;
  if (!active()) return;
  void preloadApplicationRoute('/' + feature);
  switch (feature) {
    case 'mail': {
      const mail = await import('../../../features/mail');
      if (active()) await mail.prepareInbox(scope, owner, active);
      break;
    }
    case 'reader': {
      const reader = await import('../../../shared/api/useReaderData');
      if (active()) reader.prepareNews(scope, owner);
      break;
    }
    case 'calendar': {
      const calendar = await import('../../../features/calendar');
      if (active()) calendar.prepareCalendar(scope, owner, language);
      break;
    }
    case 'graph': {
      const graph = await import('../../../features/graph');
      if (active()) graph.prepareGraph(scope, owner);
    }
  }
}

export function scheduleStartupData(scope: RequestContext, enabled: string, language: string) {
  const connection = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  if (!scope.vaultId || connection?.saveData || !navigator.onLine) return;
  const controller = new AbortController();
  const current = vaultAppFromPath(window.location.pathname);
  const remaining = features.filter(feature => feature !== current && enabled.split(',').includes(feature));
  let idle: number | undefined;
  let timer: ReturnType<typeof setTimeout>;
  function next() {
    if (controller.signal.aborted || !isCurrentScope(scope) || !navigator.onLine) return;
    const feature = remaining.shift();
    if (!feature) return;
    // Space out imports and reads. An unresponsive provider should never
    // prevent the next feature from preparing its own independent cache.
    void prepare(feature, scope, controller.signal, language).catch(() => undefined);
    if (remaining.length) timer = setTimeout(whenIdle, 500);
  }
  function whenIdle() {
    if (typeof window.requestIdleCallback === 'function') idle = window.requestIdleCallback(next, { timeout: 1500 });
    else next();
  }
  timer = setTimeout(whenIdle, 900);
  return () => {
    controller.abort();
    clearTimeout(timer);
    if (idle !== undefined) window.cancelIdleCallback(idle);
  };
}

export function useStartupData(items: readonly SidebarNavItem[], scope: RequestContext) {
  const { i18n } = useTranslation();
  const enabled = features.filter(feature => items.some(item => item.to === '/' + feature)).join(',');
  useEffect(() => scheduleStartupData(scope, enabled, i18n.language), [enabled, scope, i18n]);
}

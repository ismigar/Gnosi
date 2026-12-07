import { LoadingIndicator } from '../shared/ui/loading/ActivityIndicator';
import { lazy, Suspense, useEffect, useState, type ReactNode } from 'react';
import { Routes, Route, Navigate, useLocation, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import HomePage from './HomePage';
import { GraphLoadingState } from '../shared/ui/loading/GraphLoadingState';
import { PluginRoute } from '../shared/plugins/PluginGate';
import { applicationRouteLoaders } from './routePreload';
import { activateVaultSlug, getActiveVaultSlug, legacyBrowserPathToCanonical, vaultAppFromPath } from '../shared/routing/vaultRouting';

// ── Lazily loaded routes (code-splitting) ──────────────────────────
// Every heavy page drags in large libraries (BlockEditor→blocknote/tiptap,
// GraphPage→sigma/graphology, MailPage→react-pdf, CalendarPage→fullcalendar,
// MediaCenter→framer-motion). Importing them with React.lazy takes them out of the bundle
// initial: the browser only downloads the route's chunk when it's navigated to.
// HomePage stays EAGER because it's the most common startup (without a flash of
// Suspense at the start).
const VaultDashboard = lazy(applicationRouteLoaders.knowledge);
const Dashboard = lazy(applicationRouteLoaders.dashboard);
const SocialDashboard = lazy(applicationRouteLoaders.social);
const ComposerPage = lazy(applicationRouteLoaders.composer);
const MediaCenter = lazy(applicationRouteLoaders.media);
const SchedulerPage = lazy(applicationRouteLoaders.automations);
const NotebooksPage = lazy(applicationRouteLoaders.notebooks);
const MailPage = lazy(applicationRouteLoaders.mail);
const CalendarPage = lazy(applicationRouteLoaders.calendar);
const GraphPage = lazy(applicationRouteLoaders.graph);
const ReaderDashboard = lazy(applicationRouteLoaders.reader);
const ContactsPage = lazy(applicationRouteLoaders.contacts);
const LiteraturePage = lazy(applicationRouteLoaders.resources);
const ProjectPlanningPage = lazy(applicationRouteLoaders.planning);
const WebsitesPage = lazy(applicationRouteLoaders.websites);
const ZoteroReaderPage = lazy(applicationRouteLoaders.document);
const SharedPage = lazy(() => import('../features/sharing/SharedPage'));
const PublicFormPage = lazy(() => import('../features/forms/FormPage'));
const BookingPage = lazy(() => import('../features/booking/BookingPage'));

interface VaultRouteScopeProps {
  readonly children: ReactNode;
}

function VaultRouteScope({ children }: VaultRouteScopeProps) {
  const { vaultHandle } = useParams();
  const vaultSlug = vaultHandle?.startsWith('@')
    ? decodeURIComponent(vaultHandle.slice(1)).toLowerCase()
    : '';
  const [resolvedSlug, setResolvedSlug] = useState(() => (
    getActiveVaultSlug() === vaultSlug ? vaultSlug : ''
  ));
  const [missingSlug, setMissingSlug] = useState('');

  useEffect(() => {
    let alive = true;
    if (getActiveVaultSlug() === vaultSlug) {
      return () => { alive = false; };
    }
    void activateVaultSlug(vaultSlug)
      .then((vault) => {
        if (!alive) return;
        if (vault) setResolvedSlug(vaultSlug);
        else setMissingSlug(vaultSlug);
      })
      .catch(() => {
        if (alive) setMissingSlug(vaultSlug);
      });
    return () => { alive = false; };
  }, [vaultSlug]);

  const ready = getActiveVaultSlug() === vaultSlug || resolvedSlug === vaultSlug;
  if (!vaultSlug || missingSlug === vaultSlug) return <Navigate to="/" replace />;
  if (!ready) return <RouteFallback />;
  return children;
}

function LegacyVaultRedirect() {
  const location = useLocation();
  const target = legacyBrowserPathToCanonical(location.pathname);
  return <Navigate to={`${target}${location.search}${location.hash}`} replace />;
}

// Fallback while the chunk for a lazy route is downloading. Discreet and centered,
// reusing the auth bootstrap's style so there's no visual jump.
function RouteFallback() {
  const { t } = useTranslation();
  const location = useLocation();

  if (vaultAppFromPath(location.pathname) === 'graph') {
    return <GraphLoadingState />;
  }

  return (
    <div className="gnosi-route-skeleton" role="status" aria-live="polite">
      <div className="gnosi-route-skeleton__header">
        <span className="gnosi-skeleton gnosi-route-skeleton__title" />
        <span className="gnosi-skeleton gnosi-route-skeleton__action" />
      </div>
      <div className="gnosi-route-skeleton__body">
        <span className="gnosi-skeleton gnosi-route-skeleton__panel" />
        <span className="gnosi-skeleton gnosi-route-skeleton__content" />
      </div>
      <LoadingIndicator announce={false} className="self-center py-3 text-sm text-[var(--text-secondary)]">{t('common.loading')}</LoadingIndicator>
    </div>
  );
}

export function SharedRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
          <Routes>
            <Route path="/s/:token" element={<SharedPage />} />
            <Route path="/forms/:token" element={<PublicFormPage />} />
            <Route path="/book/:token" element={<BookingPage />} />
          </Routes>
        </Suspense>
  );
}

export function ApplicationRoutes() {
  return (
    <Suspense fallback={<RouteFallback />}>
        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/dashboard" element={<Dashboard />} />
          <Route path="/:vaultHandle/graph/*" element={<VaultRouteScope><GraphPage /></VaultRouteScope>} />
          <Route path="/:vaultHandle/knowledge/document" element={<VaultRouteScope><ZoteroReaderPage /></VaultRouteScope>} />
          <Route path="/:vaultHandle/knowledge/*" element={<VaultRouteScope><VaultDashboard /></VaultRouteScope>} />
          <Route path="/:vaultHandle/calendar/*" element={<VaultRouteScope><PluginRoute pluginId="calendar"><CalendarPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/reader/*" element={<VaultRouteScope><PluginRoute pluginId="feeds-reader"><ReaderDashboard /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/mail/*" element={<VaultRouteScope><PluginRoute pluginId="mail"><MailPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/automations/*" element={<VaultRouteScope><PluginRoute pluginId="automations"><SchedulerPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/social/compose/*" element={<VaultRouteScope><PluginRoute pluginId="social-publishing"><ComposerPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/social/*" element={<VaultRouteScope><PluginRoute pluginId="social-publishing"><SocialDashboard /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/media/*" element={<VaultRouteScope><PluginRoute pluginId="social-publishing"><MediaCenter /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/contacts/*" element={<VaultRouteScope><PluginRoute pluginId="contacts"><ContactsPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/planning/*" element={<VaultRouteScope><PluginRoute pluginId="project-planning"><ProjectPlanningPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/websites/*" element={<VaultRouteScope><PluginRoute pluginId="web-publishing"><WebsitesPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/resources/*" element={<VaultRouteScope><PluginRoute pluginId="resources"><LiteraturePage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/notebooks/:notebookId" element={<VaultRouteScope><PluginRoute pluginId="grounded-notebooks"><NotebooksPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/:vaultHandle/notebooks/*" element={<VaultRouteScope><PluginRoute pluginId="grounded-notebooks"><NotebooksPage /></PluginRoute></VaultRouteScope>} />
          <Route path="/graph" element={<LegacyVaultRedirect />} />
          <Route path="/vault/*" element={<LegacyVaultRedirect />} />
          <Route path="/calendar" element={<LegacyVaultRedirect />} />
          <Route path="/reader" element={<LegacyVaultRedirect />} />
          <Route path="/mail" element={<LegacyVaultRedirect />} />
          <Route path="/scheduler" element={<LegacyVaultRedirect />} />
          <Route path="/composer" element={<LegacyVaultRedirect />} />
          <Route path="/social-dashboard" element={<LegacyVaultRedirect />} />
          <Route path="/media" element={<LegacyVaultRedirect />} />
          <Route path="/contacts" element={<LegacyVaultRedirect />} />
          <Route path="/planning" element={<LegacyVaultRedirect />} />
          <Route path="/websites/*" element={<LegacyVaultRedirect />} />
          <Route path="/literature" element={<LegacyVaultRedirect />} />
          <Route path="/notebooks/*" element={<LegacyVaultRedirect />} />
          {/* Catch-all: a non-existent URL (typo, stale link, route wrongly
              written by code) used to render ONLY the layout with a blank body.
              We redirect to the home page (replace so as not to leave the bad URL in
              the history). */}
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
  );
}

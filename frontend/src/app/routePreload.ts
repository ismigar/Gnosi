import { vaultAppFromPath } from '../shared/routing/vaultRouting';


// Keep the build's route dependency manifest off the initial Home path.
// Browser module caching shares the import across startup, hover and navigation.
async function routes() {
  return (await import('./routeModules')).applicationRouteLoaders;
}

export const applicationRouteLoaders = {
  knowledge: async () => (await routes()).knowledge(),
  dashboard: async () => (await routes()).dashboard(),
  social: async () => (await routes()).social(),
  composer: async () => (await routes()).composer(),
  media: async () => (await routes()).media(),
  automations: async () => (await routes()).automations(),
  office: async () => (await routes()).office(),
  notebooks: async () => (await routes()).notebooks(),
  mail: async () => (await routes()).mail(),
  calendar: async () => (await routes()).calendar(),
  graph: async () => (await routes()).graph(),
  reader: async () => (await routes()).reader(),
  contacts: async () => (await routes()).contacts(),
  resources: async () => (await routes()).resources(),
  planning: async () => (await routes()).planning(),
  websites: async () => (await routes()).websites(),
  document: async () => (await routes()).document(),
};


export async function preloadApplicationRoute(pathname: string): Promise<void> {
  const path = pathname.split(/[?#]/, 1)[0] ?? '';
  const app = vaultAppFromPath(path);
  const key = path === '/dashboard' ? 'dashboard'
    : path === '/vault/pdf' || /^\/@[^/]+\/knowledge\/document\/?$/.test(path) ? 'document'
    : path === '/composer' || /^\/@[^/]+\/social\/compose(?:\/|$)/.test(path) ? 'composer'
    : app;
  if (!Object.hasOwn(applicationRouteLoaders, key)) return;
  try {
    await applicationRouteLoaders[key as keyof typeof applicationRouteLoaders]();
  } catch {
    // Speculative loading must not block startup or produce unhandled errors.
    // React.lazy still owns the actual navigation and its error handling.
  }
}

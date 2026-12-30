import type { BrowserContext, Route } from '@playwright/test';

import type { components } from '../../../frontend/src/generated/openapi';

const LOOPBACK_HOSTS = new Set(['localhost', '127.0.0.1', '::1']);

export interface DisposableNetworkAudit {
  externalRequests: string[];
  unknownApiRequests: string[];
}

export interface DisposableNetworkOptions {
  readonly sidebarTree?: unknown;
  /** Only API requests at this intercepted origin can use the synthetic fixtures. */
  readonly syntheticApiOrigin?: string;
}

const SYNTHETIC_USER = {
  id: 'synthetic-user',
  email: 'web-acceptance@example.invalid',
  name: 'Web Acceptance',
  workspaces: [{ id: 'synthetic-workspace', name: 'Synthetic workspace', role: 'owner' }],
};

const SYNTHETIC_VAULT = {
  id: 'synthetic-vault',
  name: 'Synthetic Knowledge',
  path: '/synthetic/gnosi/vault',
  slug: 'synthetic',
  active: true,
};

const SYNTHETIC_PAGE = {
  id: 'synthetic-page',
  title: 'Synthetic acceptance note',
  content: 'Disposable knowledge content',
  folder: '',
  metadata: { icon: '🧠', tags: ['acceptance'] },
  is_database: false,
};

const SYNTHETIC_INTERFACE_SETTINGS = {
  currency: 'EUR',
  date_format: 'locale',
  decimal_symbol: ',',
  language: 'ca',
} satisfies components['schemas']['InterfaceSettings'];

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({ status, contentType: 'application/json', body: JSON.stringify(body) });
}

function knowledgeEndpoint(pathname: string, suffix: string) {
  return (
    pathname === `/api/vault/${suffix}`
    || pathname === `/api/v1/vaults/synthetic/knowledge/${suffix}`
  );
}

async function syntheticApi(
  route: Route,
  audit: DisposableNetworkAudit,
  options: DisposableNetworkOptions,
  bookmarks: components['schemas']['BookmarkCollection'],
) {
  const request = route.request();
  const url = new URL(request.url());
  const { pathname } = url;

  if (pathname === '/api/health') {
    return json(route, { status: 'ok', gnosi_mode: 'personal', require_auth: false });
  }
  if (pathname === '/api/auth/me') return json(route, SYNTHETIC_USER);
  if (pathname === '/api/vaults') {
    return json(route, { active_path: SYNTHETIC_VAULT.path, vaults: [SYNTHETIC_VAULT] });
  }
  if (pathname === '/api/config') {
    return json(route, {
      vault_path: SYNTHETIC_VAULT.path,
      active_vault_id: SYNTHETIC_VAULT.id,
      theme: 'system',
      language: 'ca',
    });
  }
  if (pathname === '/api/config/interface' && request.method() === 'GET') {
    return json(route, SYNTHETIC_INTERFACE_SETTINGS);
  }
  if (pathname === '/api/config/editor' && request.method() === 'GET') {
    return json(route, {
      paths: { vault: SYNTHETIC_VAULT.path },
      settings: {},
      ai: { providers: {} },
    } satisfies components['schemas']['ConfigurationDocument']);
  }
  if (pathname === '/api/vault/plugins') {
    return json(route, {
      disabled: [],
      enabled_builtin: ['calendar', 'contacts', 'feeds-reader', 'grounded-notebooks', 'mail'],
      enabled_third_party: [],
      settings: {},
    });
  }
  if (pathname === '/api/vault/plugins/installed') return json(route, { plugins: [] });
  if (pathname === '/api/vault/registry') {
    return json(route, { databases: [], tables: [], views: [] });
  }
  if (pathname === '/api/vault/tables') return json(route, []);
  if (pathname === '/api/vault/bookmarks' && request.method() === 'GET') return json(route, bookmarks);
  if (pathname === '/api/vault/bookmarks/import' && request.method() === 'POST') {
    const input = request.postDataJSON() as components['schemas']['BookmarkImport'];
    for (const entry of input.entries) {
      if (!bookmarks.entries.some(existing => existing.id === entry.id)) {
        bookmarks.entries.push({ ...entry, created_at: 1_700_000_000 });
      }
    }
    if (input.sort_mode) bookmarks.sort_mode = input.sort_mode;
    return json(route, bookmarks);
  }
  if (pathname.startsWith('/api/vault/bookmarks/items/') && request.method() === 'PUT') {
    const entry = request.postDataJSON() as components['schemas']['BookmarkEntry'];
    if (decodeURIComponent(pathname.split('/').at(-1) || '') !== entry.id) return json(route, {}, 400);
    const existing = bookmarks.entries.find(value => value.id === entry.id);
    bookmarks.entries = bookmarks.entries.filter(value => value.id !== entry.id);
    bookmarks.entries.push({ ...entry, created_at: existing?.created_at ?? 1_700_000_000 });
    return json(route, bookmarks);
  }
  if (pathname === '/api/vault/reference-table') {
    return json(route, { configured: false, table_id: null });
  }
  if (pathname === '/api/vault/brain-table') {
    return json(route, {
      configured: false,
      index_field_ids: [],
      name: null,
      source_table_ids: [],
      table_id: null,
    });
  }
  if (knowledgeEndpoint(pathname, 'synced-events') && request.method() === 'GET') {
    // Match the real membership stream handshake without emitting a fake page change.
    return route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      headers: { 'cache-control': 'no-cache' },
      body: 'retry: 60000\nevent: ready\ndata: {}\n\n',
    });
  }
  if (knowledgeEndpoint(pathname, 'pages')) return json(route, [SYNTHETIC_PAGE]);
  if (knowledgeEndpoint(pathname, 'sidebar/tree')) {
    return json(route, options.sidebarTree ?? [SYNTHETIC_PAGE]);
  }
  if (knowledgeEndpoint(pathname, 'pages/synthetic-page')) return json(route, SYNTHETIC_PAGE);
  if (pathname === '/api/vault/resolve-by-title') {
    return json(route, {
      folder: '',
      id: SYNTHETIC_PAGE.id,
      matched_alias: null,
      title: SYNTHETIC_PAGE.title,
    });
  }
  if (pathname === '/api/vault/pages/synthetic-page/inline-comments') return json(route, []);
  if (pathname === '/api/vault/backlinks') return json(route, []);
  if (pathname === '/api/vault/outlinks') {
    return json(route, { links: [], relations: [], unresolved: [] });
  }
  if (pathname === '/api/vault/unlinked-mentions') return json(route, []);
  if (pathname === '/api/vault/llm-wiki/queue' && request.method() === 'GET') {
    return json(route, { concurrency: 1, items: [], limit_usd: null, paused: false, spent_usd: 0 });
  }
  if (pathname === '/api/vault/favorites') return json(route, []);
  if (pathname === '/api/vault/recent') return json(route, []);
  if (pathname === '/api/vault/trash') return json(route, []);
  if (pathname === '/api/vault/tags') return json(route, []);
  if (pathname === '/api/vault/backlinks/synthetic-page') return json(route, []);
  if (pathname === '/api/vault/outgoing-links/synthetic-page') return json(route, []);
  if (pathname === '/api/vault/page-index/status') return json(route, { status: 'ready' });
  if (pathname === '/api/vault/page-index') return json(route, { pages: [SYNTHETIC_PAGE] });
  if (['/api/reader/inventory', '/api/v1/vaults/synthetic/reader/inventory'].includes(pathname) && request.method() === 'GET') {
    return json(route, { count: 0, unread_count: 0, read_count: 0, categories: [], feeds: [], record_fields: [] });
  }
  if (request.method() === 'GET') {
    const endpoint = pathname.replace(/^\/api\/v1\/vaults\/synthetic\//, '/api/');
    if (endpoint === '/api/reader/sources' || endpoint === '/api/reader/articles'
      || endpoint === '/api/calendar/events' || endpoint === '/api/calendar/calendars') return json(route, []);
    if (endpoint === '/api/config/graph') return json(route, { settings: {} });
    if (endpoint === '/api/graph') return json(route, { nodes: [], edges: [], legend: { clusters: [], kinds: [] } });
  }
  if (pathname === '/api/integrations') return json(route, []);
  if (
    pathname === '/api/calendar/accounts'
    || pathname === '/api/calendar/calendars'
    || pathname === '/api/calendar/events'
  ) return json(route, []);
  if (
    pathname === '/api/mail/accounts'
    || pathname === '/api/mail/messages'
    || pathname === '/api/mail/views'
    || pathname === '/api/mail/tags'
  ) return json(route, []);
  if (pathname === '/api/v1/vaults/synthetic/mail/events') {
    return route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: 'event: ready\ndata: {}\n\n',
    });
  }
  if (pathname === '/api/vault/global-index' || pathname === '/api/vault/alias-index') return json(route, {});
  if (pathname === '/api/contacts' || pathname === '/api/notebooks') return json(route, []);
  if (pathname === '/api/brain/status') return json(route, { status: 'ready' });
  if (pathname === '/api/reference-libraries') return json(route, []);
  if (pathname === '/api/notifications') return json(route, []);
  if (pathname === '/api/system/notifications/events' && request.method() === 'GET') {
    return route.fulfill({
      status: 200,
      contentType: 'text/event-stream',
      body: 'event: ready\ndata: {"settings":{"enabled":true,"sound":true,"only_when_unfocused_default":false,"tray_on_close":false,"quiet_hours":{"enabled":false,"start":"22:00","end":"08:00"},"categories":{"calendar":true,"tasks":true,"scheduler":true,"agent":true,"mail":false,"system":true}}}\n\n',
    });
  }
  if (pathname === '/api/system/notifications/settings' && request.method() === 'GET') {
    return json(route, {
      enabled: true,
      sound: true,
      only_when_unfocused_default: false,
      tray_on_close: false,
      quiet_hours: { enabled: false, start: '22:00', end: '08:00' },
      categories: { calendar: true, tasks: true, scheduler: true, agent: true, mail: false, system: true },
    });
  }
  if (pathname === '/api/system/notifications' && request.method() === 'GET') {
    return json(route, { has_more: false, items: [], limit: 50, offset: 0, total: 0, unread_count: 0 });
  }
  if (pathname === '/api/system/notifications' && request.method() === 'POST') {
    return json(route, {
      created_at: '2000-01-01T00:00:00Z',
      id: 'synthetic-notification',
      is_read: false,
      level: 'INFO',
      message: '',
      title: 'Synthetic notification',
      workspace_id: 'synthetic-workspace',
    });
  }

  audit.unknownApiRequests.push(`${request.method()} ${pathname}`);
  return json(route, { detail: 'Undeclared synthetic endpoint' }, 501);
}

export async function installDisposableNetwork(
  context: BrowserContext,
  options: DisposableNetworkOptions = {},
): Promise<DisposableNetworkAudit> {
  const audit: DisposableNetworkAudit = { externalRequests: [], unknownApiRequests: [] };
  const bookmarks: components['schemas']['BookmarkCollection'] = { entries: [], sort_mode: 'manual' };
  await context.route('**/*', async (route) => {
    const url = new URL(route.request().url());
    const isApi = url.pathname.startsWith('/api/');
    const isSyntheticApi = isApi && url.origin === options.syntheticApiOrigin;
    if (!LOOPBACK_HOSTS.has(url.hostname) && !isSyntheticApi) {
      audit.externalRequests.push(`${route.request().method()} ${url.origin}${url.pathname}`);
      await route.abort('blockedbyclient');
      return;
    }
    if (isApi) {
      await syntheticApi(route, audit, options, bookmarks);
      return;
    }
    await route.continue();
  });
  return audit;
}

export async function seedDisposableBrowser(context: BrowserContext) {
  await context.addInitScript(() => {
    localStorage.setItem('gnosi_user_id', 'synthetic-user');
    localStorage.setItem('gnosi_user_email', 'web-acceptance@example.invalid');
    localStorage.setItem('gnosi_workspace_id', 'synthetic-workspace');
    localStorage.setItem('gnosi_role', 'owner');
    localStorage.setItem('activeVaultId', 'synthetic-vault');
    localStorage.setItem('i18nextLng', 'ca');
    localStorage.removeItem('gnosi-release-notes-seen');
  });
}

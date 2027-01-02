// @vitest-environment node
import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';
import ts from 'typescript';
import { describe, expect, it } from 'vitest';

function source(name: string): ts.SourceFile {
  return ts.createSourceFile(name, readFileSync(new URL(name, import.meta.url), 'utf8'), ts.ScriptTarget.Latest, true, ts.ScriptKind.TSX);
}

function collect<T>(root: ts.Node, select: (node: ts.Node) => T | undefined): T[] {
  const result: T[] = [];
  function visit(node: ts.Node): void {
    const value = select(node);
    if (value !== undefined) result.push(value);
    ts.forEachChild(node, visit);
  }
  visit(root);
  return result;
}

function declaration(file: ts.SourceFile, name: string): ts.FunctionDeclaration {
  const functions = collect(file, node => ts.isFunctionDeclaration(node) && node.name?.text === name ? node : undefined);
  expect(functions).toHaveLength(1);
  const [result] = functions;
  if (!result) throw new Error(`Missing function ${name}`);
  return result;
}

describe('application composition extraction contracts', () => {
  it('preserves every legacy route, wrapper, permission gate and source order while adding public workflows', () => {
    const file = source('./routes.tsx');
    const printer = ts.createPrinter({ removeComments: true });
    const routes = collect(file, node => ts.isJsxSelfClosingElement(node) && node.tagName.getText(file) === 'Route'
      ? printer.printNode(ts.EmitHint.Unspecified, node, file) : undefined);
    const additions = [
      '<Route path="/forms/:token" element={<PublicFormPage />}/>',
      '<Route path="/book/:token" element={<BookingPage />}/>',
    ];
    const websites = [
      '<Route path="/:vaultHandle/websites/*" element={<VaultRouteScope><PluginRoute pluginId="web-publishing"><WebsitesPage /></PluginRoute></VaultRouteScope>}/>',
      '<Route path="/websites/*" element={<LegacyVaultRedirect />}/>',
    ];
    expect(routes).toHaveLength(36);
    expect(routes.filter(route => additions.includes(route))).toEqual(additions);
    expect(routes.filter(route => websites.includes(route))).toEqual(websites);
    expect(collect(declaration(file, 'SharedRoutes'), node => ts.isJsxSelfClosingElement(node) && node.tagName.getText(file) === 'Route'
      ? printer.printNode(ts.EmitHint.Unspecified, node, file) : undefined))
      .toEqual(['<Route path="/s/:token" element={<SharedPage />}/>', ...additions]);
    const legacy = routes.filter(route => !additions.includes(route) && !websites.includes(route));
    expect(legacy).toHaveLength(32);
    const mail = '<MailPage key={notificationKey} navigationState={state}/>';
    expect(legacy).toContain(`<Route path="/:vaultHandle/mail/*" element={<VaultRouteScope><PluginRoute pluginId="mail">${mail}</PluginRoute></VaultRouteScope>}/>`);
    // Check the original ordered route contract independently of the two new props.
    const original = legacy.map(route => route.replace(mail, '<MailPage />'));
    expect(createHash('sha256').update(JSON.stringify(original)).digest('hex'))
      .toBe('e224a66814a7d55998fabd012f35fc4fb496d2a35e7a7e66a070ec2482d2224d');
  });

  it('keeps reviewed optional imports deferred and the Home page eager', () => {
    const sourceRoot = new URL('../', import.meta.url).pathname;
    const entries = ['automations', 'calendar', 'contacts', 'control-center', 'graph', 'literature', 'mail', 'media', 'meetings', 'notebooks', 'planning', 'reader', 'sharing', 'social'];
    const files = ['./App.tsx', './DetachedReader.tsx', '../features/agent/AgentChatLauncher.tsx', './routes.tsx', './routePreload.ts', './routeModules.ts', ...entries.map(feature => `../features/${feature}/index.ts`)];
    const imports = [...new Set(files.flatMap(name => collect(source(name), node => {
      if (!ts.isCallExpression(node) || node.expression.kind !== ts.SyntaxKind.ImportKeyword) return undefined;
      const target = node.arguments[0];
      return target && ts.isStringLiteral(target)
        ? new URL(target.text, new URL(name, import.meta.url)).pathname.slice(sourceRoot.length)
        : undefined;
    })))];
    expect(imports.sort()).toEqual([
      'app/DetachedReader', 'app/routeModules', 'features/reader/zotero/ZoteroReaderTab', 'features/agent/AgentChat', 'features/automations/SchedulerPage',
      'features/booking/BookingPage', 'features/calendar/CalendarPage', 'features/contacts/ContactsPage',
      'features/forms/FormPage',
      'features/control-center/Dashboard', 'features/graph/GraphPage', 'features/literature/LiteraturePage',
      'features/literature/records/AppleReadingPanel', 'features/literature/records/AppleReadingMonitor',
      'features/literature/records/process-resource/ResourceProcessingMonitor',
      'features/mail', 'features/mail/ContactMailComposer', 'features/mail/page/MailReaderWindow', 'features/mail/MailPage', 'features/media/MediaCenter', 'features/notebooks/NotebooksPage',
      'features/meetings/MeetingRecorder', 'features/meetings/MeetingReminderWatcher',
      'features/notebooks/create/NotebookCreateDialog',
      'features/planning/ProjectPlanningPage', 'features/reader', 'features/reader/page/NewsReaderWindow', 'features/reader/ReaderDashboard',
      'features/sharing/SharedPage', 'features/sharing/publishing/publicBootstrap',
      'features/social/ComposerPage', 'features/social/SocialDashboard',
      'features/vault/VaultDashboard',
      'features/websites/WebsitesPage',
    ].sort());
    const eager = collect(source('./routes.tsx'), node => ts.isImportDeclaration(node)
      && ts.isStringLiteral(node.moduleSpecifier) ? node.moduleSpecifier.text : undefined);
    expect(eager).toContain('./HomePage');
    expect(eager.filter(path => path.startsWith('../pages/'))).toEqual([]);
  });

  it('keeps the original private provider order, bypasses authentication for public links and renders App before the tooltip', () => {
    const providers = source('./AppProviders.tsx');
    const app = declaration(providers, 'AppProviders');
    expect(collect(app, node => ts.isJsxOpeningElement(node) ? node.tagName.getText(providers) : undefined))
      .toEqual(['StrictMode', 'ApiProvider', 'BrowserRouter', 'VisitGuard', 'RoutedSessionProvider']);
    const session = declaration(providers, 'RoutedSessionProvider');
    expect(collect(session, node => ts.isReturnStatement(node) && node.expression
      ? ts.createPrinter().printNode(ts.EmitHint.Expression, node.expression, providers) : undefined))
      .toEqual(['isPublicTokenPath(location.pathname) ? children : <AuthProvider>{children}</AuthProvider>']);
    const bootstrap = source('./bootstrap.tsx');
    expect(collect(bootstrap, node => ts.isJsxSelfClosingElement(node) ? node.tagName.getText(bootstrap) : undefined))
      .toEqual(['App', 'GlobalTooltip']);
  });
});

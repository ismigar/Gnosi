const assert = require('node:assert/strict');
const test = require('node:test');

const {
  DEFAULT_LABELS,
  createApplicationMenuTemplate,
  normalizeMenuLabels,
  routeEditHistory,
} = require('./application-menu');

function topLevel(template, label) {
  return template.find((item) => item.label === label);
}

test('menu labels fall back safely at the IPC boundary', () => {
  const labels = normalizeMenuLabels({ file: 'Fitxer', settings: '   ' });

  assert.equal(labels.file, 'Fitxer');
  assert.equal(labels.settings, DEFAULT_LABELS.settings);
  assert.equal(labels.help, DEFAULT_LABELS.help);
});

test('macOS menu includes settings, window creation, updates, and standard roles', () => {
  const calls = [];
  const targetWindow = { id: 'win-1' };
  const template = createApplicationMenuTemplate({
    labels: { file: 'Fitxer', newPage: 'Nova pàgina', newTab: 'Nova pestanya', newWindow: 'Nova finestra', closeTab: 'Tanca la pestanya' },
    isMac: true,
    onCheckForUpdates: () => calls.push('updates'),
    onNewPage: win => calls.push(['new-page', win]),
    onNewTab: win => calls.push(['new-tab', win]),
    onNewWindow: () => calls.push('window'),
    onCloseTab: (win) => calls.push(['close-tab', win]),
    onCloseWindow: (win) => calls.push(['close-window', win]),
    onOpenSettings: () => calls.push('settings'),
  });

  const appMenu = topLevel(template, 'Gnosi');
  const fileMenu = topLevel(template, 'Fitxer');
  assert.ok(appMenu.submenu.some((item) => item.role === 'about'));
  assert.ok(appMenu.submenu.some((item) => item.accelerator === 'CommandOrControl+,'));
  assert.equal(fileMenu.submenu[0].label, 'Nova pàgina');
  assert.equal(fileMenu.submenu[0].accelerator, 'Command+N');
  assert.equal(fileMenu.submenu[1].label, 'Nova pestanya');
  assert.equal(fileMenu.submenu[1].accelerator, 'CommandOrControl+T');
  assert.equal(fileMenu.submenu[2].label, 'Nova finestra');
  assert.equal(fileMenu.submenu[2].accelerator, 'Command+Shift+N');
  assert.equal(fileMenu.submenu[3].label, 'Tanca la pestanya');
  assert.equal(fileMenu.submenu[3].accelerator, 'CommandOrControl+W');
  assert.equal(fileMenu.submenu[4].label, DEFAULT_LABELS.closeWindow);
  assert.equal(fileMenu.submenu[4].accelerator, 'CommandOrControl+Shift+W');

  appMenu.submenu.find((item) => item.label === DEFAULT_LABELS.checkForUpdates).click();
  appMenu.submenu.find((item) => item.accelerator === 'CommandOrControl+,').click();
  fileMenu.submenu[0].click(null, targetWindow);
  fileMenu.submenu[1].click(null, targetWindow);
  fileMenu.submenu[2].click();
  fileMenu.submenu[3].click(null, targetWindow);
  fileMenu.submenu[4].click(null, targetWindow);
  assert.deepEqual(calls, [
    'updates',
    'settings',
    ['new-page', targetWindow],
    ['new-tab', targetWindow],
    'window',
    ['close-tab', targetWindow],
    ['close-window', targetWindow],
  ]);
});

test('production View menu excludes reload and developer tools', () => {
  const production = createApplicationMenuTemplate({ isMac: true, isDev: false });
  const development = createApplicationMenuTemplate({ isMac: true, isDev: true });

  const productionRoles = topLevel(production, DEFAULT_LABELS.view).submenu.map((item) => item.role);
  const developmentRoles = topLevel(development, DEFAULT_LABELS.view).submenu.map((item) => item.role);
  assert.ok(!productionRoles.includes('reload'));
  assert.ok(!productionRoles.includes('toggleDevTools'));
  assert.ok(developmentRoles.includes('reload'));
  assert.ok(developmentRoles.includes('toggleDevTools'));
  assert.ok(
    !topLevel(development, 'Gnosi').submenu.some(
      (item) => item.label === DEFAULT_LABELS.checkForUpdates,
    ),
  );
});

test('non-macOS menus keep settings discoverable under File', () => {
  const template = createApplicationMenuTemplate({ isMac: false });
  const fileMenu = topLevel(template, DEFAULT_LABELS.file);
  const helpMenu = topLevel(template, DEFAULT_LABELS.help);

  assert.equal(fileMenu.submenu[2].accelerator, 'CommandOrControl+N');
  assert.ok(fileMenu.submenu.some((item) => item.accelerator === 'CommandOrControl+,'));
  assert.ok(fileMenu.submenu.some((item) => item.role === 'quit'));
  assert.ok(helpMenu.submenu.some((item) => item.label === DEFAULT_LABELS.checkForUpdates));
});

test('macOS Edit shortcuts route to the focused Gnosi grid and otherwise use native undo', async () => {
  const calls = [];
  let handled = true;
  let url = 'app://gnosi/@principal/knowledge';
  const contents = {
    isDestroyed: () => false, isLoading: () => false, isCrashed: () => false,
    getURL: () => url, executeJavaScript: async source => { calls.push(source); return handled; },
    undo: () => calls.push('native-undo'), redo: () => calls.push('native-redo'),
  };
  const template = createApplicationMenuTemplate({
    isMac: true, onEditHistory: (window, redo) => routeEditHistory(window.webContents, redo),
  });
  const [undo, redo] = topLevel(template, DEFAULT_LABELS.edit).submenu;
  assert.equal(undo.accelerator, 'Command+Z');
  assert.equal(redo.accelerator, 'Command+Shift+Z');
  await undo.click(null, { webContents: contents });
  assert.match(calls[0], /\[data-vault-table-scroll\]/);
  assert.match(calls[0], /shiftKey: false/);
  assert.equal(calls.length, 1);
  handled = false;
  await redo.click(null, { webContents: contents });
  assert.match(calls[1], /shiftKey: true/);
  assert.equal(calls[2], 'native-redo');
  url = 'https://example.com/';
  await routeEditHistory(contents, false);
  assert.deepEqual(calls.slice(3), ['native-undo']);
});

test('builds the navigation hierarchy from available commands and targets the chosen window', () => {
  const calls = [];
  const win = {};
  const menu = createApplicationMenuTemplate({ isMac: true, labels: {
    'group.go': 'Ves a', 'group.control': 'Centre de control', 'group.ai': 'IA',
    'cmd.go.nav-back': 'Enrere', 'cmd.control.nav-personal': 'Automatitzacions personals',
    'cmd.ai.ai-models': 'Models', 'cmd.ai.bad value': 'Invalid', 'group.publish': 'Publicació',
  }, onMenuCommand: (...args) => calls.push(args) });
  const go = topLevel(menu, 'Ves a').submenu;
  const ai = topLevel(menu, 'IA').submenu;
  assert.equal(topLevel(go, 'Publicació'), undefined);
  assert.deepEqual(ai.map(item => item.label ?? '-'), ['Models', '-', 'Automatitzacions personals']);
  topLevel(ai, 'Models').click(null, win);
  topLevel(go, 'Centre de control').submenu[0].click(null, win);
  assert.deepEqual(calls, [[win, 'ai-models'], [win, 'nav-personal']]);
});

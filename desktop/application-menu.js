const HELP_LINKS = require('./help-links.json');

const DEFAULT_LABELS = Object.freeze({
  about: 'About Gnosi',
  checkForUpdates: 'Check for Updates…',
  settings: 'Settings…',
  services: 'Services',
  hide: 'Hide Gnosi',
  hideOthers: 'Hide Others',
  showAll: 'Show All',
  quit: 'Quit Gnosi',
  file: 'File',
  newPage: 'New Page',
  newTab: 'New Tab',
  newWindow: 'New Window',
  closeTab: 'Close Tab',
  closeWindow: 'Close Window',
  edit: 'Edit',
  undo: 'Undo',
  redo: 'Redo',
  cut: 'Cut',
  copy: 'Copy',
  paste: 'Paste',
  pasteAndMatchStyle: 'Paste and Match Style',
  delete: 'Delete',
  selectAll: 'Select All',
  view: 'View',
  reload: 'Reload',
  forceReload: 'Force Reload',
  toggleDeveloperTools: 'Toggle Developer Tools',
  actualSize: 'Actual Size',
  zoomIn: 'Zoom In',
  zoomOut: 'Zoom Out',
  toggleFullScreen: 'Toggle Full Screen',
  window: 'Window',
  minimize: 'Minimize',
  zoom: 'Zoom',
  bringAllToFront: 'Bring All to Front',
  help: 'Help',
  helpCenter: 'Help center',
  gettingStarted: 'Getting started',
  documentation: 'User documentation',
});

function normalizeMenuLabels(labels) {
  const candidate = labels && typeof labels === 'object' ? labels : {};
  return Object.fromEntries(
    Object.entries(DEFAULT_LABELS).map(([key, fallback]) => [
      key,
      typeof candidate[key] === 'string' && candidate[key].trim()
        ? candidate[key].trim()
        : fallback,
    ]),
  );
}

// macOS handles the Edit menu accelerator before dispatching it to the
// renderer. Offer it to a focused record grid, then preserve native undo
// for text inputs and everything outside that grid.
async function routeEditHistory(contents, redo) {
  if (!contents || contents.isDestroyed()) return;
  let handled = false;
  try {
    const url = new URL(contents.getURL());
    if (url.protocol === 'app:' && url.hostname === 'gnosi' && !contents.isLoading() && !contents.isCrashed()) {
      handled = await contents.executeJavaScript(`(() => {
        const target = document.activeElement;
        if (!(target instanceof HTMLElement) || !target.closest('[data-vault-table-scroll]')
          || target.isContentEditable || target.closest('input, textarea, select')) return false;
        return !target.dispatchEvent(new KeyboardEvent('keydown', {
          key: 'z', code: 'KeyZ', metaKey: true, shiftKey: ${redo ? 'true' : 'false'},
          bubbles: true, cancelable: true,
        }));
      })()`);
    }
  } catch {
    // A window can navigate or close between activating the menu and dispatch.
  }
  if (!handled && !contents.isDestroyed()) {
    if (redo) contents.redo();
    else contents.undo();
  }
}

function createApplicationMenuTemplate({
  labels,
  isDev = false,
  isMac = process.platform === 'darwin',
  onCheckForUpdates = () => {},
  onNewPage = () => {},
  onNewTab = () => {},
  onNewWindow = () => {},
  onCloseTab = () => {},
  onCloseWindow = (_browserWindow) => {},
  onOpenDocumentation = () => {},
  onOpenHelp = () => {},
  onOpenGettingStarted = () => {},
  onOpenSettings = () => {},
  onEditHistory,
} = {}) {
  const text = normalizeMenuLabels(labels);
  const template = [];

  if (isMac) {
    template.push({
      label: 'Gnosi',
      submenu: [
        { label: text.about, role: 'about' },
        ...(!isDev ? [{ label: text.checkForUpdates, click: onCheckForUpdates }] : []),
        { type: 'separator' },
        {
          label: text.settings,
          accelerator: 'CommandOrControl+,',
          click: onOpenSettings,
        },
        { type: 'separator' },
        { label: text.services, role: 'services', submenu: [] },
        { type: 'separator' },
        { label: text.hide, role: 'hide' },
        { label: text.hideOthers, role: 'hideOthers' },
        { label: text.showAll, role: 'unhide' },
        { type: 'separator' },
        { label: text.quit, role: 'quit' },
      ],
    });
  }

  const fileSubmenu = [
    {
      label: text.newPage,
      ...(isMac ? { accelerator: 'Command+N' } : {}),
      click: (_menuItem, browserWindow) => onNewPage(browserWindow),
    },
    {
      label: text.newTab,
      accelerator: 'CommandOrControl+T',
      click: (_menuItem, browserWindow) => onNewTab(browserWindow),
    },
    {
      label: text.newWindow,
      accelerator: isMac ? 'Command+Shift+N' : 'CommandOrControl+N',
      click: onNewWindow,
    },
    {
      label: text.closeTab,
      accelerator: 'CommandOrControl+W',
      click: (_menuItem, browserWindow) => onCloseTab(browserWindow),
    },
    {
      label: text.closeWindow,
      accelerator: 'CommandOrControl+Shift+W',
      click: (_menuItem, browserWindow) => onCloseWindow(browserWindow),
    },
  ];
  if (!isMac) {
    fileSubmenu.push(
      { type: 'separator' },
      {
        label: text.settings,
        accelerator: 'CommandOrControl+,',
        click: onOpenSettings,
      },
      { type: 'separator' },
      { label: text.quit, role: 'quit' },
    );
  }
  template.push({ label: text.file, submenu: fileSubmenu });

  template.push({
    label: text.edit,
    submenu: [
      ...(isMac && typeof onEditHistory === 'function' ? [
        { label: text.undo, accelerator: 'Command+Z', click: (_item, win) => onEditHistory(win, false) },
        { label: text.redo, accelerator: 'Command+Shift+Z', click: (_item, win) => onEditHistory(win, true) },
      ] : [
        { label: text.undo, role: 'undo' },
        { label: text.redo, role: 'redo' },
      ]),
      { type: 'separator' },
      { label: text.cut, role: 'cut' },
      { label: text.copy, role: 'copy' },
      { label: text.paste, role: 'paste' },
      { label: text.pasteAndMatchStyle, role: 'pasteAndMatchStyle' },
      { label: text.delete, role: 'delete' },
      { label: text.selectAll, role: 'selectAll' },
    ],
  });

  const viewSubmenu = [];
  if (isDev) {
    viewSubmenu.push(
      { label: text.reload, role: 'reload' },
      { label: text.forceReload, role: 'forceReload' },
      { label: text.toggleDeveloperTools, role: 'toggleDevTools' },
      { type: 'separator' },
    );
  }
  viewSubmenu.push(
    { label: text.actualSize, role: 'resetZoom' },
    { label: text.zoomIn, role: 'zoomIn' },
    { label: text.zoomOut, role: 'zoomOut' },
    { type: 'separator' },
    { label: text.toggleFullScreen, role: 'togglefullscreen' },
  );
  template.push({ label: text.view, submenu: viewSubmenu });

  template.push({
    label: text.window,
    role: 'windowMenu',
    submenu: [
      { label: text.minimize, role: 'minimize' },
      { label: text.zoom, role: 'zoom' },
      ...(isMac
        ? [
            { type: 'separator' },
            { label: text.bringAllToFront, role: 'front' },
          ]
        : []),
    ],
  });

  template.push({
    label: text.help,
    role: 'help',
    submenu: [
      { label: text.helpCenter, click: onOpenHelp },
      { label: text.gettingStarted, click: onOpenGettingStarted },
      { label: text.documentation, click: onOpenDocumentation },
      ...(!isMac && !isDev
        ? [
            { type: 'separator' },
            { label: text.checkForUpdates, click: onCheckForUpdates },
          ]
        : []),
    ],
  });

  return template;
}

function documentationUrl(locale, topic = '', engineering = false) {
  const base = typeof locale === 'string' ? locale.trim().toLowerCase().replaceAll('_', '-').split('-')[0] : 'en';
  const language = HELP_LINKS.locales.includes(base) ? base : 'en';
  const prefix = language === 'en' ? '' : `${language}/`;
  const article = !engineering && HELP_LINKS.topics.includes(topic) ? `${topic}/` : '';
  return `${HELP_LINKS.origin}${engineering ? HELP_LINKS.engineeringPath : HELP_LINKS.learnPath}${prefix}${article}`;
}

module.exports = {
  documentationUrl,
  DEFAULT_LABELS,
  createApplicationMenuTemplate,
  normalizeMenuLabels,
  routeEditHistory,
};

const { app, BrowserWindow, ipcMain, Menu, Notification, Tray, nativeImage, protocol, net, shell, dialog, powerMonitor } = require('electron');
const path = require('path');
const fs = require('fs');
const { launchBackend, stopBackend } = require('./backend-process');
const { launchConfiguredBackend, vaultDialogOptions, persistSelection } = require('./vault-startup');
const { resolveVaultFolder } = require('./vault-folders');
const { offerInstallerCleanup } = require('./installer-cleanup');
const { prepareDesktopProfile, resolveDataPath } = require('./profile-startup');

// Protect the 2.x profile before the updater or any Chromium session can open it.
let startupAllowed = false;
try {
  startupAllowed = prepareDesktopProfile(app, process.env);
  if (!startupAllowed) app.exit(0);
} catch (error) {
  try {
    dialog.showErrorBox('Gnosi — profile protection', String(error?.message || error));
  } finally {
    app.exit(1);
  }
}

let { autoUpdater } = require('electron-updater');
const { SparkleUpdater } = require('./sparkle-updater');
const { createApplicationMenuTemplate, routeEditHistory, documentationUrl } = require('./application-menu');
const {
  getPackagedBackendEnvironment,
  getPackagedBackendExecutable,
  selectBackendPort,
} = require('./backend-launch');
const { buildMacInstallerUrl, getUpdateInstallMode, readMacSignature } = require('./update-policy');
const { isTrustedRendererUrl } = require('./ipc-security');
const { isGoogleSignInNavigation, openGoogleSignIn, googleSignInErrorMessage, fetchGoogleSignInRedirect } = require('./google-sign-in');
const { isMicrosoftSignInNavigation, openMicrosoftSignIn, microsoftSignInErrorMessage } = require('./microsoft-sign-in');
const { registerIpcHandlers } = require('./ipc-handlers');
const { createNotificationBridge, createTrayController } = require('./native-notifications');
const { backendStartupMessage } = require('./startup-errors');
const { registerRendererRecovery } = require('./renderer-recovery');
const { proxyBackendRequest } = require('./backend-proxy');
const { createAgentWorkspace } = require('./agent-workspace');
const appleBooksSecret = require('node:crypto').randomBytes(32).toString('hex');
const workspaceSelectionSecret = require('node:crypto').randomBytes(32).toString('hex');
const agentWorkspace = createAgentWorkspace({ BrowserWindow, dialog, shell, selectionSecret: workspaceSelectionSecret });

const isDev = process.argv.includes('--dev');
if (process.platform === 'win32' && typeof app.setAppUserModelId === 'function') {
  app.setAppUserModelId('com.gnosi.cervell-digital');
}
let updateInstallMode = getUpdateInstallMode(process.platform,
  process.platform === 'darwin' && app.isPackaged && !isDev ? readMacSignature(process.execPath) : '');

// Register the `app://` privileged scheme before app ready. The packaged
// frontend is served from this scheme (see registerAppProtocol + createWindow),
// so it keeps a stable, non-`file://` origin. Relative `fetch('/api/...')`
// calls then resolve to `app://gnosi/api/...` and are proxied to the local
// backend by the handler below. `supportFetchAPI` + `stream` are required for
// fetch and large upload/download bodies to work from the scheme.
protocol.registerSchemesAsPrivileged([
  {
    scheme: 'app',
    privileges: {
      standard: true,
      secure: true,
      supportFetchAPI: true,
      stream: true,
      bypassCSP: false,
    },
  },
]);

const mainWindows = new Set();
let backendProcess = null;
let backendHandle = null;
let backendReady = false;
let quitting = false;
let backendStoppedForUpdate = false;
let updateState = { status: 'idle', installMode: updateInstallMode };
let notificationBridge = null;
const trayIconFile = process.platform === 'win32' ? 'icon.ico' : 'icon.png';
const trayIconPath = app.isPackaged
  ? path.join(process.resourcesPath, 'assets', trayIconFile)
  : path.join(__dirname, 'assets', trayIconFile);
const trayController = createTrayController({
  platform: process.platform,
  TrayClass: Tray,
  MenuClass: Menu,
  nativeImageModule: nativeImage,
  iconPath: trayIconPath,
  openOrFocusWindow: () => {
    const window = getPreferredMainWindow() || openMainWindow();
    if (window && !window.isDestroyed()) {
      if (window.isMinimized()) window.restore();
      window.show();
      window.focus();
    }
  },
  quitApp: () => app.quit(),
  log,
});

let backendPort = 5002;
const FRONTEND_PORT = 5173;

function log(...args) {
  console.log(`[Main]`, new Date().toISOString(), ...args);
}

function publishUpdateState(nextState) {
  updateState = { ...updateState, ...nextState };
  for (const window of mainWindows) {
    if (!window.isDestroyed()) {
      window.webContents.send('update-status', updateState);
    }
  }
}

function getBackendURL() {
  return `http://localhost:${backendPort}`;
}

// MIME types for the static asset handler. Covers everything Vite emits under
// `frontend/dist`; falls back to `application/octet-stream`.
const MIME_BY_EXT = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.woff': 'font/woff',
  '.woff2': 'font/woff2',
  '.ttf': 'font/ttf',
  '.otf': 'font/otf',
  '.eot': 'application/vnd.ms-fontobject',
  '.wasm': 'application/wasm',
  '.txt': 'text/plain; charset=utf-8',
  '.map': 'application/json; charset=utf-8',
};

function mimeFor(filePath) {
  return MIME_BY_EXT[path.extname(filePath).toLowerCase()] || 'application/octet-stream';
}

// Resolves an `app://gnosi/<path>` request to a file under `frontend/dist`.
// `gnosi` is the scheme host, so the pathname already starts at the asset root
// (e.g. `/assets/index.js`, `/favicon.svg`). Only extensionless paths use the
// SPA fallback. A missing file-like asset must stay a 404: returning index.html
// for a missing embedded reader host renders the application inside its iframe.
function resolveAssetPath(urlStr) {
  let urlPath = '/';
  try {
    urlPath = decodeURIComponent(new URL(urlStr).pathname);
  } catch {
    urlPath = '/';
  }
  const segments = urlPath.split('/').filter(Boolean);
  const distRoot = path.join(process.resourcesPath, 'frontend', 'dist');
  const relPath = segments.join('/');
  const absPath = path.resolve(distRoot, relPath || 'index.html');

  // Prevent path traversal outside distRoot.
  if (!absPath.startsWith(distRoot + path.sep) && absPath !== distRoot) {
    return path.join(distRoot, 'index.html');
  }
  // Files with an extension are served if present; extensionless paths fall
  // back to the SPA entry (BrowserRouter history routing).
  if (path.extname(absPath)) {
    return fs.existsSync(absPath) && fs.statSync(absPath).isFile() ? absPath : null;
  }
  return path.join(distRoot, 'index.html');
}

// Registers `app://` as the origin for the packaged frontend. Requests under
// `/api` are proxied to the local backend over the main-process session (so
// the `gnosi_session` cookie jar is shared automatically); everything else is
// served from `frontend/dist` with SPA fallback.
function registerAppProtocol() {
  protocol.handle('app', async (request) => {
    if (!isTrustedRendererUrl(request.url, false)) {
      return new Response('Forbidden application origin', { status: 403 });
    }
    const url = new URL(request.url);
    const isApi = url.pathname === '/api' || url.pathname.startsWith('/api/');

    if (isApi) {
      // Build the backend URL from scratch. We CANNOT use `new URL(request.url,
      // getBackendURL())` because request.url is absolute (scheme `app://`), so
      // the base argument is ignored and net.fetch would re-enter this handler
      // → infinite loop. Reconstruct explicitly from pathname + search.
      const backendUrl = `${getBackendURL()}${url.pathname}${url.search}`;
      // Use the default session's cookie jar while bounding optional previews.
      return proxyBackendRequest(request, backendUrl, (url, init) => net.fetch(url, init),
        undefined, process.platform === 'darwin' ? appleBooksSecret : undefined);
    }

    // Static asset from frontend/dist.
    const filePath = resolveAssetPath(request.url);
    if (!filePath) {
      return new Response('Application asset not found', {
        status: 404,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' },
      });
    }
    try {
      const data = await fs.promises.readFile(filePath);
      return new Response(data, {
        status: 200,
        headers: { 'Content-Type': mimeFor(filePath) },
      });
    } catch (err) {
      log('Asset not found:', filePath, err.message);
      return new Response(`Not found: ${path.basename(filePath)}`, {
        status: 404,
        headers: { 'Content-Type': 'text/plain; charset=utf-8' },
      });
    }
  });
}

async function startBackend() {
  log('Starting backend...');
  const bundled = getPackagedBackendExecutable(process.resourcesPath, process.platform);
  if (!isDev && (!fs.existsSync(bundled) || !fs.statSync(bundled).isFile())) {
    throw Object.assign(new Error('The packaged backend is missing'), { code: 'GNOSI_BACKEND_MISSING' });
  }
  if (!isDev) backendPort = await selectBackendPort(backendPort);
  if (quitting) return;
  const environment = isDev
    ? { ...process.env, LOGGING_LEVEL: 'info' }
    : getPackagedBackendEnvironment(process.env, app.getPath('userData'), backendPort);
  if (process.platform === 'darwin') environment.GNOSI_APPLE_BOOKS_SECRET = appleBooksSecret;
  environment.GNOSI_DESKTOP_SELECTION_SECRET = workspaceSelectionSecret;
  const launch = environment => launchBackend({
    executable: isDev ? (process.platform === 'win32' ? 'python' : 'python3') : bundled,
    args: isDev ? ['-m', 'uvicorn', 'backend.server:app', '--host', '127.0.0.1',
      '--port', String(backendPort)] : [],
    cwd: path.join(__dirname, '..'),
    environment,
    healthUrl: `${getBackendURL()}/api/health`,
    onSpawn: child => {
      backendProcess = child;
      child.once('exit', () => { backendReady = false; });
    },
    onOutput: output => log('Backend:', output.trim()),
  });
  backendHandle = isDev ? await launch(environment) : await launchConfiguredBackend({
    environment,
    launch,
    chooseDirectory: options => dialog.showOpenDialog(options),
    showRecoveryDialog: options => dialog.showMessageBox(options),
    backendCwd: path.join(__dirname, '..'),
    locale: app.getLocale(),
    isQuitting: () => quitting,
  });
  if (!backendHandle) {
    backendProcess = null;
    startupAllowed = false;
    if (!quitting) app.quit();
    return;
  }
  backendReady = true;
}

async function getBackendStatus() {
  return { running: backendReady && !quitting && backendHandle ? await backendHandle.isRunning() : false };
}

function getPreferredMainWindow() {
  const focusedWindow = BrowserWindow.getFocusedWindow();
  if (focusedWindow && mainWindows.has(focusedWindow) && !focusedWindow.isDestroyed()) {
    return focusedWindow;
  }
  return Array.from(mainWindows).reverse().find((window) => !window.isDestroyed()) || null;
}

function canUseMainWindows() {
  return startupAllowed && backendReady && !quitting;
}

function openMainWindow() {
  return canUseMainWindows() ? createWindow() : null;
}

function sendToMainWindow(channel, payload) {
  if (!canUseMainWindows()) return;
  const window = getPreferredMainWindow() || openMainWindow();
  if (!window) return;
  const send = () => {
    if (canUseMainWindows() && !window.isDestroyed()) {
      window.show();
      window.focus();
      window.webContents.send(channel, payload);
    }
  };

  if (window.webContents.isLoading()) {
    window.webContents.once('did-finish-load', send);
  } else {
    send();
  }
}

function checkForUpdatesFromMenu() {
  if (!canUseMainWindows()) return;
  if (['downloading', 'downloaded', 'installing'].includes(updateState.status)) return;
  publishUpdateState({ status: 'checking', userInitiated: true, error: undefined });
  autoUpdater.checkForUpdates().catch((err) => {
    log('Manual update check failed:', err.message);
    publishUpdateState({ status: 'error', userInitiated: true, error: err.message });
  });
}

function closeTargetWindow(targetWindow) {
  const window = targetWindow || BrowserWindow.getFocusedWindow();
  if (window && !window.isDestroyed()) {
    window.close();
  }
}

function sendDocumentCommand(targetWindow, channel, ...payload) {
  const window = targetWindow || getPreferredMainWindow();
  if (window && mainWindows.has(window) && !window.isDestroyed()
      && !window.webContents.isLoading() && !window.webContents.isCrashed()) {
    window.webContents.send(channel, ...payload);
  }
}

function closeActiveTabOrWindow(targetWindow) {
  const window = targetWindow || BrowserWindow.getFocusedWindow();
  if (!window || window.isDestroyed()) return;
  if (!mainWindows.has(window) || window.webContents.isLoading() || window.webContents.isCrashed()) {
    window.close();
    return;
  }
  window.webContents.send('close-active-tab');
}

let usage;

function installApplicationMenu(labels, locale = app.getLocale()) {
  const openHelp = (topic = '', engineering = false) => {
    void shell.openExternal(documentationUrl(locale, topic, engineering)).catch((err) => {
      log('Failed to open help:', err.message);
    });
  };
  const template = createApplicationMenuTemplate({
    labels,
    onMenuCommand: (window, id) => sendDocumentCommand(window, 'menu-command', id),
    isDev,
    onCheckForUpdates: checkForUpdatesFromMenu,
    onNewPage: targetWindow => sendDocumentCommand(targetWindow, 'new-page'),
    onNewTab: targetWindow => sendDocumentCommand(targetWindow, 'new-tab'),
    onNewWindow: openMainWindow,
    onCloseTab: closeActiveTabOrWindow,
    onCloseWindow: closeTargetWindow,
    onOpenHelp: () => openHelp(),
    onOpenGettingStarted: () => openHelp('getting-started'),
    onOpenDocumentation: () => openHelp(),
    onOpenSettings: () => sendToMainWindow('open-settings'),
    onEditHistory: (targetWindow, redo) => {
      const window = targetWindow || BrowserWindow.getFocusedWindow();
      if (window && !window.isDestroyed()) void routeEditHistory(window.webContents, redo);
    },
  });
  if (usage) template.find(item => item.role === 'help').submenu.push(usage.menu(locale));
  Menu.setApplicationMenu(Menu.buildFromTemplate(template));
}

function createWindow(readerFragment = null) {
  const window = new BrowserWindow({
    width: readerFragment ? 900 : 1400,
    height: readerFragment ? 780 : 900,
    minWidth: readerFragment ? 460 : 1024,
    minHeight: readerFragment ? 360 : 768,
    title: 'Gnosi',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
      additionalArguments: !isDev && backendHandle?.vaultSelectionId
        ? [`--gnosi-vault-selection=${backendHandle.vaultSelectionId}`] : [],
      preload: path.join(__dirname, 'preload.js'),
      webSecurity: true
    },
    show: false,
    backgroundColor: '#f8fafc'
  });
  mainWindows.add(window);
  registerRendererRecovery({ window, dialog, locale: app.getLocale(), isQuitting: () => quitting,
    record: (reason, exitCode) => {
      log('Renderer stopped:', reason, exitCode);
      try {
        const directory = app.getPath('logs');
        fs.mkdirSync(directory, { recursive: true });
        fs.appendFileSync(path.join(directory, 'renderer-exits.jsonl'), JSON.stringify({ at: new Date().toISOString(), reason, exitCode }) + '\n', { mode: 0o600 });
      } catch { log('Renderer diagnostic could not be recorded'); }
    },
  });

  // A hidden Wayland window may finish loading without receiving a first-paint
  // notification. Do not leave New Window permanently invisible in that case.
  let shown = false;
  const showLoadedWindow = () => {
    if (shown || !canUseMainWindows() || window.isDestroyed()) return;
    shown = true;
    void usage?.report();
    window.show();
    if (isDev) window.webContents.openDevTools();
  };
  window.once('ready-to-show', showLoadedWindow);
  window.webContents.once('did-finish-load', showLoadedWindow);
  
  if (isDev) {
    window.loadURL(`http://localhost:${FRONTEND_PORT}`);
    window.webContents.openDevTools();
  } else {
    // Load from the `app://` scheme so the packaged frontend shares a stable
    // origin and `/api/...` requests are proxied to the backend by the handler
    // registered in registerAppProtocol().
    const fragment = readerFragment ? '#' + readerFragment : '';
    window.loadURL('app://gnosi/index.html' + fragment);
  }
  
  window.on('closed', () => {
    mainWindows.delete(window);
  });

  let openingProviderSignIn = false;
  // Keep Settings alive while the system browser owns the provider login.
  const preventUntrustedNavigation = (event, url) => {
    const microsoft = isMicrosoftSignInNavigation(url, isDev);
    if (microsoft || isGoogleSignInNavigation(url, isDev)) {
      event.preventDefault();
      if (openingProviderSignIn) return;
      openingProviderSignIn = true;
      const provider = microsoft ? 'Microsoft' : 'Google';
      const openSignIn = microsoft ? openMicrosoftSignIn : openGoogleSignIn;
      const errorMessage = microsoft ? microsoftSignInErrorMessage : googleSignInErrorMessage;
      void openSignIn(url, {
        backendURL: getBackendURL(),
        fetch: (address, options) => fetchGoogleSignInRedirect(
          requestOptions => net.request(requestOptions), address, options),
        openExternal: address => shell.openExternal(address),
        locale: app.getLocale(),
      }).catch((error) => {
        log('Could not start ' + provider + ' sign-in:', error.message);
        dialog.showErrorBox('Gnosi — ' + provider, errorMessage(app.getLocale()));
      }).finally(() => { openingProviderSignIn = false; });
      return;
    }
    // A trusted window must not retain its preload bridge after remote navigation.
    if (!isTrustedRendererUrl(url, isDev)) event.preventDefault();
  };
  window.webContents.on('will-navigate', preventUntrustedNavigation);
  window.webContents.on('will-redirect', preventUntrustedNavigation);
  
  window.webContents.setWindowOpenHandler(({ url }) => {
    // Never hand the supplied URL to a privileged child. Only the opaque
    // rendezvous ID can select the reader in another ordinary Gnosi window.
    const reader = /^app:\/\/gnosi\/index\.html#((?:news|mail)-reader=[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/.exec(url);
    if (!isDev && reader && canUseMainWindows() && isTrustedRendererUrl(window.webContents.getURL(), false)) {
      createWindow(reader[1]);
    } else if (/^tel:\+?[0-9]{1,15}$/.test(url) && isTrustedRendererUrl(window.webContents.getURL(), isDev)) {
      const [call, cancel, failed] = {
        ca: ['Truca', 'Cancel·la', 'No s’ha pogut obrir l’aplicació de trucades.'],
        es: ['Llamar', 'Cancelar', 'No se ha podido abrir la aplicación de llamadas.'],
        fr: ['Appeler', 'Annuler', 'Impossible d’ouvrir l’application d’appel.'],
      }[app.getLocale().slice(0, 2)] || ['Call', 'Cancel', 'Could not open the calling app.'];
      void dialog.showMessageBox(window, {
        type: 'question', message: call + ' · ' + url.slice(4), buttons: [call, cancel], defaultId: 1, cancelId: 1,
      }).then(({ response }) => {
        if (response === 0 && !window.isDestroyed()) return shell.openExternal(url);
      }).catch(() => dialog.showErrorBox('Gnosi', failed));
    } else if (url.startsWith('http:') || url.startsWith('https:')) {
      void shell.openExternal(url).catch((err) => {
        log('Failed to open external URL:', err.message);
      });
    }
    return { action: 'deny' };
  });

  window.webContents.on('did-fail-load', (event, errorCode, errorDescription) => {
    log('Failed to load:', errorCode, errorDescription);
  });

  return window;
}

async function recoverBackendAfterUpdateFailure() {
  if (!backendStoppedForUpdate || quitting) return;
  backendStoppedForUpdate = false;
  try {
    await startBackend();
  } catch (error) {
    log('Backend recovery after update failure failed:', error.message);
  }
}

function setupAutoUpdater() {
  if (isDev) {
    log('Auto-updater disabled in dev mode');
    return;
  }
  if (process.platform === 'darwin' && app.isPackaged) {
    try {
      autoUpdater = new SparkleUpdater({ resourcesPath: process.resourcesPath });
      updateInstallMode = 'automatic';
      publishUpdateState({ installMode: updateInstallMode });
    } catch (error) {
      // Old installations retain the one-time DMG migration. A broken bridge
      // never turns off verification or attempts to replace an unverified app.
      log('Sparkle unavailable; using the installer fallback:', error.message);
      publishUpdateState({ installMode: updateInstallMode });
    }
  }
  
  autoUpdater.logger = require('electron-log');
  autoUpdater.logger.transports.file.level = 'info';
  autoUpdater.autoDownload = false;
  autoUpdater.autoInstallOnAppQuit = false;

  autoUpdater.on('checking-for-update', () => {
    log('Checking for update...');
    publishUpdateState({ status: 'checking' });
  });
  
  autoUpdater.on('update-available', (info) => {
    log('Update available:', info.version);
    publishUpdateState({
      status: 'available',
      version: info.version,
      installMode: updateInstallMode,
      userInitiated: false,
      error: undefined,
    });
  });
  
  autoUpdater.on('update-not-available', () => {
    log('Update not available');
    publishUpdateState({ status: 'not-available', userInitiated: false, error: undefined });
  });
  
  autoUpdater.on('error', (err) => {
    log('Auto-updater error:', err.message);
    publishUpdateState({ status: 'error', error: err.message });
    void recoverBackendAfterUpdateFailure();
  });
  
  autoUpdater.on('download-progress', (progress) => {
    publishUpdateState({
      status: 'downloading', 
      percent: progress.percent 
    });
  });
  
  autoUpdater.on('update-downloaded', (info) => {
    log('Update downloaded:', info.version);
    publishUpdateState({ status: 'downloaded', version: info.version });
  });
  
  autoUpdater.checkForUpdates().catch((err) => {
    log('Initial update check failed:', err.message);
  });

  // Long-running sessions should discover releases without requiring a restart.
  const updateTimer = setInterval(() => {
    if (!canUseMainWindows() || updateState.userInitiated
      || !['idle', 'not-available', 'error'].includes(updateState.status)) return;
    autoUpdater.checkForUpdates().catch((err) => {
      log('Background update check failed:', err.message);
    });
  }, 15 * 60 * 1000);
  updateTimer.unref();
}

function setupIPC() {
  let choosingContainer = false;
  registerIpcHandlers({
    ipcMain, mainWindows, isDev,
    workspaceOperation: (contents, request) => {
      const owner = BrowserWindow.fromWebContents(contents);
      if (!owner) throw new Error('Workspace owner unavailable');
      return agentWorkspace.operation(owner, request);
    },
    pickFilesystem: async options => {
      const owner = getPreferredMainWindow();
      let mode = options.mode;
      // Windows and Linux native panels offer either files or directories.
      if (mode === 'any' && process.platform !== 'darwin') {
        const choice = { type: 'question', message: options.title,
          buttons: [options.fileLabel, options.folderLabel, options.cancelLabel],
          defaultId: 0, cancelId: 2 };
        const answer = owner ? await dialog.showMessageBox(owner, choice) : await dialog.showMessageBox(choice);
        if (answer.response === 2) return { canceled: true, entries: [] };
        mode = answer.response === 1 ? 'folder' : 'file';
      }
      const properties = mode === 'folder' ? ['openDirectory']
        : mode === 'any' ? ['openFile', 'openDirectory'] : ['openFile'];
      if (options.multiple && mode !== 'folder') properties.push('multiSelections');
      const pickerOptions = { title: options.title, properties,
        ...(options.initialPath && path.isAbsolute(options.initialPath) ? { defaultPath: options.initialPath } : {}) };
      const selection = owner ? await dialog.showOpenDialog(owner, pickerOptions) : await dialog.showOpenDialog(pickerOptions);
      if (selection.canceled) return { canceled: true, entries: [] };
      const entries = await Promise.all(selection.filePaths.map(async selectedPath => ({
        path: selectedPath, isDir: (await fs.promises.stat(selectedPath)).isDirectory(),
      })));
      return { canceled: false, entries };
    },
    chooseVaultContainer: async () => {
      if (choosingContainer) return false;
      choosingContainer = true;
      try {
        const selection = await dialog.showOpenDialog(vaultDialogOptions(app.getLocale()));
        if (selection.canceled || !selection.filePaths[0] || quitting) return false;
        const folder = resolveVaultFolder(selection.filePaths[0]);
        const environment = getPackagedBackendEnvironment(process.env, app.getPath('userData'), backendPort);
        if (isDev || environment.DIGITAL_BRAIN_VAULT_PATH || environment.VAULT_HOST_PATH) {
          throw new Error('The vault location is controlled by the launch environment.');
        }
        const dataDirectory = resolveDataPath(environment.GNOSI_DATA_DIR, path.join(__dirname, '..'), require('node:os').homedir());
        persistSelection(path.join(dataDirectory, 'desktop-vault.json'), folder,
          require('node:crypto').randomUUID());
        app.relaunch();
        app.quit();
        return true;
      } catch (error) {
        dialog.showErrorBox('Gnosi', String(error?.message || error));
        return false;
      } finally { choosingContainer = false; }
    },
    getAppVersion: () => app.getVersion(),
    closeWindow: (sender) => {
      const window = BrowserWindow.fromWebContents(sender);
      if (window && mainWindows.has(window) && !window.isDestroyed()) {
        window.close();
      }
    },
    getBackendURL, getBackendStatus,
    getUpdateState: () => updateState,
    publishUpdateState, installApplicationMenu, buildMacInstallerUrl,
    openExternal: url => shell.openExternal(url),
    downloadUpdate: () => autoUpdater.downloadUpdate(),
    quitAndInstall: async () => {
      // Release the bundled backend's files before an installer replaces them.
      // Keep the normal before-quit path for all other exits.
      if (notificationBridge) {
        notificationBridge.stop();
        notificationBridge = null;
      }
      if (backendProcess) {
        await stopBackend(backendProcess);
        backendStoppedForUpdate = true;
      }
      backendProcess = null;
      backendHandle = null;
      backendReady = false;
      try {
        autoUpdater.quitAndInstall(true, true);
      } catch (error) {
        await recoverBackendAfterUpdateFailure();
        throw error;
      }
    },
    createFormFillerWindow: options => new BrowserWindow(options),
    log,
  });
}

if (startupAllowed) app.whenReady().then(async () => {
  if (quitting) return;
  log('App ready');
  const platform = { darwin: 'macos', win32: 'windows', linux: 'linux' }[process.platform];
  if (app.isPackaged && !isDev && platform) {
    usage = require('./usage').createUsage({
      directory: app.getPath('userData'), version: app.getVersion(), platform, dialog,
    });
    app.on('browser-window-focus', (_, window) => {
      if (mainWindows.has(window)) void usage.report();
    });
  }

  // Replace Electron's English development menu immediately. The renderer
  // synchronizes translated labels after its configured interface language is
  // resolved.
  installApplicationMenu();
  setupIPC();

  // Register the `app://` scheme handler before any window loads from it.
  registerAppProtocol();

  try {
    await startBackend();
    if (quitting || !startupAllowed) return;
    log('Backend started');
  } catch (err) {
    if (quitting) return;
    log('Backend start failed:', err.message);
    startupAllowed = false;
    const message = backendStartupMessage(app.getLocale(), err);
    dialog.showErrorBox(message.title, message.message);
    app.quit();
    return;
  }

  openMainWindow();
  notificationBridge = createNotificationBridge({
    getBackendURL,
    NotificationClass: Notification,
    isAnyWindowFocused: () => Array.from(mainWindows).some(w => !w.isDestroyed() && w.isFocused()),
    focusOrOpenWindow: () => {
      const window = getPreferredMainWindow() || openMainWindow();
      if (window && !window.isDestroyed()) {
        if (window.isMinimized()) window.restore();
        window.show();
        window.focus();
      }
    },
    sendNavigateTarget: payload => sendToMainWindow('navigate-notification', payload),
    onSettingsUpdate: settings => {
      trayController.setEnabled(settings.tray_on_close === true);
    },
    log,
  });
  notificationBridge.start();
  setupAutoUpdater();
  if (usage) setInterval(() => {
    if (mainWindows.has(BrowserWindow.getFocusedWindow()) && powerMonitor.getSystemIdleTime() < 300) {
      void usage.report();
    }
  }, 3600000).unref();
  if (!isDev) void offerInstallerCleanup({ platform: process.platform,
    isInstalled: app.isInApplicationsFolder?.() === true,
    installedApp: path.resolve(path.dirname(process.execPath), '../..'),
    locale: app.getLocale(), dialog, shell,
  }).catch(error => log('Installer cleanup unavailable:', error.message));
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin' && !trayController.shouldKeepRunningOnWindowClose()) {
    app.quit();
  }
});

app.on('activate', () => {
  if (mainWindows.size === 0) {
    openMainWindow();
  }
});

app.on('second-instance', () => {
  if (!canUseMainWindows()) return;
  const window = [...mainWindows].find(candidate => !candidate.isDestroyed());
  if (window) {
    if (window.isMinimized()) window.restore();
    window.focus();
  } else {
    openMainWindow();
  }
});

app.on('before-quit', (event) => {
  if (quitting) return;
  quitting = true;
  backendReady = false;
  if (notificationBridge) {
    notificationBridge.stop();
    notificationBridge = null;
  }
  trayController.stop();
  if (!backendProcess) return;
  event.preventDefault();
  stopBackend(backendProcess).catch(error => {
    log('Backend shutdown failed:', error.message);
  }).finally(() => app.quit());
});

process.on('uncaughtException', (error) => {
  log('Uncaught exception:', error.message);
});

process.on('unhandledRejection', (reason, promise) => {
  log('Unhandled rejection:', reason);
});

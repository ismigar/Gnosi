const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

/** Load the actual main module with all operational effects replaced by test doubles. */
function loadMainRuntime({
  isDev = false, prepareProfile = () => true, initialize = true, bundleExists = false,
  launchBackend = () => assert.fail('Backend must not start in this fixture'),
  stopBackend = async () => {},
  selectBackendPort = async () => 43123,
  locale = 'en', resourcesPath = '/fixture/resources',
  platform = 'darwin', isPackaged = false, sparkleUpdater,
  onWindowCreated = () => {},
  fetchResponse,
  userDataPath = '/fixture/user-data',
  showOpenDialog = async () => ({ canceled: true, filePaths: [] }),
  showMessageBox = async () => ({ response: 1 }),
} = {}) {
  const desktopRoot = path.dirname(__dirname);
  const calls = [];
  const handlers = new Map();
  const protocols = new Map();
  const windows = [];
  const readyCallbacks = [];
  const exits = [];
  const lifecycle = new Map();
  const intervals = [];
  let menu = [];
  class BrowserWindow extends EventEmitter {
    constructor(options) {
      super();
      this.options = options;
      this.destroyed = false;
      this.webContents = Object.assign(new EventEmitter(), {
        mainFrame: { url: '', detached: false },
        getURL: () => this.webContents.mainFrame.url,
        isDestroyed: () => this.destroyed,
        setWindowOpenHandler: (handler) => { this.openHandler = handler; },
        openDevTools: () => calls.push('devtools'),
        executeJavaScript: async (script) => { calls.push({ script }); },
        send: (channel, payload) => calls.push({ channel, payload }),
        isLoading: () => false,
        isCrashed: () => false,
      });
      windows.push(this);
      calls.push('window-created');
      onWindowCreated(this, calls);
    }
    isDestroyed() { return this.destroyed; }
    loadURL(url) {
      this.webContents.mainFrame = { url, detached: false };
      calls.push({ loadURL: url });
      return Promise.resolve();
    }
    show() { calls.push('window-shown'); }
    focus() {}
    close() { calls.push('window-closed'); }
    static getFocusedWindow() { return null; }
    static fromWebContents(contents) { return windows.find(window => window.webContents === contents) || null; }
  }
  const electron = {
    app: {
      isPackaged,
      whenReady: () => ({ then: callback => { readyCallbacks.push(callback); } }),
      on: (event, callback) => lifecycle.set(event, callback),
      exit: code => exits.push(code),
      quit: () => calls.push('quit'),
      relaunch: () => calls.push('relaunch'),
      getPath: () => userDataPath,
      getLocale: () => locale,
      getVersion: () => { calls.push('version'); return '3.0.0-rc.1'; },
    },
    BrowserWindow,
    dialog: { showOpenDialog, showMessageBox, showErrorBox: (title, message) => calls.push({ errorBox: { title, message } }) },
    ipcMain: {
      handle: (channel, handler) => {
        assert.ok(!handlers.has(channel), `Duplicate handler: ${channel}`);
        handlers.set(channel, handler);
      },
    },
    Menu: {
      buildFromTemplate: (template) => template,
      setApplicationMenu: template => { menu = template; calls.push('menu-installed'); },
    },
    protocol: {
      registerSchemesAsPrivileged: () => {},
      handle: (scheme, handler) => protocols.set(scheme, handler),
    },
    net: { request: options => {
      const request = new EventEmitter();
      request.abort = () => { request.emit('close'); };
      request.end = () => {
        calls.push({ backendUrl: options.url, method: options.method });
        Promise.resolve().then(async () => {
          const response = fetchResponse ? await fetchResponse(options.url, options) : new Response('', { status: 401 });
          const location = response.headers.get('location');
          if (location) {
            request.emit('redirect', response.status, 'GET', location, {});
            request.emit('error', new Error('Redirect was cancelled'));
          } else request.emit('response', { statusCode: response.status });
        }).catch(error => { request.emit('error', error); });
      };
      return request;
    }, fetch: async (url, init) => {
      calls.push({ backendUrl: url, method: init.method });
      if (fetchResponse) return fetchResponse(url, init);
      return new Response('{"status":"ok"}', { headers: { 'content-type': 'application/json' } });
    } },
    shell: { openExternal: async (url) => { calls.push({ external: url }); } },
    Notification: Object.assign(function FakeNotification(opts) {
      return Object.assign(new EventEmitter(), { options: opts, show() { calls.push({ notification: opts }); } });
    }, { isSupported: () => true }),
    Tray: function FakeTray() {
      return Object.assign(new EventEmitter(), { setToolTip() {}, setContextMenu() {}, destroy() {} });
    },
    nativeImage: { createFromPath: (p) => p },
  };
  const updater = Object.assign(new EventEmitter(), {
    downloadUpdate: async () => { calls.push('download'); },
    quitAndInstall: (...args) => { calls.push({ installOptions: args }); calls.push('install'); },
    checkForUpdates: async () => { calls.push('check-updates'); },
  });
  const http = {
    get: (url, callback) => {
      calls.push({ healthUrl: url });
      callback({ statusCode: 200 });
      return { on() {}, setTimeout() {}, destroy() {} };
    },
  };
  const source = fs.readFileSync(path.join(desktopRoot, 'main.js'), 'utf8');
  const api = vm.runInNewContext(`${source}\n;({setupIPC, createWindow, registerAppProtocol, mainWindows, startBackend, getBackendStatus, setUpdateState(value) { updateState = value; }})`, {
    require: (name) => {
      if (name === 'electron') return electron;
      if (name === './profile-startup') return { ...require(path.join(desktopRoot, name)), prepareDesktopProfile: prepareProfile };
      if (['node:os', 'node:crypto'].includes(name)) return require(name);
      if (name === './backend-launch') return { ...require(path.join(desktopRoot, name)), selectBackendPort };
      if (name === './backend-process') return { launchBackend, stopBackend };
      if (name === './installer-cleanup') return require(path.join(desktopRoot, name));
      if (name === 'electron-updater') return { autoUpdater: updater };
      if (name === './sparkle-updater' && sparkleUpdater) return { SparkleUpdater: function () { return sparkleUpdater; } };
      if (name === 'electron-log') return { transports: { file: { level: 'info' } } };
      if (name === 'http') return http;
      if (name === 'child_process') return { spawn: () => assert.fail('Backend must not start in this fixture') };
      if (name === 'path') return path;
      if (name === 'fs') return {
        ...fs,
        existsSync: file => file.startsWith('/fixture/resources/python/') ? bundleExists : fs.existsSync(file),
        statSync: file => file.startsWith('/fixture/resources/python/')
          ? { isFile: () => bundleExists } : fs.statSync(file),
      };
      if (name === './native-notifications') {
        const real = require(path.join(desktopRoot, name));
        return {
          ...real,
          createNotificationBridge: options => real.createNotificationBridge({
            ...options,
            httpModule: { get: () => ({ on() {}, destroy() {} }) },
          }),
        };
      }
      if (['./usage', './agent-workspace', './application-menu', './backend-launch', './vault-startup', './vault-folders', './update-policy', './sparkle-updater', './ipc-security', './ipc-handlers', './startup-errors', './renderer-recovery', './backend-proxy', './google-sign-in', './microsoft-sign-in'].includes(name)) {
        return require(path.join(desktopRoot, name));
      }
      throw new Error(`Unexpected main-process dependency: ${name}`);
    },
    process: { argv: isDev ? ['--dev'] : [], platform, resourcesPath, execPath: '/fixture/Gnosi', env: {}, on() {} },
    __dirname: desktopRoot,
    console: { log: (...args) => calls.push({ log: args }) },
    URL, Headers, Response, setTimeout,
    setInterval: (callback, milliseconds) => {
      intervals.push({ callback, milliseconds });
      return { unref() {} };
    },
  }, { filename: 'main.js' });
  if (initialize) {
    api.setupIPC();
    api.registerAppProtocol();
  }
  return { get menu() { return menu; }, ...api, calls, handlers, protocols, windows, BrowserWindow, readyCallbacks, exits, lifecycle, updater, intervals,
    clickMenu(label, browserWindow) {
      const item = menu.flatMap(group => group.submenu || []).find(item => item.label === label);
      assert.equal(typeof item?.click, 'function', `Missing menu action: ${label}`);
      return item.click(item, browserWindow);
    },
  };
}

function senderEvent(window, frame = window.webContents.mainFrame) {
  return { sender: window.webContents, senderFrame: frame };
}

module.exports = { loadMainRuntime, senderEvent };

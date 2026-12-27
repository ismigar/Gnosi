const { contextBridge, ipcRenderer } = require('electron');

// Run before application scripts issue their first request. A successful native
// folder selection supersedes the previous renderer identity, not its preferences.
// The persisted selection ID makes reloads and new windows preserve later normal
// switches between libraries until the user explicitly chooses another folder.
function applyNativeVaultSelection() {
  if (typeof process === 'undefined' || typeof window === 'undefined'
      || window.location.protocol !== 'app:' || window.location.hostname !== 'gnosi') return;
  const selectionId = process.argv.find(arg => arg.startsWith('--gnosi-vault-selection='))?.split('=')[1];
  if (!selectionId || !/^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(selectionId)) return;
  const storage = window.localStorage;
  const appliedKey = 'gnosi_desktop_vault_selection';
  if (storage.getItem(appliedKey) === selectionId) return;
  for (const key of ['gnosi_active_vault', 'gnosi_active_vault_slug',
    'gnosi_active_vault_name', 'gnosi_vault_catalog']) storage.removeItem(key);
  document.cookie = 'gnosi_active_vault=; path=/; SameSite=Lax; max-age=0';
  storage.setItem(appliedKey, selectionId);
}

applyNativeVaultSelection();

/** @typedef {import('./ipc-contract').DesktopUpdateState} DesktopUpdateState */
/** @typedef {import('./ipc-contract').DesktopRequestChannel} DesktopRequestChannel */

/** @param {unknown} value @returns {value is Record<string, unknown>} */
function isRecord(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/** @param {unknown} value @returns {value is DesktopUpdateState} */
function isUpdateState(value) {
  if (!isRecord(value)) return false;
  return typeof value.status === 'string'
    && ['idle', 'checking', 'not-available', 'available', 'downloading',
      'downloaded', 'installing', 'manual-download', 'error'].includes(value.status)
    && (value.installMode === undefined || value.installMode === 'manual' || value.installMode === 'automatic')
    && (value.percent === undefined || (typeof value.percent === 'number' && Number.isFinite(value.percent)))
    && (value.version === undefined || typeof value.version === 'string')
    && (value.error === undefined || typeof value.error === 'string')
    && (value.userInitiated === undefined || typeof value.userInitiated === 'boolean');
}

/** @param {unknown} value @returns {DesktopUpdateState} */
function readUpdateState(value) {
  if (!isUpdateState(value)) throw new TypeError('Invalid desktop update state');
  return value;
}

/** @param {unknown} value @returns {string} */
function readString(value) {
  if (typeof value !== 'string') throw new TypeError('Invalid desktop string response');
  return value;
}

/** @param {unknown} value @returns {boolean} */
function readBoolean(value) {
  if (typeof value !== 'boolean') throw new TypeError('Invalid desktop boolean response');
  return value;
}

/** @param {unknown} value @returns {import('./ipc-contract').FilesystemPickResult} */
function readFilesystemPick(value) {
  if (!isRecord(value) || typeof value.canceled !== 'boolean' || !Array.isArray(value.entries)) {
    throw new TypeError('Invalid native picker response');
  }
  /** @type {import('./ipc-contract').FilesystemPickResult['entries'][number][]} */
  const entries = [];
  for (const entry of value.entries) {
    if (!isRecord(entry) || typeof entry.path !== 'string' || typeof entry.isDir !== 'boolean') {
      throw new TypeError('Invalid native picker entry');
    }
    entries.push({ path: entry.path, isDir: entry.isDir });
  }
  return { canceled: value.canceled, entries };
}

/** @param {unknown} value @returns {import('./ipc-contract').BackendStatus} */
function readBackendStatus(value) {
  if (!isRecord(value) || typeof value.running !== 'boolean') {
    throw new TypeError('Invalid desktop backend status');
  }
  return { running: value.running };
}

/** @param {unknown} value @returns {void} */
function readVoid(value) {
  if (value !== undefined) throw new TypeError('Unexpected desktop response');
}

/**
 * Decode responses at the untyped Electron boundary. No generic IPC function
 * is exposed to the renderer, and transport rejections remain rejections.
 * @template T
 * @param {DesktopRequestChannel} channel
 * @param {(value: unknown) => T} decode
 * @param {unknown[]} args
 * @returns {Promise<T>}
 */
async function invoke(channel, decode, ...args) {
  /** @type {unknown} */
  const value = await ipcRenderer.invoke(channel, ...args);
  return decode(value);
}

/** @param {unknown} value @returns {import('./ipc-contract').NotificationNavigatePayload} */
function readNotificationNavigate(value) {
  if (!isRecord(value) || !isRecord(value.actionTarget)) {
    throw new TypeError('Invalid notification navigation payload');
  }
  return {
    ...(typeof value.id === 'string' ? { id: value.id } : {}),
    ...(typeof value.category === 'string' ? { category: value.category } : {}),
    actionTarget: value.actionTarget,
  };
}

/**
 * @param {'new-page' | 'new-tab' | 'menu-command' | 'open-settings' | 'update-status' | 'close-active-tab' | 'navigate-notification'} channel
 * @param {(_event: Electron.IpcRendererEvent, payload: unknown) => void} listener
 * @returns {import('./ipc-contract').DesktopSubscription}
 */
function subscribe(channel, listener) {
  ipcRenderer.on(channel, listener);
  let active = true;
  return () => {
    if (!active) return;
    active = false;
    ipcRenderer.removeListener(channel, listener);
  };
}

/** @type {import('./ipc-contract').GnosiElectronApi} */
const electronAPI = {
  workspaceOperation: request => invoke('workspace-operation', value => {
    if (!isRecord(value)) throw new TypeError('Invalid workspace response');
    return value;
  }, request),
  chooseVaultContainer: () => invoke('choose-vault-container', readBoolean),
  pickFilesystem: options => invoke('pick-filesystem', readFilesystemPick, options),
  getAppVersion: () => invoke('get-app-version', readString),
  getBackendStatus: () => invoke('get-backend-status', readBackendStatus),
  // Backend base URL for the collaboration WebSocket (see main.js IPC). HTTP
  // calls stay relative and go through the `app://` proxy handler.
  getBackendURL: () => invoke('get-backend-url', readString),
  getUpdateStatus: () => invoke('get-update-status', readUpdateState),
  downloadUpdate: () => invoke('download-update', readUpdateState),
  installUpdate: () => invoke('install-update', readUpdateState),
  setApplicationMenu: (labels, locale) => invoke('set-application-menu', readBoolean, { labels, ...(locale === undefined ? {} : { locale }) }),
  openFormFiller: (url, profile) => invoke('open-form-filler', readVoid, { url, profile }),
  closeWindow: () => invoke('close-window', readVoid),
  
  onUpdateStatus: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected an update callback');
    return subscribe('update-status', (_event, data) => callback(readUpdateState(data)));
  },
  
  removeUpdateListener: () => {
    ipcRenderer.removeAllListeners('update-status');
  },

  onNewPage: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected a new page callback');
    return subscribe('new-page', () => callback());
  },

  onNewTab: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected a new tab callback');
    return subscribe('new-tab', () => callback());
  },

  onMenuCommand: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected a menu callback');
    return subscribe('menu-command', (_event, id) => {
      if (typeof id === 'string' && /^[a-zA-Z0-9._:-]{1,200}$/.test(id)) callback(id);
    });
  },

  onOpenSettings: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected a settings callback');
    return subscribe('open-settings', () => callback());
  },

  removeOpenSettingsListener: () => {
    ipcRenderer.removeAllListeners('open-settings');
  },

  onCloseActiveTab: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected a close-tab callback');
    return subscribe('close-active-tab', () => callback());
  },

  removeCloseActiveTabListener: () => {
    ipcRenderer.removeAllListeners('close-active-tab');
  },

  onNavigateNotification: (callback) => {
    if (typeof callback !== 'function') throw new TypeError('Expected a notification navigation callback');
    return subscribe('navigate-notification', (_event, data) => callback(readNotificationNavigate(data)));
  },

  removeNavigateNotificationListener: () => {
    ipcRenderer.removeAllListeners('navigate-notification');
  },
};

contextBridge.exposeInMainWorld('electronAPI', electronAPI);

// @ts-check
'use strict';

const { execFile } = require('node:child_process');
const http = require('node:http');

const MAC_NOTIFICATION_SCRIPT = [
  'on run argv',
  '  if item 3 of argv is "silent" then',
  '    display notification (item 2 of argv) with title (item 1 of argv)',
  '  else',
  '    display notification (item 2 of argv) with title (item 1 of argv) sound name "default"',
  '  end if',
  'end run',
].join('\n');

/**
 * Parse complete SSE frames from a rolling text buffer.
 * @param {string} buffer
 * @param {(event: { name: string; data: string }) => void} onEvent
 * @returns {string} remaining incomplete buffer
 */
function parseSseBuffer(buffer, onEvent) {
  const normalized = buffer.replace(/\r\n/g, '\n');
  let remainder = normalized;
  let splitIndex = remainder.indexOf('\n\n');
  while (splitIndex !== -1) {
    const rawFrame = remainder.slice(0, splitIndex);
    remainder = remainder.slice(splitIndex + 2);
    let eventName = 'message';
    /** @type {string[]} */
    const dataLines = [];
    for (const line of rawFrame.split('\n')) {
      if (!line || line.startsWith(':')) continue;
      if (line.startsWith('event:')) {
        eventName = line.slice(6).trim() || 'message';
      } else if (line.startsWith('data:')) {
        dataLines.push(line.slice(5).trimStart());
      }
    }
    if (dataLines.length > 0) {
      onEvent({ name: eventName, data: dataLines.join('\n') });
    }
    splitIndex = remainder.indexOf('\n\n');
  }
  return remainder;
}

/**
 * @param {unknown} value
 * @returns {value is Record<string, unknown>}
 */
function isRecord(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Subscribe Electron's main process directly to the local backend SSE stream
 * and display native OS notifications on macOS, Windows, and Linux.
 *
 * @param {{
 *   getBackendURL: () => string;
 *   NotificationClass: typeof import('electron').Notification;
 *   isAnyWindowFocused: () => boolean;
 *   focusOrOpenWindow: () => void;
 *   sendNavigateTarget: (payload: { id?: string; category?: string; actionTarget: Record<string, unknown> }) => void;
 *   onSettingsUpdate?: (settings: Record<string, unknown>) => void;
 *   httpModule?: Pick<typeof http, 'get'>;
 *   platform?: NodeJS.Platform;
 *   runMacNotification?: (args: string[], callback: (error: Error | null) => void) => void;
 *   log?: (...args: unknown[]) => void;
 * }} options
 */
function createNotificationBridge(options) {
  const {
    getBackendURL,
    NotificationClass,
    isAnyWindowFocused,
    focusOrOpenWindow,
    sendNavigateTarget,
    onSettingsUpdate = () => {},
    httpModule = http,
    platform = process.platform,
    runMacNotification = (args, callback) => {
      execFile('/usr/bin/osascript', args, { timeout: 5000 }, callback);
    },
    log = () => {},
  } = options;

  let stopped = false;
  let retryDelayMs = 1000;
  /** @type {import('node:http').ClientRequest | null} */
  let activeRequest = null;
  /** @type {NodeJS.Timeout | null} */
  let reconnectTimer = null;
  /** Keep active OS Notification instances alive until click/close so GC never drops click handlers. */
  const activeNotifications = new Set();

  /** @param {Record<string, unknown>} payload */
  function showNativeNotification(payload) {
    if (payload.deliver_os !== true) return false;
    if (payload.only_when_unfocused === true && isAnyWindowFocused()) return false;
    if (typeof NotificationClass.isSupported === 'function' && !NotificationClass.isSupported()) {
      return false;
    }

    const title = typeof payload.title === 'string' && payload.title.trim() ? payload.title.trim() : 'Gnosi';
    const body = typeof payload.message === 'string' ? payload.message : '';
    const silent = payload.silent === true;

    const notif = new NotificationClass({ title, body, silent });
    activeNotifications.add(notif);
    const cleanup = () => {
      activeNotifications.delete(notif);
    };
    notif.once('close', cleanup);
    notif.once('failed', () => {
      if (!activeNotifications.delete(notif)) return;
      log('Native notification failed');
      if (platform !== 'darwin') return;
      // Pass notification text as arguments, never as executable AppleScript.
      const clean = (/** @type {string} */ value) => value.replace(/\0/g, '');
      runMacNotification(
        ['-e', MAC_NOTIFICATION_SCRIPT, '--', clean(title), clean(body), silent ? 'silent' : 'sound'],
        error => { if (error) log('macOS notification fallback failed'); },
      );
    });
    notif.once('click', () => {
      cleanup();
      focusOrOpenWindow();
      if (isRecord(payload.action_target)) {
        sendNavigateTarget({
          ...(typeof payload.id === 'string' ? { id: payload.id } : {}),
          ...(typeof payload.category === 'string' ? { category: payload.category } : {}),
          actionTarget: payload.action_target,
        });
      }
    });
    notif.show();
    return true;
  }

  /** @param {{ name: string; data: string }} frame */
  function handleSseFrame(frame) {
    if (frame.name === 'ping') return;
    /** @type {unknown} */
    let parsed;
    try {
      parsed = JSON.parse(frame.data);
    } catch {
      return;
    }
    if (!isRecord(parsed)) return;

    if (frame.name === 'ready' && isRecord(parsed.settings)) {
      onSettingsUpdate(parsed.settings);
      return;
    }
    if (frame.name === 'settings_updated') {
      onSettingsUpdate(parsed);
      return;
    }
    if (frame.name === 'notification') {
      showNativeNotification(parsed);
    }
  }

  function scheduleReconnect() {
    if (stopped || reconnectTimer) return;
    const delay = retryDelayMs;
    retryDelayMs = Math.min(retryDelayMs * 2, 15000);
    reconnectTimer = setTimeout(() => {
      reconnectTimer = null;
      connect();
    }, delay);
    if (typeof reconnectTimer.unref === 'function') {
      reconnectTimer.unref();
    }
  }

  function connect() {
    if (stopped) return;
    const baseUrl = getBackendURL();
    let streamUrl;
    try {
      streamUrl = new URL('/api/system/notifications/events', baseUrl);
    } catch (error) {
      log('Invalid notification stream URL:', error);
      return;
    }
    if (streamUrl.protocol !== 'http:' || !['127.0.0.1', 'localhost', '[::1]'].includes(streamUrl.hostname)) {
      log('Refusing non-loopback notification stream URL:', streamUrl.toString());
      return;
    }

    let sseBuffer = '';
    const req = httpModule.get(streamUrl, res => {
      if (res.statusCode !== 200) {
        res.resume();
        scheduleReconnect();
        return;
      }
      retryDelayMs = 1000;
      res.setEncoding('utf8');
      res.on('data', chunk => {
        sseBuffer = parseSseBuffer(sseBuffer + String(chunk), handleSseFrame);
      });
      res.on('end', () => {
        if (!stopped) scheduleReconnect();
      });
      res.on('error', () => {
        if (!stopped) scheduleReconnect();
      });
    });

    activeRequest = req;
    if (typeof req.on === 'function') {
      req.on('socket', socket => {
        if (typeof socket.unref === 'function') {
          socket.unref();
        }
      });
      req.on('error', () => {
        if (!stopped) scheduleReconnect();
      });
    }
  }

  return {
    start() {
      stopped = false;
      connect();
    },
    stop() {
      stopped = true;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
      if (activeRequest) {
        activeRequest.destroy();
        activeRequest = null;
      }
      activeNotifications.clear();
    },
    handleSseFrame,
    showNativeNotification,
  };
}

/**
 * Optional System Tray manager for keeping Gnosi running in the background on Windows/Linux.
 *
 * @param {{
 *   platform: NodeJS.Platform;
 *   TrayClass: typeof import('electron').Tray;
 *   MenuClass: typeof import('electron').Menu;
 *   nativeImageModule: typeof import('electron').nativeImage;
 *   iconPath: string;
 *   openOrFocusWindow: () => void;
 *   quitApp: () => void;
 *   log?: (...args: unknown[]) => void;
 * }} options
 */
function createTrayController(options) {
  const {
    platform,
    TrayClass,
    MenuClass,
    nativeImageModule,
    iconPath,
    openOrFocusWindow,
    quitApp,
    log = () => {},
  } = options;

  let enabled = false;
  /** @type {import('electron').Tray | null} */
  let tray = null;

  function destroyTray() {
    if (!tray) return;
    try {
      tray.destroy();
    } catch (error) {
      log('Failed to destroy tray:', error);
    }
    tray = null;
  }

  function ensureTray() {
    if (platform === 'darwin' || tray) return;
    try {
      const icon = nativeImageModule.createFromPath(iconPath);
      tray = new TrayClass(icon);
      tray.setToolTip('Gnosi');
      tray.setContextMenu(MenuClass.buildFromTemplate([
        { label: 'Gnosi', click: () => openOrFocusWindow() },
        { type: 'separator' },
        { label: 'Quit', click: () => quitApp() },
      ]));
      tray.on('click', () => openOrFocusWindow());
      tray.on('double-click', () => openOrFocusWindow());
    } catch (error) {
      log('Failed to create system tray:', error);
      tray = null;
    }
  }

  return {
    /** @param {boolean} nextEnabled */
    setEnabled(nextEnabled) {
      enabled = Boolean(nextEnabled);
      if (platform === 'darwin') return;
      if (enabled) ensureTray();
      else destroyTray();
    },
    shouldKeepRunningOnWindowClose() {
      return platform !== 'darwin' && enabled;
    },
    stop() {
      enabled = false;
      destroyTray();
    },
  };
}

module.exports = {
  createNotificationBridge,
  createTrayController,
  parseSseBuffer,
};

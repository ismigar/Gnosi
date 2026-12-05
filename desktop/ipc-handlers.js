// @ts-check

const { assertTrustedIpcSender } = require('./ipc-security');

/** @param {unknown} value @returns {value is Record<string, unknown>} */
function isRecord(value) {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
    && Object.prototype.toString.call(value) === '[object Object]';
}

/** @param {unknown[]} args @returns {[]} */
function readEmptyArgs(...args) {
  if (args.length !== 0) throw new TypeError('Unexpected IPC arguments');
  return [];
}

/** @param {unknown[]} args @returns {import('./ipc-contract').DesktopRequestArgs<'pick-filesystem'>} */
function readFilesystemPickArgs(...args) {
  if (args.length !== 1 || !isRecord(args[0])) throw new TypeError('Invalid filesystem picker arguments');
  const input = args[0];
  if (input.mode !== 'file' && input.mode !== 'folder' && input.mode !== 'any') throw new TypeError('Invalid picker mode');
  if (typeof input.multiple !== 'boolean' || typeof input.title !== 'string'
    || typeof input.fileLabel !== 'string' || typeof input.folderLabel !== 'string'
    || typeof input.cancelLabel !== 'string'
    || (input.initialPath !== undefined && typeof input.initialPath !== 'string')) throw new TypeError('Invalid picker options');
  return [{ mode: input.mode, multiple: input.multiple, title: input.title,
    fileLabel: input.fileLabel, folderLabel: input.folderLabel, cancelLabel: input.cancelLabel,
    ...(input.initialPath === undefined ? {} : { initialPath: input.initialPath }) }];
}

/**
 * Omitted labels retain main's locale/default fallback. Normalization and
 * translated menu construction stay in main; supplied values must be strings.
 * @param {unknown[]} args
 * @returns {import('./ipc-contract').DesktopRequestArgs<'set-application-menu'>}
 */
function readMenuArgs(...args) {
  if (args.length > 1) throw new TypeError('Unexpected menu arguments');
  const payload = args[0];
  if (payload === undefined) return [];
  if (!isRecord(payload)) throw new TypeError('Invalid menu payload');
  const locale = payload.locale;
  if (locale !== undefined && typeof locale !== 'string') throw new TypeError('Invalid menu locale');
  const localization = locale === undefined ? {} : { locale };
  const labels = payload.labels;
  if (labels === undefined) return [localization];
  if (!isRecord(labels)) throw new TypeError('Invalid menu labels');
  /** @type {Record<string, string>} */
  const decoded = {};
  for (const [key, value] of Object.entries(labels)) {
    if (typeof value !== 'string') throw new TypeError('Invalid menu label');
    Object.defineProperty(decoded, key, { value, enumerable: true });
  }
  return [{ labels: decoded, ...localization }];
}

/** @param {unknown} error @returns {string} */
function errorMessage(error) {
  // Errors from another JS realm do not satisfy the local instanceof Error.
  if (typeof error === 'object' && error !== null && 'message' in error
    && typeof error.message === 'string') return error.message;
  return 'Unknown update error';
}

/**
 * Form-filler's owner stays in this already packaged module so extraction does
 * not introduce an undeclared runtime asset or require packaging changes.
 * Preserve native URL/JSON failures: this expected wire shape is a declaration,
 * not a new validator. Destructuring stays async and after the sender guard.
 * @param {import('./ipc-contract').DesktopRequestArgs<'open-form-filler'>[0]} payload
 * @param {import('./ipc-contract').FormFillerDependencies} dependencies
 * @returns {Promise<void>}
 */
async function openFormFiller({ url, profile }, { createFormFillerWindow, log }) {
  const target = new URL(url);
  if (target.protocol !== 'https:' || target.username || target.password) {
    throw new Error('Unsupported form URL');
  }
  const trustedOrigin = target.origin;
  log('Opening form filler');

  const fillerWin = createFormFillerWindow({
    width: 1000,
    height: 800,
    title: 'Gnosi Form Filler',
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      sandbox: true,
      webSecurity: true,
    }
  });

  /**
   * @param {Pick<Electron.Event, 'preventDefault'>} event
   * @param {string} navigationUrl
   */
  const preventCrossOriginNavigation = (event, navigationUrl) => {
    if (!isTrustedFormLocation(navigationUrl, trustedOrigin)) event.preventDefault();
  };
  fillerWin.webContents.on('will-navigate', preventCrossOriginNavigation);
  fillerWin.webContents.on('will-redirect', preventCrossOriginNavigation);

  fillerWin.webContents.on('did-finish-load', () => {
    if (!isTrustedFormLocation(fillerWin.webContents.getURL(), trustedOrigin)) {
      log('Skipped form filler injection after an untrusted navigation');
      return;
    }
    log('Form loaded, injecting script...');
    const script = buildFormFillerScript(profile);
    fillerWin.webContents.executeJavaScript(script);
  });

  // Preserve the existing non-awaited result, but install every guard first.
  fillerWin.loadURL(url);
}

/**
 * @param {string} value
 * @param {string} trustedOrigin
 * @returns {boolean}
 */
function isTrustedFormLocation(value, trustedOrigin) {
  try {
    const parsed = new URL(value);
    return parsed.protocol === 'https:'
      && !parsed.username
      && !parsed.password
      && parsed.origin === trustedOrigin;
  } catch {
    return false;
  }
}

/**
 * This renderer program remains byte-identical to main's original template.
 * JSON serialization is the only profile conversion; malformed profiles retain
 * their existing serialization/renderer errors. Synthetic DOM tests execute
 * the generated program: checkJs checks this builder, not code inside strings.
 * @param {unknown} profile
 * @returns {string}
 */
function buildFormFillerScript(profile) {
  return `
        (function() {
          const profile = ${JSON.stringify(profile)};
          ${''}
          const fields = {
            email: ['email', 'mail', 'correu', 'correo'],
            first_name: ['first_name', 'nombre', 'nom', 'given-name'],
            last_name: ['last_name', 'cognom', 'apellido', 'family-name'],
            full_name: ['full_name', 'name', 'nombre_completo', 'nom_complet'],
            phone: ['phone', 'tel', 'mobil', 'móvil', 'telefon'],
            address: ['address', 'adreça', 'direccion', 'dirección', 'street'],
            city: ['city', 'ciutat', 'poblacio', 'población'],
            zip_code: ['zip', 'postal', 'codi_postal', 'cp'],
            dni_nie: ['dni', 'nif', 'nie', 'document']
          };

          function fill() {
            const inputs = document.querySelectorAll('input, textarea, select');
            inputs.forEach(input => {
              const name = (input.name || '').toLowerCase();
              const id = (input.id || '').toLowerCase();
              const placeholder = (input.placeholder || '').toLowerCase();
              const label = input.labels && input.labels.length > 0 ? input.labels[0].innerText.toLowerCase() : '';
              ${''}
              for (const [key, patterns] of Object.entries(fields)) {
                if (profile[key] && patterns.some(p => name.includes(p) || id.includes(p) || placeholder.includes(p) || label.includes(p))) {
                  console.log('Gnosi: Filling field', key, 'into', name || id);
                  input.value = profile[key];
                  input.dispatchEvent(new Event('input', { bubbles: true }));
                  input.dispatchEvent(new Event('change', { bubbles: true }));
                  break;
                }
              }
            });
          }

          // Run once and also observe for dynamic forms (like Google Forms sections)
          fill();
          setTimeout(fill, 1000);
          setTimeout(fill, 3000);
        })();
      `;
}

/**
 * Register all eight extracted handlers once during setupIPC.
 * Every implementation is linked to its exact channel arguments and result.
 * All mutable state and native capabilities remain owned by the caller.
 * @param {import('./ipc-contract').DesktopIpcDependencies} dependencies
 * @returns {void}
 */
function registerIpcHandlers(dependencies) {
  /** @type {import('./ipc-contract').DesktopRequestHandlers} */
  const handlers = {
    'workspace-operation': () => { throw new Error('Workspace sender required'); },
    'choose-vault-container': () => dependencies.chooseVaultContainer?.() ?? false,
    'pick-filesystem': options => {
      if (!dependencies.pickFilesystem) throw new Error('Native filesystem picker unavailable');
      return dependencies.pickFilesystem(options);
    },
    'get-app-version': () => dependencies.getAppVersion(),
    'set-application-menu': (payload = {}) => {
      dependencies.installApplicationMenu(payload.labels, payload.locale);
      return true;
    },
    'get-update-status': () => dependencies.getUpdateState(),
    'get-backend-url': () => dependencies.getBackendURL(),
    'get-backend-status': () => dependencies.getBackendStatus(),
    'download-update': async () => {
      const initial = dependencies.getUpdateState();
      if (initial.status !== 'available'
        && !(initial.status === 'error' && initial.userInitiated && initial.version)) return initial;
      dependencies.publishUpdateState({ userInitiated: true, error: undefined });
      try {
        const state = dependencies.getUpdateState();
        if (state.installMode === 'manual') {
          await dependencies.openExternal(dependencies.buildMacInstallerUrl(state.version));
          dependencies.publishUpdateState({ status: 'manual-download' });
        } else {
          // Claim the action before awaiting IO: repeated clicks/windows cannot
          // start a second download. This click authorizes the complete update.
          dependencies.publishUpdateState({ status: 'downloading', percent: 0 });
          await dependencies.downloadUpdate();
          if (dependencies.getUpdateState().status === 'downloaded') {
            dependencies.publishUpdateState({ status: 'installing', percent: 100 });
            await dependencies.quitAndInstall();
          }
        }
      } catch (error) {
        const message = errorMessage(error);
        dependencies.log('Update download action failed:', message);
        dependencies.publishUpdateState({ status: 'error', error: message });
      }
      return dependencies.getUpdateState();
    },
    'install-update': async () => {
      const state = dependencies.getUpdateState();
      if (state.status !== 'downloaded' || state.installMode !== 'automatic') return state;
      dependencies.publishUpdateState({ status: 'installing', userInitiated: true, error: undefined });
      try {
        await dependencies.quitAndInstall();
      } catch (error) {
        const message = errorMessage(error);
        dependencies.log('Update installation failed:', message);
        dependencies.publishUpdateState({ status: 'error', error: message });
      }
      return dependencies.getUpdateState();
    },
    'open-form-filler': payload => openFormFiller(payload, dependencies),
    'close-window': () => { throw new Error('Window sender required'); },
  };

  /**
   * Guard before decoding (even before payload getters). The listener declares
   * the expected wire tuple; each channel retains its existing decoder policy.
   * Form-filler deliberately passes its tuple unchanged: adding validation
   * would change native errors, promise timing and ignored extra arguments.
   * @template {keyof typeof handlers} K
   * @param {K} channel
   * @param {(...args: import('./ipc-contract').DesktopRequestArgs<K>) => import('./ipc-contract').DesktopRequestArgs<K>} decode
   * @returns {void}
   */
  function handle(channel, decode) {
    /**
     * @param {Electron.IpcMainInvokeEvent} event
     * @param {import('./ipc-contract').DesktopRequestArgs<K>} args
     */
    function listener(event, ...args) {
      assertTrustedIpcSender(event, dependencies.mainWindows, dependencies.isDev);
      if (channel === 'workspace-operation') {
        const request = args[0];
        if (!request || typeof request !== 'object' || !dependencies.workspaceOperation) throw new Error('Workspace unavailable');
        return dependencies.workspaceOperation(event.sender, /** @type {import('./ipc-contract').WorkspaceNativeRequest} */ (request));
      }
      if (channel === 'close-window') {
        readEmptyArgs(...args);
        dependencies.closeWindow?.(event.sender);
        return undefined;
      }
      return handlers[channel](...decode(...args));
    }
    dependencies.ipcMain.handle(channel, listener);
  }

  handle('get-app-version', readEmptyArgs);
  handle('choose-vault-container', readEmptyArgs);
  handle('pick-filesystem', readFilesystemPickArgs);
  handle('set-application-menu', readMenuArgs);
  handle('get-update-status', readEmptyArgs);
  handle('get-backend-url', readEmptyArgs);
  handle('download-update', readEmptyArgs);
  handle('get-backend-status', readEmptyArgs);
  handle('install-update', readEmptyArgs);
  handle('open-form-filler', (...args) => args);
  handle('workspace-operation', (...args) => args);
  handle('close-window', readEmptyArgs);
}

module.exports = { registerIpcHandlers };

/** Data-only contract shared by the checked preload and renderer declarations. */
export type DesktopUpdateStatus =
  | 'idle'
  | 'checking'
  | 'not-available'
  | 'available'
  | 'downloading'
  | 'downloaded'
  | 'installing'
  | 'manual-download'
  | 'error';

export interface DesktopUpdateState {
  readonly status: DesktopUpdateStatus;
  readonly installMode?: 'manual' | 'automatic';
  readonly percent?: number;
  readonly userInitiated?: boolean;
  readonly version?: string;
  readonly error?: string;
}

export interface BackendStatus {
  readonly running: boolean;
}

export type DesktopSubscription = () => void;
export type ApplicationMenuLabels = Readonly<Record<string, string>>;

export interface NotificationNavigatePayload {
  readonly id?: string;
  readonly category?: string;
  readonly actionTarget: Readonly<Record<string, unknown>>;
}

export interface FilesystemPickOptions {
  readonly mode: 'file' | 'folder' | 'any';
  readonly multiple: boolean;
  readonly title: string;
  readonly initialPath?: string;
  readonly fileLabel: string;
  readonly folderLabel: string;
  readonly cancelLabel: string;
}
export interface FilesystemPickResult {
  readonly canceled: boolean;
  readonly entries: readonly { readonly path: string; readonly isDir: boolean }[];
}

export interface WorkspaceNativeRequest {
  readonly scopeKey: string;
  readonly agentId: string;
  readonly sessionId: string;
  readonly action: 'pick-folder' | 'browser-open' | 'browser-snapshot' | 'browser-click'
    | 'browser-type' | 'browser-takeover' | 'browser-stop' | 'app-open' | 'app-type'
    | 'messages-compose' | 'revoke';
  readonly url?: string;
  readonly selector?: string;
  readonly text?: string;
  readonly labels?: Readonly<Record<string, string>>;
}

/** Exact wire arguments, including the existing preload envelopes. */
export interface DesktopRequestMap {
  'workspace-operation': { args: [request: WorkspaceNativeRequest]; result: Record<string, unknown> };
  'choose-vault-container': { args: []; result: boolean };
  'pick-filesystem': { args: [options: FilesystemPickOptions]; result: FilesystemPickResult };
  'get-app-version': { args: []; result: string };
  'get-backend-status': { args: []; result: BackendStatus };
  'get-backend-url': { args: []; result: string };
  'get-update-status': { args: []; result: DesktopUpdateState };
  'download-update': { args: []; result: DesktopUpdateState };
  'install-update': { args: []; result: DesktopUpdateState };
  'set-application-menu': {
    args: [payload?: { readonly labels?: ApplicationMenuLabels; readonly locale?: string }];
    result: boolean;
  };
  'open-form-filler': {
    args: [payload: { readonly url: string; readonly profile: unknown }];
    result: void;
  };
  'close-window': { args: []; result: void };
}

export type DesktopRequestChannel = keyof DesktopRequestMap;
export type DesktopRequestArgs<K extends DesktopRequestChannel> = DesktopRequestMap[K]['args'];
export type DesktopRequestResult<K extends DesktopRequestChannel> = DesktopRequestMap[K]['result'];
export type DesktopRequestHandler<K extends DesktopRequestChannel> =
  (...args: DesktopRequestArgs<K>) => DesktopRequestResult<K> | Promise<DesktopRequestResult<K>>;
export type DesktopInvoke<K extends DesktopRequestChannel> =
  (...args: DesktopRequestArgs<K>) => Promise<DesktopRequestResult<K>>;
export type DesktopRequestHandlers = {
  readonly [K in DesktopRequestChannel]: DesktopRequestHandler<K>;
};

/** Only the native window capabilities used by the isolated form handler. */
export interface FormFillerWindow {
  readonly loadURL: (url: string) => Promise<void>;
  readonly webContents: {
    readonly getURL: () => string;
    readonly on: {
      (event: 'did-finish-load', listener: () => void): unknown;
      (
        event: 'will-navigate' | 'will-redirect',
        listener: (event: Pick<Electron.Event, 'preventDefault'>, url: string) => void,
      ): unknown;
    };
    readonly executeJavaScript: (script: string) => Promise<unknown>;
  };
}

export interface FormFillerDependencies {
  readonly createFormFillerWindow: (options: Electron.BrowserWindowConstructorOptions) => FormFillerWindow;
  readonly log: (...messages: string[]) => void;
}

/** Main owns mutable state, menu construction, backend IO and native actions. */
export interface DesktopIpcDependencies extends FormFillerDependencies {
  readonly workspaceOperation?: (owner: Electron.WebContents, request: WorkspaceNativeRequest) => Promise<Record<string, unknown>>;
  readonly closeWindow?: (owner: Electron.WebContents) => void;
  readonly chooseVaultContainer?: () => Promise<boolean>;
  readonly pickFilesystem?: (options: FilesystemPickOptions) => Promise<FilesystemPickResult>;
  readonly ipcMain: Pick<Electron.IpcMain, 'handle'>;
  readonly mainWindows: ReadonlySet<Pick<Electron.BrowserWindow, 'isDestroyed' | 'webContents'>>;
  readonly isDev: boolean;
  readonly getAppVersion: () => string;
  readonly getBackendURL: () => string;
  readonly getBackendStatus: () => Promise<BackendStatus>;
  readonly getUpdateState: () => DesktopUpdateState;
  readonly publishUpdateState: (patch: Partial<DesktopUpdateState>) => void;
  readonly installApplicationMenu: (labels?: ApplicationMenuLabels, locale?: string) => void;
  readonly buildMacInstallerUrl: (version: string | undefined) => string;
  readonly openExternal: (url: string) => Promise<void>;
  readonly downloadUpdate: () => Promise<unknown>;
  readonly quitAndInstall: () => void | Promise<void>;
}

export interface GnosiElectronApi {
  readonly workspaceOperation: DesktopInvoke<'workspace-operation'>;
  readonly chooseVaultContainer: DesktopInvoke<'choose-vault-container'>;
  readonly pickFilesystem: DesktopInvoke<'pick-filesystem'>;
  readonly getAppVersion: DesktopInvoke<'get-app-version'>;
  readonly getBackendStatus: DesktopInvoke<'get-backend-status'>;
  readonly getBackendURL: DesktopInvoke<'get-backend-url'>;
  readonly getUpdateStatus: DesktopInvoke<'get-update-status'>;
  readonly downloadUpdate: DesktopInvoke<'download-update'>;
  readonly installUpdate: DesktopInvoke<'install-update'>;
  readonly setApplicationMenu: (labels: ApplicationMenuLabels, locale?: string) => Promise<DesktopRequestResult<'set-application-menu'>>;
  readonly openFormFiller: (url: string, profile: unknown) => Promise<DesktopRequestResult<'open-form-filler'>>;
  readonly closeWindow: DesktopInvoke<'close-window'>;
  readonly onUpdateStatus: (callback: (state: DesktopUpdateState) => void) => DesktopSubscription;
  readonly removeUpdateListener: () => void;
  readonly onNewPage: (callback: () => void) => DesktopSubscription;
  readonly onNewTab: (callback: () => void) => DesktopSubscription;
  readonly onMenuCommand: (callback: (id: string) => void) => DesktopSubscription;
  readonly onOpenSettings: (callback: () => void) => DesktopSubscription;
  readonly removeOpenSettingsListener: () => void;
  readonly onCloseActiveTab: (callback: () => void) => DesktopSubscription;
  readonly removeCloseActiveTabListener: () => void;
  readonly onNavigateNotification: (callback: (payload: NotificationNavigatePayload) => void) => DesktopSubscription;
  readonly removeNavigateNotificationListener: () => void;
}

/** Older hosts and browser-only tests may provide only a subset of the bridge. */
export type CompatibleElectronApi = Partial<Omit<GnosiElectronApi,
  'getBackendURL' | 'getUpdateStatus' | 'downloadUpdate' | 'installUpdate'
  | 'onUpdateStatus' | 'onOpenSettings' | 'onCloseActiveTab' | 'onNavigateNotification' | 'openFormFiller'
>> & {
  readonly getBackendURL?: () => Promise<string | null | undefined>;
  readonly getUpdateStatus?: () => Promise<DesktopUpdateState | null | undefined>;
  readonly downloadUpdate?: () => Promise<DesktopUpdateState | null | undefined>;
  readonly installUpdate?: () => Promise<DesktopUpdateState | null | undefined>;
  readonly onUpdateStatus?: (callback: (state: DesktopUpdateState) => void) => DesktopSubscription | void;
  readonly onOpenSettings?: (callback: () => void) => DesktopSubscription | void;
  readonly onCloseActiveTab?: (callback: () => void) => DesktopSubscription | void;
  readonly onNavigateNotification?: (callback: (payload: NotificationNavigatePayload) => void) => DesktopSubscription | void;
  readonly openFormFiller?: (url: string, profile: unknown) => unknown;
};

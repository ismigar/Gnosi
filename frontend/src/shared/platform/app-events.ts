export interface PageEtagConflictEventDetail {
  readonly currentEtag?: string;
  readonly expectedEtag?: string;
  readonly message?: string;
  readonly originalRequest: Request;
  readonly pageId: string;
}

export type RelationEventScalar =
  | string
  | number
  | bigint
  | boolean
  | null
  | undefined;

export interface RelationUnlinkedEventDetail {
  readonly field: string;
  readonly metadataKey: string;
  readonly nextValue: readonly string[];
  readonly pageId: string;
  readonly previousValue: readonly string[];
  readonly relationId?: RelationEventScalar;
  readonly relationTitle?: RelationEventScalar;
}

export interface RelationValueAppliedEventDetail {
  readonly metadataKey: string;
  readonly pageId: string;
  readonly value: unknown;
}

export interface AppErrorEventDetail {
  readonly error: unknown;
  readonly message: string;
  readonly scope: string;
  readonly status?: unknown;
}

export type OpenSettingsEventDetail =
  | null
  | string
  | {
      readonly agentId?: string;
      readonly aiSection?: string;
      readonly pluginId?: string;
      readonly tab: string;
    };

export interface NavigateNotificationEventDetail {
  readonly id?: string;
  readonly category?: string;
  readonly actionTarget: Readonly<Record<string, unknown>>;
}

export interface DocumentLocationEventDetail {
  readonly [key: string]: unknown;
  readonly highlightText?: unknown;
  readonly pageNumber?: unknown;
}

export interface OpenDocumentEventDetail {
  readonly documentKey: string;
  readonly kind: 'epub' | 'pdf' | 'snapshot';
  readonly location: DocumentLocationEventDetail | null;
  readonly src: string;
  readonly title: string;
}

export interface PageDeletedEventDetail {
  readonly pageId: string;
}

export interface ModuleContextRef {
  readonly id: string;
  readonly label: string;
  readonly ref: string;
  readonly scope?: Readonly<Record<string, unknown>>;
  readonly type: string;
}


export type PageMembershipEventDetail =
  | { readonly action: 'deleted' | 'restored'; readonly pageId: string }
  | { readonly action: 'reset' };

export interface AppEventMap {
  readonly 'mail-visibility-changed': null;
  readonly 'mail-drafts-changed': {
    readonly scope: string;
    readonly folder: string | null;
    readonly accounts: readonly string[];
    readonly removedIdentities: readonly string[];
  };
  readonly 'gnosi-mail-reader-keydown': KeyboardEvent;
  readonly 'resource-annotations-updated': null;
  readonly 'gnosi:open-assistant': { readonly sessionId?: string; readonly agentId?: string };
  readonly 'gnosi:assistant-closed': null;
  readonly 'gnosi:website-sources-changed': null;
  readonly 'gnosi:page-creations-changed': null;
  readonly 'gnosi:genograms-changed': null;
  readonly 'gnosi:genograms-prepared': null;
  readonly 'app-error': AppErrorEventDetail;
  readonly 'db-theme-changed': null;
  readonly 'gnosi:hotkeys-changed': null;
  readonly 'gnosi:appearance-changed': null;
  readonly 'gnosi-mail-star-changed': {
    readonly scope: string;
    readonly identity: string;
    readonly starred: boolean;
  };
  readonly 'gnosi-mail-dark-body-changed': null;
  readonly 'gnosi-mail-images-changed': null;
  readonly 'gnosi:config-changed': null;
  readonly 'gnosi:create-notebook': {
    readonly resourceIds: readonly string[];
    readonly prepareSources?: () => Promise<void>;
  };
  readonly 'gnosi:ai-correct-page': null;
  readonly 'gnosi:floating-dock-change': { readonly isOpen: boolean };
  readonly 'gnosi:floating-panel-open': { readonly panelId: string };
  readonly 'gnosi:invalidatePreview': { readonly pageId?: string };
  readonly 'gnosi:imported': unknown;
  readonly 'gnosi:module-context': readonly ModuleContextRef[];
  readonly 'gnosi:open-pdf': OpenDocumentEventDetail;
  readonly 'gnosi:open-search': null;
  readonly 'gnosi:open-settings': null;
  readonly 'gnosi:open-tags': null;
  readonly 'gnosi:knowledge-sidebar': 'toggle' | 'nav-bookmarks' | 'nav-boards' | 'nav-tables' | 'nav-pages';
  readonly 'gnosi:open-workspaces': null;
  readonly 'gnosi:new-page': null;
  readonly 'gnosi:quick-open-document': null;
  readonly 'gnosi:page-deleted': PageDeletedEventDetail;
  readonly 'gnosi:page-membership': PageMembershipEventDetail;
  readonly 'gnosi:present': null;
  readonly 'gnosi:toggle-comments': null;
  readonly 'gnosi-ai-models-changed': { readonly source: string };
  readonly 'gnosi:relation-unlinked': RelationUnlinkedEventDetail;
  readonly 'gnosi:relation-value-applied': RelationValueAppliedEventDetail;
  readonly 'gnosi:vault-name-changed': null;
  readonly 'gnosi:apple-books-sync': null;
  readonly 'gnosi:apple-reading-updated': { readonly id: string; readonly source: string; readonly reading: unknown };
  readonly 'gnosi:vault-changed': {
    readonly id: string;
    readonly name: string;
    readonly slug: string;
  };
  readonly 'navigate-notification': NavigateNotificationEventDetail;
  readonly 'open-settings': OpenSettingsEventDetail;
  readonly pageEtagConflict: PageEtagConflictEventDetail;
}


export type AppEvent<K extends keyof AppEventMap> = CustomEvent<AppEventMap[K]>;

export function isAppEvent<K extends keyof AppEventMap>(
  name: K,
  event: Event | undefined,
): event is AppEvent<K> {
  return typeof CustomEvent !== 'undefined'
    && event instanceof CustomEvent
    && event.type === name;
}

type EventArguments<K extends keyof AppEventMap> =
  [AppEventMap[K]] extends [null] ? [] : [detail: AppEventMap[K]];

type AppSignalName = {
  [K in keyof AppEventMap]: [AppEventMap[K]] extends [null] ? K : never;
}[keyof AppEventMap];

/** Signals have no payload and accept legacy Event as well as CustomEvent. */
export function subscribeAppSignal(name: AppSignalName, listener: () => void): () => void {
  const target = runtimeEventTarget();
  if (!target) return () => undefined;
  target.addEventListener(name, listener);
  return () => { target.removeEventListener(name, listener); };
}


function runtimeEventTarget(): Window | null {
  return typeof window === 'undefined' ? null : window;
}


export function emitAppEvent<K extends keyof AppEventMap>(
  name: K,
  ...args: EventArguments<K>
): boolean {
  const target = runtimeEventTarget();
  if (!target || typeof CustomEvent === 'undefined') return false;
  const detail = (args.length ? args[0] : null) as AppEventMap[K];
  return target.dispatchEvent(new CustomEvent<AppEventMap[K]>(name, { detail }));
}


export function emitCancelableAppEvent<K extends keyof AppEventMap>(
  name: K,
  ...args: EventArguments<K>
): boolean {
  const target = runtimeEventTarget();
  if (!target || typeof CustomEvent === 'undefined') return false;
  const detail = (args.length ? args[0] : null) as AppEventMap[K];
  return target.dispatchEvent(new CustomEvent<AppEventMap[K]>(name, {
    cancelable: true,
    detail,
  }));
}


export function subscribeAppEvent<K extends keyof AppEventMap>(
  name: K,
  listener: (detail: AppEventMap[K], event: CustomEvent<AppEventMap[K]>) => void,
): () => void {
  const target = runtimeEventTarget();
  if (!target) return () => undefined;

  const handler: EventListener = (event) => {
    if (!isAppEvent(name, event)) return;
    listener(event.detail, event);
  };
  target.addEventListener(name, handler);
  return () => {
    target.removeEventListener(name, handler);
  };
}

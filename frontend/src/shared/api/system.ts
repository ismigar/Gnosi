import type { components } from '../../generated/openapi';
import { bootstrapQueryKeys } from './bootstrap-query-keys';
import { fetchCachedQuery, invalidateCachedQuery } from './cached-query';
import { apiClient } from './client';
import { unwrapApiResult } from './errors';
import { openEventStream, supportsEventStreams } from './specialized-transports';


export type SystemNotification = components['schemas']['NotificationResponse'];
type GeneratedSystemNotificationInput = components['schemas']['NotificationCreate'];
export type SystemNotificationInput = Pick<GeneratedSystemNotificationInput, 'title'> &
  Partial<Omit<GeneratedSystemNotificationInput, 'title'>>;
export type SystemNotificationPage =
  components['schemas']['NotificationPageResponse'];
export type ClearSystemNotificationsResult =
  components['schemas']['ClearNotificationsResponse'];
export type NotificationReadResult =
  components['schemas']['NotificationReadResponse'];
export type NotificationReadAllResult =
  components['schemas']['NotificationReadAllResponse'];
export type NotificationSettings =
  components['schemas']['NotificationSettingsResponse'];
export type NotificationSettingsUpdate =
  components['schemas']['NotificationSettingsUpdate'];
export type NotificationTestResult =
  components['schemas']['NotificationTestResponse'];
export type LiveSystemNotification = SystemNotification & {
  readonly silent?: boolean;
};
export type FilesystemBrowseResult =
  components['schemas']['FilesystemBrowseResponse'];
export type FilesystemSearchResult =
  components['schemas']['FilesystemSearchResponse'];
export type NativePickAvailability =
  components['schemas']['NativePickAvailabilityResponse'];
export type NativePickResult = components['schemas']['NativePickResponse'];
export type NativePickInput = components['schemas']['NativePickRequest'];
export type SystemHealth = components['schemas']['HealthResponse'];
export type SystemStats = components['schemas']['SystemStatsResponse'];
export type SystemGraphVisualization =
  components['schemas']['SystemGraphVisualizationResponse'];


export interface SystemNotificationsQuery {
  readonly limit?: number;
  readonly offset?: number;
  readonly category?: string;
  readonly unread_only?: boolean;
}


export interface SearchFilesystemInput {
  readonly limit?: number;
  readonly query: string;
}


export async function fetchSystemNotifications(
  query: SystemNotificationsQuery = {},
): Promise<SystemNotificationPage> {
  return unwrapApiResult<SystemNotificationPage, unknown>(
    await apiClient.GET('/api/system/notifications', {
      params: { query },
    }),
  );
}


export async function createSystemNotification(
  input: SystemNotificationInput,
  keepalive = false,
): Promise<SystemNotification> {
  return unwrapApiResult<SystemNotification, unknown>(
    await apiClient.POST('/api/system/notifications', {
      body: {
        level: 'INFO',
        message: '',
        workspace_id: 'default',
        category: 'system',
        deliver_os: false,
        only_when_unfocused: false,
        ...input,
      },
      keepalive,
    }),
  );
}


export async function clearSystemNotifications(): Promise<ClearSystemNotificationsResult> {
  return unwrapApiResult<ClearSystemNotificationsResult, unknown>(
    await apiClient.DELETE('/api/system/notifications'),
  );
}


export async function markSystemNotificationRead(
  notificationId: string,
): Promise<NotificationReadResult> {
  return unwrapApiResult<NotificationReadResult, unknown>(
    await apiClient.PATCH('/api/system/notifications/{notification_id}/read', {
      params: { path: { notification_id: notificationId } },
    }),
  );
}


export async function markAllSystemNotificationsRead(
  category?: string,
): Promise<NotificationReadAllResult> {
  return unwrapApiResult<NotificationReadAllResult, unknown>(
    await apiClient.POST('/api/system/notifications/read-all', {
      params: { query: category ? { category } : undefined },
    }),
  );
}


export async function fetchNotificationSettings(): Promise<NotificationSettings> {
  return unwrapApiResult<NotificationSettings, unknown>(
    await apiClient.GET('/api/system/notifications/settings'),
  );
}


export async function updateNotificationSettings(
  patch: NotificationSettingsUpdate,
): Promise<NotificationSettings> {
  return unwrapApiResult<NotificationSettings, unknown>(
    await apiClient.PUT('/api/system/notifications/settings', {
      body: patch,
    }),
  );
}


export async function sendTestNotification(
  language?: string,
): Promise<NotificationTestResult> {
  return unwrapApiResult<NotificationTestResult, unknown>(
    await apiClient.POST('/api/system/notifications/test', {
      params: { query: language ? { language } : undefined },
    }),
  );
}


export interface NotificationStreamHandlers {
  readonly onNotification?: (notification: LiveSystemNotification) => void;
  readonly onSettingsUpdated?: (settings: NotificationSettings) => void;
}


export function subscribeNotificationEvents(
  handlers: NotificationStreamHandlers,
): () => void {
  if (!supportsEventStreams()) {
    return () => undefined;
  }
  const source = openEventStream('/api/system/notifications/events', {
    withCredentials: true,
  });

  const handleNotification = (event: MessageEvent) => {
    try {
      const parsed = JSON.parse(String(event.data)) as LiveSystemNotification;
      handlers.onNotification?.(parsed);
    } catch {
      // Ignore malformed SSE frames.
    }
  };
  const handleSettings = (event: MessageEvent) => {
    try {
      const parsed = JSON.parse(String(event.data)) as NotificationSettings;
      handlers.onSettingsUpdated?.(parsed);
    } catch {
      // Ignore malformed SSE frames.
    }
  };

  source.addEventListener('notification', handleNotification as EventListener);
  source.addEventListener('settings_updated', handleSettings as EventListener);

  return () => {
    source.removeEventListener('notification', handleNotification as EventListener);
    source.removeEventListener('settings_updated', handleSettings as EventListener);
    source.close();
  };
}


export async function fetchSystemHealth(
  signal?: AbortSignal,
): Promise<SystemHealth> {
  return fetchCachedQuery({
    queryFn: async (sharedSignal) => unwrapApiResult<SystemHealth, unknown>(
      await apiClient.GET('/api/health', { signal: sharedSignal }),
    ),
    queryKey: bootstrapQueryKeys.health,
    signal,
    staleTime: 60_000,
  });
}

export async function invalidateSystemHealth(): Promise<void> {
  await invalidateCachedQuery(bootstrapQueryKeys.health);
}


export async function fetchSystemStats(): Promise<SystemStats> {
  return unwrapApiResult<SystemStats, unknown>(
    await apiClient.GET('/api/system/stats'),
  );
}


export async function fetchSystemGraphVisualization(): Promise<SystemGraphVisualization> {
  return unwrapApiResult<SystemGraphVisualization, unknown>(
    await apiClient.GET('/api/system/graph/visualization'),
  );
}


export async function browseFilesystem(path = '/'): Promise<FilesystemBrowseResult> {
  return unwrapApiResult<FilesystemBrowseResult, unknown>(
    await apiClient.POST('/api/system/browse', { body: { path } }),
  );
}


export async function fetchNativePickAvailability(): Promise<NativePickAvailability> {
  return unwrapApiResult<NativePickAvailability, unknown>(
    await apiClient.GET('/api/system/native-pick/available'),
  );
}


export async function pickNativeFilesystemEntry(
  input: Partial<NativePickInput> = {},
): Promise<NativePickResult> {
  return unwrapApiResult<NativePickResult, unknown>(
    await apiClient.POST('/api/system/native-pick', {
      body: {
        mode: 'any',
        multiple: false,
        prompt: '',
        ...input,
      },
    }),
  );
}


export async function searchFilesystem({
  limit = 100,
  query,
}: SearchFilesystemInput): Promise<FilesystemSearchResult> {
  return unwrapApiResult<FilesystemSearchResult, unknown>(
    await apiClient.POST('/api/system/search', {
      body: { limit, query },
    }),
  );
}

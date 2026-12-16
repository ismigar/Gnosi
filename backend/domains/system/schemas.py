"""Public request and response contracts for the System domain."""

from __future__ import annotations

from pydantic import BaseModel, Field

from backend.models.notification import NotificationResponse


class NotificationCreate(BaseModel):
    """Payload accepted by the durable system notification log."""

    title: str
    message: str = ""
    level: str = "INFO"
    workspace_id: str = "default"
    category: str = "system"
    deliver_os: bool = False
    only_when_unfocused: bool = False
    action_target: dict[str, object] | None = None
    dedup_key: str | None = None


class NotificationPageResponse(BaseModel):
    """One stable page of system notifications."""

    items: list[NotificationResponse]
    total: int
    unread_count: int = 0
    limit: int
    offset: int
    has_more: bool


class ClearNotificationsResponse(BaseModel):
    """Acknowledgement after clearing the notification log."""

    success: bool
    message: str


class NotificationReadResponse(BaseModel):
    """Acknowledgement after marking one notification as read."""

    success: bool
    id: str
    is_read: bool


class NotificationReadAllResponse(BaseModel):
    """Acknowledgement after marking unread notifications as read."""

    success: bool
    updated: int


class NotificationQuietHours(BaseModel):
    """Local Quiet Hours window during which native OS popups are suppressed."""

    enabled: bool = False
    start: str = "22:00"
    end: str = "08:00"


class NotificationCategoriesSettings(BaseModel):
    """Per-category enable switches for native OS delivery."""

    calendar: bool = True
    tasks: bool = True
    scheduler: bool = True
    agent: bool = True
    mail: bool = False
    system: bool = True


class NotificationSettingsResponse(BaseModel):
    """Current per-device notification settings."""

    enabled: bool = True
    sound: bool = True
    only_when_unfocused_default: bool = False
    tray_on_close: bool = False
    quiet_hours: NotificationQuietHours = Field(default_factory=NotificationQuietHours)
    categories: NotificationCategoriesSettings = Field(
        default_factory=NotificationCategoriesSettings
    )


class NotificationQuietHoursUpdate(BaseModel):
    """Partial Quiet Hours update."""

    enabled: bool | None = None
    start: str | None = None
    end: str | None = None


class NotificationCategoriesUpdate(BaseModel):
    """Partial per-category toggle update."""

    calendar: bool | None = None
    tasks: bool | None = None
    scheduler: bool | None = None
    agent: bool | None = None
    mail: bool | None = None
    system: bool | None = None


class NotificationSettingsUpdate(BaseModel):
    """Partial update payload for per-device notification settings."""

    enabled: bool | None = None
    sound: bool | None = None
    only_when_unfocused_default: bool | None = None
    tray_on_close: bool | None = None
    quiet_hours: NotificationQuietHoursUpdate | None = None
    categories: NotificationCategoriesUpdate | None = None


class NotificationTestResponse(BaseModel):
    """Result after triggering a native test notification."""

    success: bool
    id: str | None = None
    title: str
    message: str


class BrowseRequest(BaseModel):
    """Directory requested by the in-app filesystem picker."""

    path: str = "/"


class SearchRequest(BaseModel):
    """Bounded whole-computer filename search."""

    query: str
    limit: int = 100


class NativePickRequest(BaseModel):
    """Options for the host-native file and folder panel."""

    mode: str = "any"
    prompt: str = ""
    multiple: bool = False


class SystemStatsResponse(BaseModel):
    """Current host resource and graph-index statistics."""

    cpu: float
    ram_percent: float
    memory_items: int
    status: str
    error: str | None = None


class SystemGraphVisualizationResponse(BaseModel):
    """Minimal graph visualization payload retained for compatibility."""

    nodes: list[dict[str, object]] = Field(default_factory=list)
    edges: list[dict[str, object]] = Field(default_factory=list)


class FilesystemRootsResponse(BaseModel):
    """Resolved filesystem shortcuts visible to an admin picker."""

    vault: str | None = None
    home: str | None = None
    root: str | None = "/"


class FilesystemBrowseResponse(BaseModel):
    """Directory listing or recoverable picker error."""

    current_path: str | None = None
    display_path: str | None = None
    directories: list[str] = Field(default_factory=list)
    files: list[str] = Field(default_factory=list)
    roots: FilesystemRootsResponse
    error: str | None = None
    error_code: str | None = None


class NativePickAvailabilityResponse(BaseModel):
    """Whether this caller can use the native host picker."""

    available: bool
    reason: str | None = None


class NativePickEntryResponse(BaseModel):
    """One path returned by the native picker."""

    path: str
    is_dir: bool


class NativePickResponse(BaseModel):
    """Native picker result, including the normal cancelled variant."""

    status: str
    path: str | None = None
    paths: list[str] = Field(default_factory=list)
    entries: list[NativePickEntryResponse] = Field(default_factory=list)
    is_dir: bool | None = None


class FilesystemSearchEntryResponse(BaseModel):
    """One file or directory matched by System search."""

    name: str
    path: str
    is_dir: bool


class FilesystemSearchResponse(BaseModel):
    """Bounded filename-search result from index, Spotlight, or fallback walk."""

    results: list[FilesystemSearchEntryResponse]
    truncated: bool
    engine: str | None = None
    error: str | None = None

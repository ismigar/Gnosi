---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/api/social_routes.py
  - backend/services/social_clients.py
  - backend/services/social_store.py
  - backend/domains/social
  - frontend/src/features/social
  - frontend/src/features/media
tests:
  - frontend/src/features/social/SocialDashboard.test.tsx
  - frontend/src/features/social/ContentCalendar.test.tsx
  - frontend/src/features/social/components/socialComponents.test.tsx
  - frontend/src/features/media/browser/MediaCenter.test.tsx
  - backend/tests/test_social_clients_contract.py
  - backend/tests/test_social_store.py
  - backend/tests/test_media_upload.py
  - backend/tests/test_connection_scheduler_alignment.py
---

# Social publishing and media

## Responsibility

This domain prepares, schedules, publishes, and observes content across
configured social networks. The media center provides reusable visual assets
and metadata. Publishing is always an external effect.

The historical maintainer-specific Drupal publishing instructions are not part
of the public runtime. Removing that pipeline package does not remove social
publishing: the routes and adapters listed above remain the supported path.

The social feature owns its dashboard, composer, scheduled-content calendar,
history, and private UI components. The media feature separately owns asset
browsing, filters, saved views, and metadata. Both expose lazy route entries;
importing the social entry does not evaluate either screen. The network icon
remains shared with settings. HTTP adapters and publication permissions are
unchanged, and cross-feature consumers never import private implementation files.

## Network adapters

Service clients isolate Mastodon, Bluesky, Telegram, and other configured
network semantics: authentication, text limits, media upload, post identifiers,
threads, response normalization, and error reporting. Stored network entries
reference local credentials; responses never return secret values.

The API exposes configured networks, streams, publishing actions, and related
settings. UI tabs are keyed by stable network identifiers while display names
and labels use localized strings.

Provider JSON is validated and normalized at the adapter boundary. The HTTP
routes are strictly typed while preserving the existing OpenAPI contract, and
stored message JSON is decoded through typed helpers before previews, URLs, or
scheduled publications are used.

Publication history is stored as ordinary Markdown rows in the stable
`Publicacions Socials` Vault table. The service preserves human-readable field
names and merges per-network outcomes with the original text. Typed late-bound
Vault ports isolate registry, page and frontmatter operations so circular
compatibility imports remain replaceable without leaking dynamic types into the
social domain.

## Publish flow

```mermaid
flowchart LR
    Source["Vault page or composed content"] --> Prepare["Network-aware preparation"]
    Media["Selected media asset"] --> Prepare
    Prepare --> Validate["Limits, credentials, and target validation"]
    Validate --> Confirm["Explicit publish or approved schedule"]
    Confirm --> Adapter["Network client"]
    Adapter --> Result["Remote id, URL, status, and diagnostics"]
```

The shortcuts in `Scheduler.tsx` fill the local date and time. The one-hour and three-hour options add elapsed time. The morning and evening options select the next local date at 09:00 or 18:00. Only confirmation invokes `onSchedule`. Check the scheduled item in the content calendar and the per-network results in the history.

Preparation may translate or reshape content but does not publish by itself.
Immediate publication requires an explicit user action; scheduled publication
requires a stored schedule whose execution policy authorizes the same target.

## Media handling

Uploads validate file type, size, allowed roots, and generated names. Media
views index assets without treating caches or thumbnails as originals. A
missing thumbnail can be regenerated; losing the source asset cannot.

## Invariants

- A network credential is resolved only in the backend at execution time.
- Preview/preparation and publication are distinct states.
- Text and media limits are validated per target before the external call.
- A partial multi-network failure reports each result and does not claim global
  success.
- Scheduled and interactive publication use the same adapter contract.
- Remote post identifiers and URLs are stored for audit and follow-up actions.

## Verification focus

Test media upload containment, schedule/connection alignment, network response
normalization, retry boundaries, partial multi-target failure, and a sandbox or
stubbed publish. Live publishing is never used as an incidental unit-test side
effect.

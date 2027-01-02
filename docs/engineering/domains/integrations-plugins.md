---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/domains/sites/transport_settings.py
  - backend/domains/sites
  - frontend/src/features/websites
  - frontend/src/shared/api/sites.ts
  - extensions/web-publishing
  - extensions/marketplace/build_vault_templates.py
  - extensions/marketplace/catalog_content.py
  - extensions/marketplace/reviewed_templates.py
  - frontend/src/features/vault-management/VaultTemplateMarketplace.tsx
  - frontend/src/features/vault-management/VaultTemplatePrivacyPreview.tsx
  - backend/api/integrations_routes.py
  - backend/api/google_auth_routes.py
  - backend/services/auth_public_surface.py
  - desktop/google-sign-in.js
  - desktop/main.js
  - frontend/src/shared/api/google-auth.ts
  - frontend/src/features/settings/global-settings/AccountProviderChoices.tsx
  - frontend/src/features/settings/global-settings/accountProviders.ts
  - frontend/src/features/settings/global-settings/DavAccountForm.tsx
  - backend/api/microsoft_auth_routes.py
  - backend/api/notion_routes.py
  - backend/api/notion_oauth_routes.py
  - backend/api/vault_routes.py
  - backend/domains/vault/pages/runtime.py
  - backend/domains/vault/registry/state.py
  - backend/domains/notion
  - backend/domains/configuration/api/plugin_lifecycle.py
  - backend/domains/configuration/api/plugin_models.py
  - backend/domains/configuration/api/plugins.py
  - backend/domains/configuration/plugin_state.py
  - backend/domains/plugins
  - backend/services/integration_manager.py
  - backend/services/google_contacts_service.py
  - backend/services/plugin_system.py
  - backend/services/builtin_plugins.py
  - backend/services/plugin_access.py
  - backend/app/lifespan.py
  - backend/domains/calendar/google.py
  - backend/domains/mail/sync/idle.py
  - backend/scheduler/manager.py
  - backend/domains/vault/tables/rules/automations.py
  - backend/api/share_routes.py
  - backend/api/public_routes.py
  - frontend/src/app/routes.tsx
  - frontend/src/app/App.tsx
  - backend/services/plugin_catalog.py
  - backend/services/plugin_signing.py
  - backend/services/plugin_sandbox.py
  - backend/services/plugin_dispatcher.py
  - backend/services/marketplace_http.py
  - backend/services/marketplace_submission.py
  - backend/services/web_clipper.py
  - backend/services/notion_clone.py
  - backend/services/notion_importer.py
  - backend/services/notion_view_recreator.py
  - extensions/examples
  - frontend/src/shared/plugins
  - extensions/mcp
  - extensions/office
  - frontend/src/features/plugin-management
  - frontend/src/features/notion-import
tests:
  - backend/tests/test_sites_url_import.py
  - backend/tests/test_sites_public_http.py
  - backend/tests/test_sites_ssh_transport.py
  - backend/tests/test_sites_generic_configuration.py
  - backend/tests/test_sites_generic_rendering.py
  - backend/tests/test_sites_contact_retry.py
  - frontend/src/features/websites/CreateSiteDialog.test.tsx
  - frontend/src/features/websites/ConnectionAuthentication.test.tsx
  - backend/tests/test_site_management.py
  - frontend/src/shared/api/sites.test.ts
  - frontend/src/features/websites/WebsitesManagement.test.tsx
  - tests/e2e/tests/critical/websites-management.spec.ts
  - backend/tests/test_drupal_retirement.py
  - backend/tests/test_sites.py
  - backend/tests/test_sites_newsletter.py
  - backend/tests/test_sites_pangea_read_recovery.py
  - frontend/src/features/websites/WebsitesPage.test.tsx
  - frontend/src/features/websites/WebsiteAppearance.test.tsx
  - extensions/marketplace/test_reviewed_templates.py
  - frontend/src/features/vault-management/VaultTemplateMarketplace.test.tsx
  - backend/tests/test_integration_secret_storage.py
  - backend/tests/test_google_auth_routes.py
  - desktop/google-sign-in.test.js
  - frontend/src/shared/api/google-auth.test.ts
  - frontend/src/features/settings/global-settings/AccountProviderChoices.test.tsx
  - frontend/src/features/settings/global-settings/settingsController.test.tsx
  - backend/tests/test_microsoft_auth_routes.py
  - backend/tests/test_google_contacts_service.py
  - backend/tests/test_keychain_manager.py
  - backend/tests/test_configuration_plugins_facade.py
  - backend/tests/test_configuration_plugins_route_contract.py
  - backend/tests/test_plugin_domain_contract.py
  - backend/tests/test_builtin_plugins.py
  - backend/tests/test_optional_runtime_boundaries.py
  - backend/tests/test_google_calendar_event_updates.py
  - backend/tests/test_vault_runtime_calendar_contract.py
  - backend/tests/test_app_lifespan.py
  - backend/tests/test_app_async_boundaries.py
  - backend/tests/test_agent_factory_facade.py
  - backend/tests/test_plugin_system.py
  - backend/tests/test_plugin_sandbox.py
  - backend/tests/test_plugin_network_guard.py
  - backend/tests/test_plugin_signing.py
  - backend/tests/test_mcp_tool_contributions.py
  - backend/tests/test_web_clipper.py
  - backend/tests/test_notion_clone.py
  - backend/tests/test_notion_domain_facades.py
  - backend/tests/test_notion_oauth_routes.py
  - backend/tests/test_notion_importer.py
  - backend/tests/test_notion_view_recreator.py
  - backend/tests/test_openapi_contract.py
  - frontend/src/shared/plugins/host.test.ts
  - frontend/src/shared/plugins/registry.test.ts
  - extensions/office/libreoffice-cite/tests
---

# Integrations and plugins

## Responsibility

Integrations connect user accounts and external systems. Plugins extend Gnosi
with declarative contributions and bounded executable behavior. MCP servers
contribute agent tools through a separate protocol boundary.

The integrations HTTP boundary is strictly typed without changing its public
payloads. Mail and DAV connection tests validate required string credentials
before opening sockets. DAV URLs may target private self-hosted networks such
as Nextcloud, while loopback, link-local, multicast, reserved, and unspecified
addresses remain blocked.

## Account provider choices

Settings recognizes the exact known email domains for Google, Microsoft, iCloud,
Yahoo and AOL as soon as a complete address is entered, ignoring outer whitespace
and domain case. Known domains show only their provider's Continue action and do
not ask whether the account is Google. Unknown domains retain explicit provider
selection and manual configuration, including Google Workspace addresses.
Detection never starts authentication or changes server settings by itself;
Continue remains an explicit action. Each provider icon and label is centered
together as one inline group, including wrapped translations.

## Integration persistence

The integration manager stores non-secret account configuration and references
to secrets under local data. Each machine reconnects accounts independently.
Settings APIs list masked connection state, validate configuration, test
connectivity, choose defaults, and disconnect providers without exposing raw
tokens.

Google and Microsoft OAuth callbacks create or update provider records. IMAP,
SMTP, CalDAV, Notion, and similar adapters normalize their own settings
into the common integration registry where possible.

Google OAuth keeps pending PKCE verifiers in a state map with a ten-minute
lifetime. Callback state is consumed once, before token exchange or cancellation;
missing, expired and replayed state is rejected. Only
`GET /api/auth/google/callback` bypasses the app session requirement, because the
system browser does not share the desktop cookie. PKCE and pending-state
validation remain mandatory; login, status and health remain protected.

The desktop intercepts the trusted Google login navigation without replacing
Settings. Electron resolves the authenticated local redirect through
`ClientRequest`, validates the Google authorization destination, then opens the
system browser. The email already entered in Settings is forwarded as
`login_hint`; optional `desktop=true` and `ui_locales` select a localized result
page with `no-store` and `no-referrer`. Web clients retain their frontend
redirect. Returning to Settings refreshes accounts without clearing draft fields.
Configuration and account payloads stay typed at the adapter boundary; status
and health responses remain Pydantic-validated, with typing exceptions confined
to the untyped Google SDK calls.

The Google People adapter narrows discovery responses to Gnosi contact records,
refreshes and persists access tokens through the integration manager, preserves
ETag-aware updates, and normalizes primary names, addresses, organizations,
photos and provider timestamps. Untyped SDK objects remain confined to this
adapter and do not cross its typed service functions.

Microsoft OAuth applies the same bounded-state rule: generated authorization
states expire after ten minutes and are consumed before token exchange. Token
and Graph profile JSON are narrowed inside the route adapter, while its status
mapping is Pydantic-validated and redirect handlers are explicitly typed. This
blocks stale configuration before network calls and persists the historical
mail-account shape without changing redirects or OpenAPI.

Hosted Notion MCP uses OAuth 2.1 dynamic client registration and PKCE. Its typed
boundary validates discovery and registration objects, requires a returned
client id, preserves the initiating frontend origin, and stores access,
refresh, client and pending-state values only through IntegrationManager's
secret-aware operations. Disconnect clears all three Notion OAuth records.

## Backend ownership and compatibility

The configuration domain owns the 23 built-in and third-party plugin HTTP
operations. `backend/domains/configuration/api/plugins.py` translates HTTP
requests, `plugin_lifecycle.py` owns dependency-aware activation and runtime
transitions, `plugin_models.py` owns the Pydantic contracts, and
`plugin_state.py` is the single owner of the per-process locks and normalized
per-Vault state store.

The typed `backend/domains/plugins/` package owns manifest validation,
contained installation paths, ZIP staging and rollback, deterministic export,
grant normalization, and the newline-JSON Node sandbox. Historical
`backend/services/plugin_system.py` and `plugin_sandbox.py` remain thin
facades. They own the compatibility constants, injected host-handler registry,
runner path, and late-bound seams; lifecycle and sandbox state is not duplicated
across the boundary.

The Notion integration is owned by `backend/domains/notion`. Its typed modules
separate REST import conversion, embedded-view recreation, exact-clone phases,
workspace discovery, route-level filesystem/registry persistence, and
read-only clone verification. `backend/api/notion_routes.py` remains the HTTP
translation and clone-progress state boundary. The three historical
`backend/services/notion_{importer,clone,view_recreator}.py` paths are explicit
compatibility facades; imports, globals and late-bound monkeypatch seams remain
available while the canonical implementation lives in the domain package.
Notion import preferences require the configured `LOCAL_DATA` root, while clone
and verification dependencies consume the typed optional active-Vault accessor
directly rather than recasting its result at each route boundary.
Notion route order, methods, paths, payload schemas, descriptions and the
deterministic OpenAPI document remain byte-stable.

`backend/api/vault_routes.py` remains a temporary composition facade for
legacy imports. It injects path, persistence, runtime, model-selection, and
mutation-lock collaborators and re-exports the historical models and handlers.
The load, save, lifecycle, summary-model, and mutation-lock seams remain
dynamically replaceable for plugins and tests. Some extracted page modules still
import that facade dynamically, and the page and registry boundaries retain
typing escapes. Removing these legacy dependencies remains unfinished; a passing
strict type-check does not prove complete typed separation. Route order, paths,
methods, status codes, payload schemas, operation identifiers, and the generated
OpenAPI contract remain frozen during this structural migration.

The plugin domain and dispatcher share a typed two-argument host-handler
contract: bounded arguments plus the calling plugin id. The historical sandbox
facade keeps its introspectable one-argument public annotation for compatibility
and adapts it exactly once at the internal injection seam. Contract tests freeze
that facade signature. Vault RPCs import canonical page, registry and
configuration owners lazily, preserving cycle avoidance while removing dynamic
compatibility-facade calls.

The built-in web clipper keeps its mapping logic pure. Destination columns are
resolved by immutable id, current name or historical alias; explicit opt-outs
remain distinct from automatic role detection. Only promptable stored fields
are accepted, extension values are coerced by schema type, and stale or derived
columns are discarded before the normal Vault write boundary.

## Plugin lifecycle

```mermaid
stateDiagram-v2
    state "Discovered" as Discovered
    state "Validated" as Validated
    state "Installed" as Installed
    state "Enabled" as Enabled
    state "Disabled" as Disabled
    state "Removed" as Removed
    [*] --> Discovered
    Discovered --> Validated
    Validated --> Installed
    Installed --> Enabled
    Enabled --> Disabled
    Disabled --> Enabled
    Installed --> Removed
    Disabled --> Removed
```

Plugin packages declare identity, version, compatibility, permissions,
contributions, and integrity information. Installation validates paths,
manifest structure, signatures where required, and declared effects. Enabling
reconciles managed settings, AI profiles, skills, or tools idempotently.
Disabling suspends managed contributions while preserving user-owned overrides.

The Vault configuration composition layer now consumes the strict return types
of plugin state, lifecycle and summary services directly. It retains late-bound
facade seams for tests and extensions, but no longer casts already-typed state,
so persistence and runtime refresh contracts have one authoritative owner.
Built-in lifecycle transitions do not resolve a filesystem path. Third-party
manifest validation resolves the current Vault's plugin directory lazily, only
after identifying the target as external; this keeps request-scoped Vault
selection and isolated lifecycle calls deterministic.

Built-in secondary capabilities use the same per-Vault lifecycle boundary. The
authoritative registry declares dependencies, routes, UI surfaces and Settings
destinations. `.gnosi/plugins.json` schema version 2 records explicit
`enabled_builtin` and `enabled_third_party` lists while retaining `disabled` for
older clients. Migration from an older or missing schema is atomic and
idempotent: resources starts enabled, other optional capabilities start disabled,
and all settings,
permissions and unknown forward-compatible records are retained.

Lifecycle changes go through the general
`POST /api/vault/plugins/{id}/lifecycle` contract. A change with prerequisites
or enabled dependents first returns a structured conflict; an administrator
then confirms the grouped activation or cascade. Disabled routes fail before
their feature implementation runs, and scheduled external work checks the same
registry. Core maintenance, Markdown, database calendar views, contact fields,
media attachments and drawings do not depend on these plugins.

Plugins Settings owns installation, activation, permission grants, updates and
removal. Configuration for active capabilities is exposed under Connections,
Knowledge or Advanced. A configure action opens that destination directly and
capabilities without global configuration do not create empty pages.

Executable plugin behavior runs through a sandbox boundary with a constrained
environment and timeout. Plugins do not receive the complete host environment
or arbitrary secret access.

Direct networking stays disabled in both plugin runtimes. A granted `network`
capability exposes only the host RPC, which rejects private destinations and
bounds methods, redirects, time, and response size. UI frames keep
`connect-src 'none'`; the parent calls the same backend boundary after checking
the plugin's declared and granted permissions.

Third-party plugins may declare the additive `ui:settings` permission and call
`gnosi.registerSettingsPanel(...)`. Active and granted panels appear in the
dynamic Extensions group, render inside the existing opaque-origin iframe
sandbox and disappear as soon as the plugin is disabled, revoked or removed.
Reading or writing the plugin's own configuration additionally requires the
existing `settings` permission. The host API remains at major version 2.

The UI bridge is split into a typed host, permission-gated method adapters,
frame lifecycle ownership, and a standalone TypeScript sandbox runtime. The
runtime is serialized only after compilation; tests also execute the minified
Vite output to prevent captured host dependencies from breaking the iframe.
Both sides verify the sending window, not just the message marker or opaque
origin. Replies from retired frames or earlier document generations are dropped;
mutations are never replayed to a replacement document.

Moving a running iframe with ordinary DOM insertion reloads its document. The
Settings host uses state-preserving movement when available, or waits for the
requested panel to register again before rendering. Mount cleanup belongs to
one panel instance, and contribution snapshot updates do not remount an
unchanged panel. Tests cover both movement paths, permission denial, stale
responses, and repeated registration. Real-browser QA must additionally check
open/close/reopen and plugin replacement against an isolated fixture API.

## Marketplace distribution

The official plugin index and its detached signature are published as GitHub
Release assets. Remote catalog installation requires a trusted signed index and
every selected package requires both SHA-256 integrity and a trusted detached
Ed25519 signature. Installed provenance records the source URL, checksum, and
verified publisher. Local ZIP installation remains available for development,
but starts disabled with no grants.

Catalog JSON, per-Vault state, grants and the local trust store are normalized
at their dynamic boundaries before reaching typed lifecycle and signature
services. Unknown forward-compatible fields remain intact; malformed key maps
recover to an empty user-key collection without replacing bundled trust.

Installed plugins can be exported as deterministic ZIPs. Public submission is
an administrator operation sent to an explicitly configured moderation broker;
Gnosi never embeds a GitHub write token. The broker quarantines the package and
publishes it only after CI and human review.

## MCP boundary

Configured MCP servers are independent processes or remote endpoints. Startup
discovers their tool schemas and normalizes them into the agent catalog. Retry
and `Retry-After` handling are bounded. One failed server is recorded without
discarding tools from healthy servers.

## Example and companion integrations

The repository includes example plugin packaging, the
LibreOffice citation extension, and a Word citation helper. These are separate
clients with narrow backend contracts; they do not share backend filesystem or
credential access automatically.

## Invariants

- Integration secrets live outside Git and the synchronized vault.
- Disconnecting removes or revokes the local credential reference and selected
  defaults consistently.
- Plugin-managed and user-managed values remain distinguishable.
- Archive extraction and plugin paths cannot escape their installation root.
- Compatibility and permission validation occurs before activation.
- Official indexes and remote packages fail closed when integrity metadata is missing.
- Direct plugin sockets and browser connections never bypass the host RPC.
- A disabled capability cannot start a new route, sync, automation or external effect.
- Disabling or migrating never deletes plugin data, settings, credentials or profiles.
- MCP tool origin and effect remain visible after catalog normalization.

## UI plugin search and source-editor contract

The existing opaque-origin UI sandbox exposes these additive API v2 methods:

| Method | Grant | Behavior |
|---|---|---|
| `gnosi.vault.search(query, {offset})` | `vault:read` | Uses the same full-content search API as the Vault search interface. Returns its contextual hits and pagination fields. Requests are pinned to the active account, workspace and Vault; a context change aborts the request and rejects stale results, including changes made in another tab. Plugins cannot supply a different Vault ID. |
| `gnosi.editor.getSelection()` | `vault:read` | Returns the active Markdown source editor's `vaultId`, `documentId`, `sessionId`, `documentVersion`, `selectionVersion`, `readOnly`, `mainIndex`, and `ranges` (`from`, `to`, `text`). It fails when no source editor is active. |
| `gnosi.editor.replaceSelection(text, snapshot)` | `vault:write` | Replaces each current selection as one undoable source-editor transaction. The snapshot must still match the same Vault, page, editor session, document version, and selection version. Locked pages, changed selections, and stale snapshots are rejected. The normal draft/autosave path handles persistence. Total inserted text is limited to one million characters. |

Read the selection immediately before an asynchronous transformation, then pass
the unchanged snapshot with the replacement. If it is rejected, obtain a fresh
selection and let the user decide whether to rerun the transformation. Do not
retry against a changed selection automatically. Source editors unregister when
their page is inactive or unmounted; account, workspace and Vault changes invalidate
their capabilities, even when the previous context is selected again. A mounted
editor retains its original request context when reactivated.

The iframe retains `sandbox="allow-scripts"` without `allow-same-origin`; these
methods pass serializable data over the existing permission-checked message
bridge. They expose no parent DOM or CodeMirror instance. Rich-editor plugins and
binary compatibility with arbitrary Obsidian plugins are outside this contract.

## Verification focus

Run plugin manifest, signing, sandbox, state-race, AI contribution, MCP routing,
retry, and connector tests. A live integration test uses a dedicated test
account and must not mutate production data unintentionally.

The optional [Genograms plugin](genograms.md) uses the built-in plugin registry and
per-Vault enablement, with no external integration or AI dependency.

For native Microsoft mail registration and institutional consent, see the [Microsoft desktop mail setup guide](../microsoft-mail-setup.md).

## Vault template catalog and moderation

In personal mode, Settings → General → File structure → Vaults → From repository opens the verified catalog. Search, category filters and content previews help select a template; installation creates a new Vault. Publish template opens a searchable inventory of included files, exclusions and potential sensitive content. Refreshing the inventory clears the previous acknowledgement.

The catalog builder produces Research Starter Workspace 2.1.0, Study Workspace 1.0.0 and Project Workspace 1.0.0 in Catalan, English, Spanish and French. Generated packages become available only after official signing and release publication; installing the interface does not publish catalog assets.

The private moderation dashboard quarantines uploads and records final approval or rejection. Approved Vault templates expose a review receipt bound to the exact ZIP by SHA-256 and size. The release operator downloads both through the authenticated dashboard, runs `python -m extensions.marketplace.reviewed_templates`, then supplies `--reviewed-dir` to the catalog builder. Validation rejects unsafe archives, mismatched identities, credentials and duplicate template identities before loading the official signing key. Receipts are audit records, not cryptographic approval: accept them only through the trusted maintainer process. Approval does not sign or publish; plugin packages use their separate release process.


## Optional module activation contract

Activation is per vault. Disabling removes optional UI and rejects new guarded
requests; it preserves configuration and local data. Deferred work must retain
its originating vault and recheck current state before an external operation.
An already dispatched provider request cannot be undone: cancellation happens
at the next safe boundary, not by deleting local data.

Calendar page-save callbacks now check activation before queuing and executing,
and again before the Google event patch. IMAP IDLE checks current Mail state
at startup, credential restart and reconnect; start/stop transitions share a
lock, and runtime refresh ignores stale lifecycle responses. Pending workers
receive a stop signal. An existing IDLE session may take up to its socket timeout
(currently 60 seconds) to leave a blocking read; no new reconnect is allowed
while disabled.

The matrix records reviewed entry guards and shared-core exceptions. It does
not certify every provider implementation or every previously queued job.
Shared account configuration, OAuth and explicit connection tests remain
available independently of module activation; they must not silently wake
optional workers. References and reading remain part of the research promise,
although the resources application route currently uses the builtin switch.

| Capability | Reviewed boundary |
|---|---|
| `genograms` | Graph endpoint and UI; generic relations remain core. |
| `daily-notes` | Creation endpoint and UI; normal page creation remains core. |
| `tags-page` | Palette and tag views; generic tag metadata and aggregate reads remain core. |
| `page-comments` | Comment endpoints and UI. |
| `share-links` | Share creation, management and public-read checks. |
| `canvas-cards` | Card UI; drawings and attachments remain core. |
| `web-clipper` | Public clip endpoint state check. |
| `project-planning` | Router and UI. |
| `resources` | Router and UI; enabled by default, research boundary preserved. |
| `feeds-reader` | Router, feed/newsletter scheduler and source catalog. |
| `translation` | Translation endpoints and UI. |
| `contacts` | Router, scheduler and source catalog; generic fields remain core. |
| `mail` | Router, scheduler, source catalog and current-state IDLE lifecycle. |
| `calendar` | Router, scheduler, source catalog and deferred page sync; database views remain core. |
| `social-publishing` | Router, publishing scheduler and UI; ordinary media remains core. |
| `notion-import` | Import/OAuth routers and source catalog. |
| `ai-platform` | AI routers, global surfaces and scheduler; existing provider work may finish. |
| `llm-wiki` | AI prerequisite, lifecycle transition and maintenance scheduler. |
| `grounded-notebooks` | AI prerequisite, router and global surfaces. |
| `automations` | Scheduler routes and governed jobs; local formulas and property rules remain core. |

## Website management

The optional `web-publishing` capability adds a multi-site manager at `/websites` and vault-scoped `/api/vault/sites` operations. Editorial configuration is synchronized; private service state and credentials stay local or on the configured server. Sources require explicit public fields, body and attachments. Reviewed snapshots use Astro and Pagefind; contact forms, subscribers and newsletter queues use a separate PHP/SQLite service. Production requires a separately configured destination and private delivery settings; previews always capture synthetic mail without real delivery. See `extensions/web-publishing/README.md` for the deployment and testing contract.

Record publication can include all descendants in the same table. By default, `subitem_ids` is empty. If the selected descendants change or a source excludes one of them, review stops before publication. Withdrawal applies only to the selected record.

Publication menus use existing index metadata without reading document bodies; when the index is unavailable, discovery is confined to the requested record or table domain. Website previews and table publication reviews locate inputs from the enabled native sources, freshly enumerate their table folders and root-level legacy namespace, and follow required translation identities. The existing page index supplies locator hints only: selected originals are read again before using identity, ownership, privacy or content. Unrelated nested vault domains are not scanned for document bodies. Each snapshot is bound to its vault, website and covered selection; post-render checks, confirmation and queued activation retain independent fresh reads and duplicate/missing-source rejection. Cold direct-page and translation-ancestor lookup can inspect bounded frontmatter to locate title-named files without consuming unrelated bodies. Missing selected table rows never trigger this broader metadata lookup.

On macOS cloud-backed vaults, complete local website preview construction runs in an owned child process, isolated from background Python work. It preserves both fresh source scans and the existing confirmation checks. The child accepts preview operations only, pins the authorized vault root, and has bounded request/result channels, a heartbeat and a construction deadline. Owner loss terminates its process group, including render and preview PHP subprocesses. Finder launches resolve PHP from the normal PATH first, then the standard Homebrew locations; they do not change the application PATH.

Device-private caches are authenticated with per-workspace keys. On POSIX, unchanged Markdown bytes may be reused across previews only after a fresh no-follow open, complete device/inode/mode/size/mtime/ctime match, placeholder rejection and final descriptor/path checks. The cache holds at most 128 MiB of source bytes and 20,000 notes, with bounded compressed/decoded storage. Every preview still discovers current files, detects duplicate identities, re-evaluates privacy and selections, and performs its independent final scan. Changed, unavailable or substituted originals cannot be hidden by cached content. Corrupt, aliased, oversized or unavailable caches fall back to original reads. Confirmation rereads current sources independently and does not enter the preview byte cache.

Record confirmation uses one newly read source snapshot for the binding, selection and bundle projection; it is not reused from preview or by the queued worker. Authenticated YAML parse results are keyed by the digest of freshly read originals, including during confirmation. Initial directory handles are reused within each scan (at most 64); each file still receives a fresh final no-follow path walk. Reviewed attachments are hash-verified into the completed HTML/search build. On APFS, independent copy-on-write files avoid rewriting unchanged attachment bytes; source identity and complete destination hashes are still verified. Unsupported filesystems retain bounded streaming copies; hard links are not used.

Preview attachment receipts bind their source identity and digest with a device-private authentication key. On Darwin volumes that explicitly return a write-generation count, unchanged evicted OneDrive attachments reuse verified private bytes without downloading the original again. The content count is checked before and after snapshot verification and before and after fresh copies. Missing native support, changed versions and invalid receipts require fresh bounded reads. Confirmation and activation keep independent original-byte verification.

Within a locked Pangea transfer, a freshly verified parent supplies the copy plan without repeating its full hash pass; every independent copied file is still checked against the reviewed digest. Activation freshly verifies both the parent and candidate, then checks the atomic pointer switch without rehashing the same trees for the pointer or retention. Standalone status reads still perform full integrity verification, and retention still fully verifies obsolete releases before removing them.

Generated routes, Astro assets and Pagefind files use authenticated, bounded 64 MiB generations. Preview and publication render caches have separate target-scoped namespaces; publication cache reuse is subordinate to the independently revalidated reviewed bundle and never supplies publication authority. Dependency keys cover renderer/service sources and locks, configuration, actual selections, consumed field labels and links, translation-family alternatives, navigation and language landing pages. Publishing or withdrawing a translation changes its page, original/sibling language links and dependent collections without invalidating unrelated articles solely because source ordering shifts. Search indexes the complete restored HTML tree after changes; unchanged builds skip Astro and Pagefind. Feeds, sitemap and routing files use the complete current model. Legacy redirect aliases are regenerated independently and do not enter shared HTML keys. Withdrawn routes are never restored; cache faults and unsupported platforms fall back to a complete build.

Both SSH and legacy-Pangea deployment retain a complete immutable release and atomic activation, while transferring only changed public files. Candidate manifests are streamed locally; the server verifies the expected current parent under the publication lock and makes independent copies of matching parent files. Deleted paths are absent from the candidate. Full candidate verification and parent/access checks still precede activation. Private service/configuration refreshes remain independent and never replace subscriber or contact databases. Synthetic staging and production drivers cover translation publication/withdrawal, unchanged transfers, tampering and rollback without accessing the real server.

Creation offers a blank website or a generic public URL import. Administrator-only `POST /api/vault/sites/import/preview` discovers bounded same-origin HTML pages and downloads validated raster images into an expiring, device-private snapshot. Every request and redirect validates public addresses and pins the connection while preserving Host/TLS identity; credentials, private-network targets, scripts and original form handlers are excluded. The review exposes paths, languages, image count and partial/unsupported-content warnings. `POST /api/vault/sites/import/create` accepts an explicit selection from that exact owner/vault-scoped snapshot and creates editable pages with a local destination; it does not publish. Original paths and language-specific landing pages survive, and links outside the imported selection continue to point to the original website. Public HTML import does not migrate CMS databases or JavaScript/server application behavior. The legacy pilot adapter remains compatible with existing sites but is not a generic creation option.

SSH destination configuration supports any provider with SSH command access, agent or explicit-key authentication, and passwords stored only in the system credential manager. Credentials are scoped to the exact vault, site, destination, hostname, port and remote account; changing the account does not reuse its password. Password writes are explicit and responses expose only whether a password is configured. Transfers can use SSH or SFTP. SFTP files first enter a private owned staging file, then the existing SSH/PHP namespace policy verifies their digest before promotion and atomic release activation. Both transports enforce system known-host verification. Connection checks distinguish a reachable SFTP server from missing SSH/PHP/SQLite publication capabilities; an SFTP-only account is not reported as ready to publish the private service.

After verified activation, SSH and native Pangea publication retain the current remote release and its actual predecessor per website/destination. Retention runs under the publication lock, verifies obsolete manifests before deletion, and never sweeps private services, user data or another namespace. Uploads register a private pending marker under that same lock so another publisher cannot prune a transfer awaiting activation. Unknown incomplete artifacts remain preserved. A cleanup failure leaves the new website active and reports `release_retention_pending` in the completed publication job; the next publication retries cleanup. Rollback continues to work between retained versions. Local publication history and local bundles are preserved.

Contact fields, their order/types/options/required status, localized labels/help/placeholders, introduction, submit button, confirmation and privacy description remain editable per website. Privacy/newsletter consent captions, policy-link captions and validation/submission-error messages have localized overrides with language defaults. `privacy_urls` provides per-language policy destinations in both static and PHP retry forms, with the legacy `privacy_url` retained as fallback. These links use the existing URL validation and uploaded-file export boundary. Choice fields preserve stable allowed values while captions vary by language. The public PHP retry form retains these captions, field hints and entered values without requiring JavaScript. Imported website forms are omitted until explicitly configured; no original form action is invoked by import.

Forms also edits `newsletter_privacy_text` per website language through the same autosave flow. The public newsletter renders this first-layer privacy notice as escaped text before consent, alongside its existing localized policy link. Empty older configurations retain their layout. `newsletter_names_required` preserves existing required-name behavior by default; disabling it makes both displayed name fields optional in HTML and the private service while keeping email and consent required. Partial optional names are staged until double opt-in confirms ownership, and malformed names remain rejected. Contact and subscription honeypots are hidden from assistive navigation and verified on the server: only an absent `website` field or the empty string is accepted. Filled zero values and malformed types are discarded without creating records or email, before consuming the legitimate submission rate allowance. No third-party CAPTCHA or tracking service is loaded.

Block titles use `heading_level` (H1–H6, H2 by default). A contact form omits its own heading when it repeats the enclosing page or block title; differently named embedded forms keep their heading.

Selected-content, collection and collaborator blocks can configure trailing action links, such as a link to the complete listing. These actions use the existing localized link editor, safe URL validation and uploaded-file export boundary. Articles created in Pages join the language’s aggregate RSS, as do new selected sources on migrated sites. Static pages, unpublished drafts and imported static-page overrides stay out; imported item identifiers and scoped source feeds remain stable.

Opening Webs loads website configuration independently of the vault catalogue. Content sources are loaded on demand when opening Contents or Pages and reused across tab changes until refresh. Catalogue validation errors remain visible without hiding existing websites or preventing manual-page editing. Publication still requires a successful review and unchanged source validation.

Selected Markdown, registry and attachment reads tolerate transient cloud hydration by restarting the complete bounded read or snapshot at most three times. Each attempt pins the resolved source and verifies its descriptor/path identity and byte count; unstable bytes and temporary copies are discarded. Persistent changes, links outside the authorized root and oversized files remain errors. A reviewed attachment hash mismatch is terminal, and a real content edit after review still rejects confirmation before changing publication selection or creating a job. This recovery never retries a publication mutation.

The Temenos import preserves public attachment URLs, publication years, materials, collaborator destinations and article sharing. Draft translations are excluded before collecting their unique public assets. Home reading selections keep their configured order, with a unique original-language fallback when a translation is unavailable. The imported-record catalogue exposes only public identifiers and available languages; editors can withdraw one language or one collection appearance without changing the original note. Withdrawn pages and their aliases return HTTP 410 and stay withdrawn across later publications; restoring a version removes its tombstone. Sitemap and RSS navigation use the selected deployment URL, while HTML canonical links retain the production origin.

Legacy section and taxonomy RSS URLs, XML aliases, GUIDs, publication dates and full item descriptions are retained; feed navigation remains scoped to the selected deployment.

Logo, favicon and font files use upload controls; image thumbnails preserve transparency. Editor-only `POST /api/vault/sites/{site_id}/theme/assets` accepts bounded image/font files (4 MB), stores immutable content-addressed assets with synchronized editorial configuration, and returns a reference without changing the website revision. Autosave selects the reference. The image endpoint returns a bounded PNG thumbnail; previews cannot read unselected uploads from another website or unselected private vault files. Original files enter the public bundle only when explicitly selected.

Appearance groups brand palette, general colours and regional header/body/footer/button assignments. The secondary brand colour and muted text remain independent. Assignments can inherit, reference a palette colour, select white/black or use a custom colour; references remain linked through later palette edits and autosave preserves unrelated theme tokens and assets. Logos are not recoloured: the header background must preserve their visible shapes. Explicit regional assignments enable an `appearance` CSS layer between components and page/block adjustments; the CSS parser places legacy unlayered rules in components while preserving saved stylesheet source. Without regional assignments the old stylesheet behaviour is retained, and advanced CSS remains the final layer. See `frontend/src/features/websites/WebsiteColors.tsx`, `extensions/web-publishing/renderer/src/lib/color-tokens.json` and `backend/domains/sites/stylesheets.py`.

Typeface controls use the shared searchable selector with system typefaces and uploaded WOFF/WOFF2/TTF/OTF fonts. System availability depends on the visitor’s device; uploaded files provide consistent typography. Font samples use `/api/vault/sites/{site_id}/theme/font` with no-store, editor-scoped reads, isolated aliases, at most 24 families and a 16 MB transfer budget. Equivalent font configurations do not reload after unrelated autosaves. Samples are removed on scope changes or unmount and never restyle Gnosi.

Header actions and split-block actions use the shared localized navigation-link contract with link, button or outline appearance. Missing legacy split actions retain their compatibility fallback; an explicit empty list removes it. Source page size and public tag filtering operate only on the reviewed public record projection. The renderer provides responsive navigation and rich imported listings without depending on Drupal JavaScript. New pilot imports seed editable public actions and contact privacy acceptance.

Website configuration autosaves through the shared draft writer and save-status badge. Writes are serialized, new edits survive an earlier response, and configuration revisions rebase only after acknowledgement. Review and publication wait for pending changes; failures retain the draft and offer retry. Private service settings and target connections also autosave, while publishing and campaign delivery remain explicit actions.

Captured test emails are readable from the delivery queue through administrator-only `captured_get` and `captured_apply` service operations. Private regular-file captures must match the selected site queue and synthetic recipient; lifecycle links must match the configured endpoint and queue-token binding. Reading is inert, HTML previews disable navigation and remote assets, and explicit Gnosi test forms invoke the same confirmation/preferences/unsubscribe token operation as public POST. Real delivery and production remain disabled; external pilot links keep their normal HTTP authentication.

Newsletter drafts autosave privately per website and destination in `newsletter_drafts`, with optimistic revision checks. The administrator-only `/sites/{site_id}/newsletter` resource offers only whitelisted title, path, language and excerpt data from the active published release. Its review endpoint composes a digest or featured-reading template with an introduction, up to 20 unique ordered pages, escaped HTML, matching plain text and links under the published deployment URL. Changed publications, withdrawn entries and other-language selections require a fresh review. The existing PHP sanitizer, email theme, audience review and explicit queue action remain authoritative; edits invalidate review. Manual HTML/text remains available. Drafts are outside the vault and public bundles, and website rollback does not restore them.

Each Pangea private-service SSH login allows up to three attempts after transient disconnects before sending a password or command. Bounded sessions are serialized through child closure; queueing, login, backoff and commands share one 45-second deadline. If a known transport disconnect persists, semantic reads (status, lists, exports and captured email) can restart once automatically within that same deadline and connection slot. Host-key, login, policy, service and invalid-response errors do not trigger read recovery. Mutations, campaign previews, queueing and captured-link actions are never replayed after an uncertain response. See `backend/domains/sites/bounded_bridge.py`, `backend/domains/sites/pangea.py` and their recovery tests.

Bounded Webs SSH/Suweb sessions normalize a copy of the maintained external driver’s connection settings. An explicit `WORKING_DIRECTORY` wins; otherwise the historical `DRUPAL_PATH` value supplies the working directory. The original settings remain unchanged. This transport compatibility does not enable Drupal content synchronization.

The toolbar exposes **Manage hosting** and confirmed **Delete website** actions. The Hosting tab adds and removes local or SSH destination registrations, including the last destination. `DELETE /api/vault/sites/{site_id}?revision=N` requires an administrator and the current configuration revision. Removal preserves vault content, remote published files and private history; local servers and reviewed previews stop, and the local worker receives its stop marker. Pending publications or a publication lock block removal until resolved. New previews and publication jobs recheck configuration under the operation transaction before registration, preventing stale work from reviving a removed destination.

Historical versions remain visible after removing their hosting. Their restoration action is replaced with a removed-hosting label; the backend rechecks the current configuration under its publication lock and returns a controlled conflict without activating an orphaned version.


The Pages editor uses a selectable block canvas with desktop/mobile previews, pointer and keyboard ordering, undo/redo, and per-block width, image width, alignment and spacing. Text blocks reuse the shared rich Markdown editor. Imported static pages are offered through the read-only editable-pages projection: adding one creates an explicit editorial override, preserving its original snapshot and language/URL binding. Unambiguous text/image rows become split blocks; complex layouts remain intact HTML with safe inline text editing. Preview HTML is isolated in opaque scriptless frames with external resource loading blocked. Public rendering sanitizes imported HTML, preserves static column layouts and keeps full-width blog figures separate. Publication remains an explicit reviewed action. Like other enabled applications, Websites follows the saved pinned order in the application rail and remains available through Quick access when unpinned.

The footer social-network settings provide a labelled icon and URL field for each supported network, with custom links retained separately. Empty URLs omit the network. Published footers show primary-colour icons with accessible names and tooltips; language-specific links follow the current page language.

The footer contains the subscription form, a responsive row of columns, and a smaller copyright/legal row. The automatic layout places map/RSS links left, contribution links centrally, and social icons right. Navigation & languages exposes a footer builder: enable customization once, add or reorder columns, set their language/alignment, and compose both full-width and column blocks with the same visual editor used by pages. Text, images, galleries, selected content, collections, forms and buttons share asset/export safety; Links, Social networks and Newsletter widgets use the website settings. Copyright text and adjacent legal links are editable. Repeated widgets use instance-scoped identifiers; an explicitly empty layout stays empty.

Webs cards show their contents by default. Callers can opt into a foldable card; independent subsections still fold without unmounting their drafts or in-progress uploads. Page sections can be added as rows containing one to four columns; each column has rich text, image insertion and the existing block controls. Rows and columns support reordering and removal, with undo/redo at the page level. All content and layout edits autosave through the existing serialized website writer, including after folding or leaving a tab. Existing flat and imported HTML blocks remain unchanged until explicitly edited. Public rows use equal-width columns on desktop and stack on mobile. Foldable subsections start folded by default; opening or folding them does not pause autosave. Overview cards stay open. Contents and Pages expose their controls directly without a redundant outer disclosure.

Advanced CSS exposes the packaged base, template and page-layout stylesheets as separate editable layers, plus the existing additional CSS. A missing override uses the packaged original; an explicitly empty override removes that layer. Changes autosave per website and can restore the original. Publication validates each layer and emits one content-hashed CSS asset before generated theme/page rules. The font manager offers system/imported typeface selection, automatic file metadata, and a curated Google Fonts/Fontsource catalogue. A Google Fonts specimen, selection or CSS URL imports regular and bold faces without requiring family names or file paths. Remote requests reuse the public-address-pinned, bounded downloader; provider CSS is parsed only and never published. Downloaded fonts become immutable site-scoped local assets, selected through the existing autosave writer. Catalogue links expose provider/licensing information; visitors use the locally published files.

Webs separates Configuration (identity, languages and redirects), Menus (navigation and legal links) and Blocks & regions (shared layout). SiteRegion groups contain the same SiteBlock editor used by pages and are placed in the header, before content, after content or footer, optionally restricted by language. Shared blocks are stored once per site and rendered around each page; page blocks stay local to that page. Existing header actions, footer columns, newsletter and social profiles remain unchanged. Region edits use the existing serialized autosave, asset export, block CSS validation and renderer. Catalogue options load visible, isolated font samples with two concurrent requests; an authenticated, bounded preview endpoint validates provider files without importing into the vault.

## Website statistics

The Statistics tab reads each website's public Webalizer/AWFFull monthly summary
through `GET /api/vault/sites/{site_id}/statistics`. The optional `statistics_url`
configuration defaults to `/webalizer/` on the website origin. Editor access and
Vault access checks apply; responses are not cached. Public HTTP reads reuse the
pinned-address transport, reject private addresses and redirects to them, and
limit the request to twenty seconds and one MiB. Remote HTML is parsed into
monthly counters and never rendered in the application.

The dashboard provides a month selector, visits/pages/hits/client/transfer cards,
a visits chart and an accessible history table. It displays the source's
update timestamp and retrieval time. Current months are partial, server clients
are not unique people, and bot traffic may be included. Unsupported or unreachable
reports produce a visible error with refresh available rather than zero totals.

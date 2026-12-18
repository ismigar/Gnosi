# Gnosi changelog

## Gnosi 4.0.1

_2026-12-14 · Release candidate_

### Highlights

- Desktop users can opt in to pseudonymous usage statistics from Help and turn them off there at any time. Statistics cover daily activity, version changes and operating system. No document contents are sent.

### Improvements

- Reading notes now follow the source language. Index notes group main ideas and foldable subnotes by section, with pending validations clearly marked.
- Set multiple reminders for an event and configure default reminders. Add travel time before and after an appointment and sync the travel blocks to Google Calendar.

### Fixes

- Keep focus in the search field while typing, undo committed title edits, and remove deleted records from the view.

## Gnosi 4.0.0

_2026-12-08 · Release candidate_

### Highlights

- Publish and manage multiple websites directly from Gnosi with reviewed staging snapshots, theme parity, incremental previews, generic import, newsletters and automatic rollback retention.
- Organize your workspace on a personal Home canvas with configurable rows, adjustable heights, automatic saving and embedded knowledge views.
- Process books and long documents with paired reading and review, selective visual PDF inspection, heading hierarchy, selectable reading depth (Essential, Balanced or Exhaustive), section-grouped notes and depth-scaled preflight budgets.
- Chain multi-step automations, supervise long runs with the agent watchdog, run skill regression audits, route skills to preferred roles and configure model tier fallbacks.
- Synthesize bibliographic evidence, import PDF resources directly, use ISBN catalog fallbacks and search with faster deduplicated results.
- Generate resilient daily audio briefings with bounded segments, automatic factual and coverage reviews and whole-day narration budgets.

### Improvements

- Review resource processing in a streamlined preflight dialog with localized spending limits, prefix caching, larger reading chunks, direct publication of saved reviews and reader-first citation repairs.
- Reorder sidebar apps, act on selections from a unified bottom bar, view restored sidebar tooltips and press Cmd/Ctrl+W to close the active tab or item before the window.
- Open quicker notebook overviews and continue PDF selection conversations with explicit coverage reporting.
- Collapse website rows, search live publications, stream large public attachments and keep website renderer caches isolated.
- Retired the legacy Drupal synchronization connector and external Zotero resource links in favor of native Websites publishing and direct local resource opening.
- Preview image property links and attachments on hover, keep embedded view toolbars clear on scroll and display consistent highlight colors.
- Follow background progress with unified loading and activity indicators across pages, graphs and jobs.
- Coordinate desktop release packaging through resumable sessions with verified final cleanup.

### Fixes

- Preserve paid proposals and source evidence across interrupted passage reviews, retry pending passages cleanly and calculate input-token budgets accurately for visual PDF pages.
- Keep bibliographic search responsive by offloading vault reads, parallelizing Unpaywall lookups, opening assigned profiles directly and refreshing citation authors.
- Evict deleted or missing pages from cache, refresh embedded views reliably and keep page history titles consistent.
- Stabilize website previews, asset continuity and publication status checks on cloud-backed vaults.
- Recover timed-out reviews and overlong evidence digests automatically while preserving coverage of minority themes.
- Normalize highlight colors in the editor, fix clipped table row controls and stabilize the drawing editor and hover previews.
- Preserve newsletter layout tables in Reader and refine calendar and handwriting assistant handling.

## Gnosi 3.2.0

_2026-10-21 · Stable_

### Highlights

- Configure bots and profiles in one list, choose the primary assistant on its card, and set how each participates in the team. Select an assistant for a single turn with its command.
- Compare provider-specific prices, context windows and capabilities, inspect role suitability and run explicitly authorized synthetic evaluations.
- Browse and search workspace templates with localized previews, and inspect included files and possible sensitive content before sharing.
- Work with assistants in dedicated workspaces with explicit permissions, reusable skills and desktop integration.
- Dictate and listen to assistant conversations, with shared speech controls and optional local transcription.

### Improvements

- Edit assistant instructions, skills and scoped sources, including account-specific mail access, with clearer saved settings and personal model aliases.
- Navigate dialogs, settings, tables and lists more consistently with the keyboard and clearer focus indicators.
- Create resources with visible progress, type-specific templates and automatic covers.
- Role names now clearly distinguish the Director, who coordinates the team, from the Expert, who provides specialist knowledge.
- Team settings save complete changes automatically. Task recipients and temporary models and skills use named multiple selections, with guidance when no options are available and consistent explanations in all four languages.
- Each bot shows a recommended LLM profile based on its tasks and skills. Disabling a plugin disables and hides its bot; its settings are kept for reactivation.
- Set reasoning effort per assistant for compatible OpenRouter models, with automatic saving and support for tool use.
- Follow source processing from a compact progress card after closing the dialog or moving to another page.
- Read gallery notes in full-width cards that grow with their content, one below another. Choose limited or content-sized height for any view embedded in a page.
- Connect Microsoft calendars in read-only mode and work with calendar and planning tools in the workspace.
- Keep favorites and bookmarks together, and preserve Reader subscriptions in the active Vault.
- Work with spreadsheet-style record grids, interactive timelines, consistent dates and more flexible embedded views.
- Edit embedded note content directly, with automatic saving, and create translated pages from existing content.

### Fixes

- Open attached documents in the internal reader with the PDF resources included in desktop builds.
- Distinguish unknown model prices and capabilities from confirmed values when comparing offers.
- Model comparison now preserves concurrent edits, distinguishes exact provider offers and shared benchmark variants, and applies role filters to the selected offer’s declared capabilities. Refresh, sorting, filtered counts and parameter review are more consistent.
- Settings scroll with navigation keys from reading text and standalone switches while text fields and selectors retain their own keyboard controls.
- Team help is optional: each assistant keeps its model and handles ordinary work, delegating only when support is needed, without chains of delegation.
- Resume long-source processing with the document’s global context preserved, and repair invalid references without rewriting valid notes.
- View settings retain their values and edits; Space enters grouped notes and Escape returns to and collapses the group. Slow cloud files no longer block other requests while checking view usage. New views allow choosing a source table when no table is active, making its fields available in every settings tab. The height limit is adjustable from 1 to 100% of the window (70% by default) and is retained when switching modes. Grouping supports every field type, and tab hints stay hidden while the menu is open.
- First-start configuration is stored outside the app so its installed signature remains intact.
- Page properties correctly display checkboxes, zero values, field icons and calculated results. Dates and selections respect the page lock, and Zotero resources can be opened from their property. Fields follow their configured order, and Manage Fields lets you inspect and remove page-only properties without duplicating the title. Numeric fields can display progress bars or rings across pages and views, with a configurable scale and visible percentage.
- Open mail more responsively and control account visibility while preserving local archives, saved credentials, drafts and blind-copy recipients.
- Keep project plans isolated and rebuild schedules without changing the underlying tasks.
- Cancel streamed assistant responses reliably in the desktop app.

## Gnosi 3.1.0

_2026-09-24 · Stable_

### Highlights

- Chat, application actions and scheduled work now use a shared assistant with its assigned skills, instructions and model policy.
- Turn conversations into reviewed, reusable skills and manage scoped memories with search, editing, activation and expiry controls.
- Process sources with contextual reading that preserves structure and references, reviews the document as a whole and can resume interrupted work.

### Improvements

- Choose a fixed model, allowed fallback models or automatic model selection according to the task for each assistant.
- Inspect AI activity, execution details and progress in one place, with cancellation and resumption where supported.
- Translate skill instructions on request for reading while keeping the original instructions unchanged for execution.
- Compare models using clearer filters, refreshed parameter information and your configured currency.

### Fixes

- Assigned skills remain available when several catalog requests arrive during startup.
- Dimensions searches authenticate the configured API key before requesting results.

## Gnosi 3.0.4

_2026-09-17 · Release candidate_

### Highlights

- On macOS, Gnosi requests cloud-only files through the operating system when their content or navigation metadata is needed, without opening another app or downloading the entire vault.

### Improvements

- Graph Config is under Basics, Plugins is under Advanced, and the empty Knowledge & AI group has been removed.
- The desktop app uses the operating system's folder picker to select the vault container.
- After installing on macOS, Gnosi offers to eject its installer image and optionally move the DMG to the Trash.
- Save Reader articles directly as Resources, retaining their source and avoiding duplicates from the same original URL.

### Fixes

- Selecting a container discovers its existing vaults, lists them in the interface, and shows the complete container path in Settings.
- Cloud discovery preserves cached page and favorite metadata when files are temporarily unavailable; failed downloads return an explicit retryable error instead of empty content.
- Google sign-in opens the system browser, reuses the entered email address and preserves the Settings window.
- Microsoft desktop sign-in supports native application registrations and UNED addresses. Institutional accounts may still require administrator approval.
- Embedded views no longer flicker when saving, and unchanged editor content no longer triggers unnecessary autosaves.
- Changing a page title or favorite no longer overwrites recently autosaved text.
- The desktop update notice now checks periodically for newly published releases, and the macOS installer action can be retried.

## Gnosi 3.0.3

_2026-09-16 · Release candidate_

### Highlights

- On macOS, Gnosi requests cloud-only files through the operating system when their content or navigation metadata is needed, without opening another app or downloading the entire vault.

### Improvements

- Graph Config is under Basics, Plugins is under Advanced, and the empty Knowledge & AI group has been removed.
- The desktop app uses the operating system's folder picker to select the vault container.
- After installing on macOS, Gnosi offers to eject its installer image and optionally move the DMG to the Trash.
- Save Reader articles directly as Resources, retaining their source and avoiding duplicates from the same original URL.

### Fixes

- Selecting a container discovers its existing vaults, lists them in the interface, and shows the complete container path in Settings.
- Cloud discovery preserves cached page and favorite metadata when files are temporarily unavailable; failed downloads return an explicit retryable error instead of empty content.
- Google sign-in opens the system browser, reuses the entered email address and preserves the Settings window.
- Microsoft desktop sign-in supports native application registrations and UNED addresses. Institutional accounts may still require administrator approval.
- Embedded views no longer flicker when saving, and unchanged editor content no longer triggers unnecessary autosaves.

## Gnosi 3.0.2

_2026-09-12 · Stable_

### Highlights

- New searchable help center with getting-started guides in English, Catalan, Spanish and French.

### Improvements

- Open relevant help directly from the app sidebar and desktop Help menu.
- Help follows the light, dark or system appearance selected in Gnosi and preserves it across articles and languages.

## Gnosi 3.0.1

_2026-09-11 · Stable_

### Fixes

- The desktop app now starts when another local service uses its usual port, and consistently opens its initial window.
- Opening Gnosi again restores a main window after the previous window has been closed.
- Corrected the application logo and made the macOS installer compact, with a plain background and no oversized central logo.

## Gnosi 3.0.0

_2026-09-02 · Release candidate_

### Highlights

- Gnosi 3.0 establishes one canonical repository with a modular FastAPI backend and a feature-oriented React 19 interface.
- The complete production interface uses strict TypeScript and deterministic OpenAPI contracts through a shared data layer.

### Improvements

- Canonical, provider-neutral data directories and verified 2.x migrations keep local Vaults recoverable across native, Docker and desktop installations.
- Electron 43 provides isolated IPC, owned backend startup and architecture-specific packages for macOS, Windows and Linux.

### Fixes

- Node 22.22.2 and the pnpm and uv locks remove duplicate dependency graphs and make local releases reproducible.
- Release gates validate source identity, generated clients, documentation, migrations and architecture-separated installers before publication.
- Windows packaging now allows a bounded cold resource verification to finish without weakening the fail-closed package policy.
- The macOS Intel package pins the NumPy ABI compatible with its Torch runtime.
- Knowledge restores missing favorites and dashboard icons when their files are stored only in the cloud.
- Duplicate vault registrations can be removed without deleting shared files or deactivating the selected vault.

## Gnosi 3.0.0-rc.2

_2026-09-01 · Release candidate_

### Fixes

- The frozen Python graph now selects compatible wheels for every supported macOS, Linux and Windows desktop architecture.
- Desktop packaging now accepts third-party namespace metadata while continuing to reject unreviewed Gnosi-owned resources.

## Gnosi 3.0.0-rc.1

_2026-09-01 · Release candidate_

### Highlights

- Gnosi now has one canonical repository with a modular FastAPI backend and a feature-oriented React interface.
- The complete production interface is TypeScript-based and uses generated OpenAPI contracts for safer server data access.

### Improvements

- Portable data directories, explicit shared-environment configuration and verified migrations keep local Vaults recoverable across native, Docker and desktop installations.
- Electron 43 adds an isolated IPC contract, owned backend startup and architecture-specific packaging for macOS, Linux and Windows.

### Fixes

- Node 22.22.2, pnpm and uv now provide frozen, reproducible dependency graphs without duplicated npm or Python environments.
- Release validation now checks source identity, documentation, generated clients, installers and architecture-separated artifacts before publication.

## Gnosi 2.0.6

_2026-08-26 · Stable_

### Highlights

- Browser navigation and API routes now respect the active Vault, keeping each context isolated.

### Improvements

- Contextual focus indicators once again make the active element clear.

### Fixes

- Windows packaging isolates its Python environment and enables long paths to avoid conflicts with other processes.
- Contextual tooltips close correctly when menus open, and view drafts can be cancelled without stale state.

## Gnosi 2.0.5

_2026-08-25 · Stable_

### Improvements

- Release tags are now checked against the packaged version, localized notes and changelog before any platform build starts.

### Fixes

- Updated desktop and backend dependencies improve compatibility and release reliability across macOS, Windows and Linux.

## Gnosi 2.0.1

_2026-08-24 · Stable_

### Fixes

- Desktop packages now include the XML safety dependency required by the academic literature connector.
- Release tags now use the configured local runners, avoiding hosted Actions budget limits.

## Gnosi 2.0.0

_2026-08-24 · Stable_

### Highlights

- Grounded Notebooks let you build a conversation from the attachment and URL fields of selected Resources, with answers supported by navigable evidence citations.

### Improvements

- Choose the exact sources or complete linked notebooks to include in each conversation, and organize Resource sources into groups.
- Dialogs now respond to Escape and the shared interface adds automated accessibility coverage.

### Fixes

- Notebook conversations now keep their read-only source tools isolated and report their available tools accurately.

## Gnosi 1.0.7

_2026-08-19 · Stable_

### Improvements

- Secondary capabilities now activate per Vault as built-in plugins. Existing Vaults migrate to core-only mode without losing data or settings; sharing, mail sync, publishing and user automations stay paused until reactivated.

### Fixes

- Fixed Gallery database view rendering when displaying authorship properties.

## Gnosi 1.0.6

_2026-08-19 · Stable_

### Fixes

- Fixed local data directory fallbacks and release version synchronization across desktop packaging manifests.

## Gnosi 1.0.5

_2026-08-16 · Stable_

### Fixes

- macOS Intel builds now include the cryptography wheel compatible with this architecture.
- Packaged applications pin the backend Python runtime so they start consistently after installation.

## Gnosi 1.0.4

_2026-08-15 · Stable_

### Fixes

- Desktop packages once again include the native-menu module, so the application starts correctly after installation.
- The packaged application starts its complete bundled backend from the correct executable path and stores runtime data in the user’s writable application folder.

## Gnosi 1.0.3

_2026-08-15 · Stable_

### Improvements

- The native desktop menu now follows Gnosi’s language and includes Settings, Check for Updates and standard macOS actions.

### Fixes

- A new window can now be opened after the last Gnosi window is closed.
- Production builds no longer expose reload actions or developer tools.

## Gnosi 1.0.2

_2026-08-15 · Stable_

### Improvements

- The desktop update notice is now smaller and quieter, and it surfaces errors from user-initiated actions.

### Fixes

- On macOS, the update action now downloads the correct official DMG instead of offering a restart that ad-hoc signatures cannot complete.
- Release history no longer opens automatically when the application starts or before an update download.

## Gnosi 1.0.1

_2026-08-15 · Stable_

### Fixes

- The Gnosi icon now shows a centered white G with the correct blue margin in the desktop application and on the web.

## Gnosi 1.0.0

_2026-08-15 · Stable_

### Highlights

- Gnosi 1.0 brings sources, evidence notes, connected synthesis and citation handoff together in one local-first research workspace.
- Assistant responses can link supported claims to exact Vault, Reader or web sources.

### Improvements

- A multilingual Research Starter Workspace demonstrates the complete path without requiring an AI provider or external account.
- Vault inventories return complete, paginated and deduplicated results without unnecessary model calls.
- Background analyses can be refreshed, resumed or cancelled, with bounded retries and recovery after a restart.
- Response details expose the plan, privacy boundary, evidence, verification status and processing time.

### Fixes

- Vault requests no longer repeat the same tools until they time out or exhaust the recursion limit.
- Failed or incomplete requests now preserve useful diagnostics and offer clear recovery actions.

## Gnosi 1.0.0-rc.3

_2026-08-14 · Release candidate_

### Highlights

- Create Vaults from an official template repository directly in the application.
- Plugins share a repository experience with verifiable provenance information.

### Improvements

- Official indexes and packages are verified with SHA-256 and Ed25519 signatures before installation.
- Vaults and plugins can be exported as filtered packages and prepared for moderated publishing.

## Gnosi 1.0.0-rc.2

_2026-08-03 · Release candidate_

### Highlights

- Desktop applications now use the official Gnosi icon on macOS, Windows and Linux.

### Improvements

- Release builds verify the macOS signature, application icon and packaged interface before uploading installers.

### Fixes

- The macOS application bundle is fully sealed so the system no longer reports it as damaged.
- Desktop installers now include and load the complete Gnosi interface.

## Gnosi 1.0.0-rc.1

_2026-08-03 · Release candidate_

### Highlights

- Settings are organized into clearer sections and tabs.
- A new engineering documentation portal makes the system easier to understand and maintain.

### Improvements

- The knowledge graph has clearer edges, loading feedback and more focused hover relationships.
- Vault navigation and page controls are more consistent and easier to identify.

### Fixes

- Several visual inconsistencies in Settings have been corrected.
- Expanded and selected interface states are preserved more reliably.

## Gnosi 0.3.0-rc.1

_2026-08-01 · Release candidate_

### Highlights

- First release candidate with desktop packages for macOS, Windows and Linux.

### Improvements

- Desktop update detection and installation foundations are included.
- Official plugin packages and their distribution index are included with releases.

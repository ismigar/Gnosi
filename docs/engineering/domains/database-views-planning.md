---
status: implemented
last_verified: 2026-12-30
source_paths:
  - frontend/src/features/vault/dashboard
  - frontend/src/features/vault/views/vault-table
  - frontend/src/features/vault/views/tableRecordFocusUtils.ts
  - frontend/src/shared/records/model/subitems.ts
  - frontend/src/features/vault/views/RecordSubitemProvider.tsx
  - frontend/src/shared/record-views/RecordSubitemAction.tsx
  - frontend/src/features/vault/views/db-view-embed/ViewContainers.tsx
  - frontend/src/shared/record-views/pinnedViewOrder.ts
  - frontend/src/features/vault/view-config/page-view-modal/ViewRegistryOptions.tsx
  - frontend/src/shared/filtering/exposedFilters.ts
  - frontend/src/shared/filtering/useExposedFilters.ts
  - frontend/src/features/vault/views/ExposedFilters.tsx
  - frontend/src/shared/records/hooks/useViewSearch.ts
  - frontend/src/features/vault/views/ViewSearchScope.tsx
  - frontend/src/features/vault/dashboard/useContentCreation.ts
  - frontend/src/features/vault/dashboard/DashboardWelcome.tsx
  - frontend/src/features/vault/dashboard/DashboardSidebar.tsx
  - backend/data/db.py
  - backend/api/vault_routes.py
  - backend/domains/vault/tables/catalogs
  - backend/domains/vault/tables/formula_recalculation.py
  - backend/domains/vault/tables/rules
  - backend/domains/vault/views/filters.py
  - backend/domains/vault/views/row_resolution.py
  - backend/domains/vault/views/snapshot_markup.py
  - backend/domains/vault/views/snapshot_materialization.py
  - backend/domains/vault/views/sorting.py
  - backend/api/vault_views_routes.py
  - backend/api/planning_routes.py
  - backend/domains/planning/project_scope.py
  - backend/api/virtual_fields.py
  - backend/services/table_system_dates.py
  - backend/services/option_catalogs.py
  - backend/services/action_rules.py
  - backend/services/rule_engine.py
  - backend/services/view_snapshot.py
  - backend/services/planning_engine.py
  - backend/services/project_planning.py
  - backend/services/planning_scheduler.py
  - pipeline/scripts/migrate_table_system_dates.py
  - frontend/src/features/vault/views/VaultTable.tsx
  - frontend/src/features/vault/editor/BlockEditor.tsx
  - frontend/src/features/vault/properties/VaultDateProperty.ts
  - frontend/src/features/vault/properties/vault-date-property/dateModel.ts
  - frontend/src/features/vault/views/db-view-embed/useEmbedLoad.ts
  - frontend/src/features/vault/views/db-view-embed/useEmbedTabActions.ts
  - frontend/src/shared/record-views/VaultTimeline.tsx
  - frontend/src/shared/record-views/vault-timeline
  - frontend/src/features/vault/VaultDashboard.tsx
  - frontend/src/features/planning
  - frontend/src/shared/dates/projectPlanning.ts
  - frontend/src/shared/filtering/vaultFilters.ts
tests:
  - frontend/src/features/vault/dashboard/DashboardContent.test.tsx
  - frontend/src/features/vault/dashboard/DocumentPane.test.tsx
  - frontend/src/features/vault/views/vault-table/refreshContinuity.test.tsx
  - frontend/src/features/vault/views/vault-table/rowKeys.test.ts
  - frontend/src/features/vault/view-config/PageViewModal.pinned-order.test.tsx
  - frontend/src/shared/filtering/exposedFilters.test.ts
  - frontend/src/features/vault/views/db-view-embed/DbViewEmbed.presentation.test.tsx
  - backend/tests/test_exposed_view_configuration.py
  - frontend/src/shared/record-views/VaultTimeline.test.tsx
  - frontend/src/shared/record-views/VaultTimeline.interactions.test.tsx
  - frontend/src/shared/record-views/vault-timeline/useVaultTimelineController.test.tsx
  - frontend/src/shared/record-views/vault-timeline/timelineScale.test.ts
  - frontend/src/features/vault/views/db-view-embed/DbViewEmbed.test.tsx
  - frontend/src/features/vault/views/db-view-embed/DbViewEmbed.continuity.test.tsx
  - frontend/src/features/vault/properties/UnifiedDateEditor.i18n.test.tsx
  - frontend/src/features/vault/properties/vault-date-property/dateModel.formatting.test.ts
  - frontend/src/features/vault/dashboard/TablePane.test.tsx
  - frontend/src/features/vault/dashboard/creationFlow.test.tsx
  - frontend/src/features/planning/ProjectPlanningPage.test.tsx
  - frontend/src/features/planning/public-entry.test.ts
  - backend/tests/test_action_rules.py
  - backend/tests/test_database_rules_views_domain_contract.py
  - backend/tests/test_rule_engine_derived_order.py
  - backend/tests/test_rollup_percent_checked_parity.py
  - backend/tests/test_option_catalogs.py
  - backend/tests/test_vault_formula_recalculation_domain_contract.py
  - backend/tests/test_table_system_dates.py
  - backend/tests/test_migrate_table_system_dates.py
  - backend/tests/test_table_view_name_hygiene.py
  - backend/tests/test_view_snapshot.py
  - backend/tests/test_view_filter_rename.py
  - backend/tests/test_snapshot_sort_accent_parity.py
  - backend/tests/test_planning_engine.py
  - backend/tests/test_planning_agent_tools.py
  - backend/tests/test_planning_scheduler.py
  - backend/tests/test_planning_project_isolation.py
  - backend/tests/test_project_planning.py
  - backend/tests/test_virtual_fields_graph_projection.py
  - backend/tests/test_pipeline_naming.py
  - frontend/src/shared/dates/projectPlanning.test.ts
  - tests/e2e/tests/e2e/dashboards.spec.ts
---

# Database views and project planning

Table refreshes retain loaded batches, the active record and column, and surviving input identity and caret. Opening a record retains its originating inline table, including selection, expanded rows and both scroll axes. Returning to an existing cell preserves its column and viewport. Removed or filtered records use a surviving-cell fallback without stealing another editor’s focus; an empty view clears the active cell and anchor.

Row identity follows the current descriptors even while virtualizer measurements lag. Refreshes reveal an existing selected record moved into a collapsed group or parent, while explicit user collapses remain respected. Batched tab closures promote only tabs still present after preceding closures.

## Structured knowledge model

A Gnosi database is a schema and view layer over pages, normally rooted in a
Vault folder. Page front matter contains record values. Registry data defines
field types, view configurations, formulas, rollups, relations, options,
display settings, and actions.

Each active Vault resolves to one locally stored SQLite engine and typed session
factory. The engine registry is keyed by Vault path, uses a typed SQLAlchemy
declarative base, runs schema migration before first connection and disposes
pooled connections on Vault deletion. SQLite files remain outside cloud-synced
Vault storage.

At least one main view is an invariant. Startup and read-time repair paths
restore it when legacy or interrupted writes leave a table without a valid
view.

## Creating database groups

The welcome screen's Create a DB button and the sidebar's Add database control
share one creation action. Both create a registry database group through
`/api/vault/databases`, refresh the registry and leave page documents unchanged.
The name is trimmed; cancel and blank names do not write, and a failed request
keeps the group prompt available for retry.

A table is a separate object created inside a selected group, with its main
view. Legacy pages marked `is_database: true` remain supported by the page API;
they are not silently converted, deleted or reinterpreted by the welcome action.

## System audit dates

Every table owns read-only creation and last-modification properties. New
tables localize their labels from the request language or the current
interface language in Settings, and keep both properties at the end of the
schema. Record creation stamps both values; later saves preserve creation and
refresh modification.

The idempotent migration recognizes only explicit system types and known
legacy labels, so unrelated `date` fields and internal `created_at` or
`last_edited_at` metadata remain untouched. Deterministic Notion clones can
backfill authoritative audit timestamps by mapping configured database and
page UUIDs, without title matching. The complete Notion index is fetched
before writes, and each changed registry or Markdown file is backed up.

## Table and view name hygiene

Registry table and saved-view labels are normalized at load and write
boundaries. Decorative emoji and pictographic symbols are removed while
accents and meaningful punctuation are retained. The locked main view is
always named exactly after its owning table, and its `is_main` marker remains
authoritative.

## Table navigation hierarchy

The Vault sidebar presents each table as a parent node with two independent
child groups: `Content` contains the table's records and `Views` contains its
saved views. Both groups are collapsed by default, as are table nodes and
top-level navigation sections, so a table with many records or views remains
scannable. Expanding one group must not implicitly expand the other; each
section keeps its own persisted state and all labels go through the frontend
localization catalog.

## View pipeline

`VaultTable.tsx` delegates to the typed `vault-table` controller and layout.
The shared `VaultViewBody` table adapter preserves valid row-array identity,
unknown metadata extensions and selection callbacks. Cell editing, keyboard
navigation, virtualized rows and schema-option updates remain separate modules
with regression tests. `SchemaConfigModal.tsx` delegates schema editing and
autosave to `schema-config`, retaining field IDs, option colors and defaults.
These internal changes do not alter saved views or portable page metadata.

```mermaid
flowchart LR
    Pages["Markdown records"] --> Schema["Typed schema"]
    Schema --> Derived["Formulas and rollups"]
    Derived --> Filter["Typed filters"]
    Filter --> Sort["Stable sort"]
    Sort --> Group["Grouping"]
    Group --> Projection["Visible fields and layout"]
    Projection --> Table["Table / gallery / board / calendar / timeline"]
```

Typed values must be compared as their declared field type. Text input alone
cannot represent every filter value; date, checkbox, number, relation, select,
and multi-value fields normalize through field-aware operators.

Derived-field evaluation has an explicit order. Formulas that depend on raw
values run before rollups that aggregate relations, and dependent formulas are
resolved without allowing cycles to recurse indefinitely. Backend and frontend
representations must agree on checkbox truthiness, percentages, empty values,
and option identifiers.

Read-time virtual fields use typed graph projections and computation contexts.
Structural edges exclude unresolved and semantic proposal nodes; NetworkX
metrics are narrowed when they enter the shared cache, while degree, hub,
orphan and inverse task-progress values expose stable primitive results. The
canonical frontmatter key remains the registry property name without slugging.

Canonical database behavior is split by responsibility. `tables/rules/` owns
formula, rollup, lookup and automation evaluation; `tables/catalogs/` owns
option normalization, semantic roles and the global status catalog; and the
small modules under `vault/views/` own snapshot syntax, materialization,
filters, sorting and joins. The historical `rule_engine.py`,
`option_catalogs.py` and `view_snapshot.py` imports remain thin compatibility
facades, including the late-bound path and relation-decoration test seams.

The table HTTP boundary consumes those strict collection, lifecycle, schema,
option, view and contained-path contracts directly. It no longer recasts their
results, so each domain module remains the sole owner of its return type while
the flat historical route inventory and OpenAPI document stay unchanged.

The transitional table composition graph now injects concrete option lists,
typed join definitions and a protocol-compatible Markdown rematerializer. The
adapter preserves late-bound legacy decoration while rejecting a non-text
snapshot result instead of allowing it to cross into persistence.

Cross-record changes are serialized per table by
`tables/formula_recalculation.py`. Concurrent requests are coalesced into a
pending pass; every visible row is recomputed, changed Markdown is written, and
the page index and response cache are refreshed only after successful writes.

Saved-view sort criteria are applied in array order with a stable multi-key
comparison. Empty property values always follow populated values in both
ascending and descending directions, matching imported Notion view semantics.
Frontend views and backend Markdown snapshots use the same rule so their
record order cannot drift.

When `VaultDashboard` renders a table tab, it passes the table registry's
enabled functionalities through `VaultViewBody` to `VaultTable`. The table tab,
standalone table, split pane, and embedded view therefore expose the same
configured row actions. Omitting that prop chain hides an action even when the
registry and API correctly report it as enabled.

## Search scope

Table searches default to the current view. The search scope selector can widen
a nonempty query to the entire source table, including records excluded by view
filters or joins, without changing the saved view. Clearing the query restores
the current view's scope and filters. An empty result explains the active scope
and offers an action to search the entire table.

Embedded views use the shared record matcher for both rows and counts. They
reload through the shared vault API when another page is saved or the window
regains focus, keeping the search mounted during refreshes instead of reusing a
separate five-minute table cache.

## Schema evolution and concurrency

Schema revisions protect a client from saving an older field list over a newer
one. Renaming a field updates filters, sorts, formulas, actions, and saved-view
references. Renaming a table detects flat-folder filename collisions before
moving content.

Registries are written atomically and refreshed after batch metadata changes.
Cached snapshots are invalidated when source records or the schema revision
changes.

Per-page view routes validate the registry root, source table, filter field and
page-on-disk identity before mutation. Their read-modify-write cycle shares the
canonical registry lock and refreshes the facade cache after an atomic save;
optional Obsidian section synchronization remains a typed best-effort adapter.
Stable `view_id` takes precedence over headings during upsert so parallel embeds
cannot overwrite each other. Read, upsert and deletion results pass through
dedicated Pydantic models before returning the same legacy dictionaries; the
request schema and frozen OpenAPI document are unchanged.

Bulk field edits, Zotero Extra promotion, and template application share one
typed page-mutation service. Each target is isolated, checks an optional ETag,
refreshes the page index after a write, and reports skips, conflicts, and errors
without aborting the remaining rows.

Page-property editors use field-aware controls. `select` and `status` fields
render as single-value option pickers; status catalogs are strict and do not
expose inline option creation or deletion. The table grid and page-property
panel must preserve the same field type and option semantics.

Status values introduced by action rules are persisted idempotently through the
table domain. Registry failures are logged but never turn the originating rule
into a failed user action.
The pure rule boundary resolves fields by id, current name or alias, evaluates
declared prerequisites without treating absent data as a denial, preserves the
frontmatter key already in use, and seeds missing status options deterministically.
Button rules remain distinct from change-triggered automations.

The Planning HTTP boundary is strictly typed while preserving its frozen
OpenAPI contract. Active-vault resolution fails explicitly when no vault is
selected, and recurrence materialization uses bounded iterator consumption for
RRULE occurrences while preserving stable task identifiers and ETag checks.

## Project planning

Project settings expose the task relation used to identify each project. The scheduler
resolves its stable field ID through the task schema, including current names and aliases.
Reading schedules rebuilds derived data without writing Markdown. Removed or reassigned
tasks leave an empty revised snapshot in their previous project; unchanged snapshots retain
their revision. Unavailable task files prevent publishing an incomplete snapshot.

The allocation and work-log reads accept an optional `project_id`; omitted, they retain
the global Vault report. The project page scopes these reads, query caches and drafts to
the selected project and Vault. Baselines capture project costs. Leveling uses global
resource contention but only proposes assignments owned by the selected project. Explicit
assignment ownership takes precedence; assignments without a project follow their task.
Applying a proposal validates its planning revision and project scope before any save.

The strictly typed `features/planning/` frontend owns the planning page and
its behavior tests behind a public lazy entry. The timeline renderer remains
shared with Vault views. Route ownership does not alter scheduling requests,
baseline creation, work logs, or explicit leveling-proposal approval.

Planning consumes structured task fields and produces an authoritative schedule
rather than duplicating scheduling logic in the UI. The engine normalizes
dependencies, calendars, durations, constraints, resources, deadlines,
progress, and scheduling direction. It then calculates dates, slack, critical
tasks, warnings, and resource allocations.

The deterministic engine now separates fact normalization, one-task forward
scheduling, constraint diagnostics, successor indexing, the backward slack pass,
ALAP placement and payload serialization. This keeps persisted facts immutable
while preserving partial schedules and diagnostics for recoverable graph errors.

The coalesced scheduler keeps Markdown parsing, saving and ETag checks behind a
narrow late-bound Vault port, with typed source records for every candidate
write. It validates plugin-state shape before reading settings and writes only
automatic boundaries whose source ETag is unchanged. Resource rate history and
assignment overrides are narrowed at the planning-store boundary, so allocation
and leveling calculations remain strictly typed without changing persisted
numbers or schedule semantics.

Period durations retain both their numeric value and configured unit (`hours`,
`days`, or `years`). Calendar years are added as calendar-year offsets, which
keeps a start year plus eight years at the corresponding end year, including
negative years. The property editor removes redundant actual-date fields,
recalculates the end whenever the start, duration, or predecessor changes, and
uses a searchable multi-select for predecessors. Legacy `durationDays` values
remain available for compatibility with older records and schedule snapshots.

The frontend renders the result and editing controls. It does not independently
recompute critical-path semantics. Cached schedules are keyed by relevant input
state and live in local data, not the vault source records.

## Failure behavior

- Invalid formulas return a controlled field error rather than aborting the
  table response.
- Broken relations remain visible as unresolved values when possible.
- Missing views trigger a deterministic main-view repair.
- Planning cycles, impossible constraints, or missing calendars produce
  diagnostics and partial results where safe.
- An outdated schema revision returns a conflict and requires reload/merge.

## Verification focus

Test typed filter parity, schema revision conflicts, field and table renames,
formula/rollup ordering, relation synchronization, snapshot sorting, option
catalog actions, scheduling constraints, critical paths, and dashboard E2E
rendering.

## Genograms

The optional [Genograms plugin](genograms.md) adds linked family-network tables,
per-view SVG diagrams and local SVG/PNG/PDF exports through the native view renderer.

## Gallery reading and view settings

Embedded view settings start from the effective configuration already displayed, preserving filters, sorting and appearance while the catalog loads. New and existing embeds autosave valid edits after 600 ms. With an untouched preselected table, Close accepts the default view. Close, the header close button and Escape flush the latest draft. Switching views or source tables also saves pending valid edits first. Returning to a selection in the same dialog restores its saved settings and sharing scope, including a protected view’s page copy. A newly saved view appears under its own name in the picker. An embedded block keeps its page-section ID in its Markdown fence when its linked view, heading or display settings change. The editor adopts older fences by their previous view ID or inline heading. Autosave waits for the registry, page section and Markdown writes. Closing retries the latest draft after a failed write. Customizing a protected main view creates a separate saved view without its main/lock flags, preserving the main view’s canonical ordering. A page view saved as a table tab keeps its name and sort when Gnosi restores a missing main view, including when its name matches a legacy main-view label. Ordinary shared views retain the existing shared/local scope choice. Failed lookups offer retry and cannot save defaults. Gallery cards support full width and content-driven height, with one page scroll. Space enters an expanded group; Left returns to its header and collapses it, while Escape exits record navigation. View-usage scans run through `asyncio.to_thread`, retaining vault context while keeping cloud-backed file reads off the HTTP event loop. Regression coverage includes modal hydration, delayed catalog responses, keyboard focus, and the usage-scan worker.

Every embedded view type offers a saved height policy in General settings: limited (up to 70% of the window, then internal scrolling) or content-sized (the page scrolls). The setting follows the active tab and works with shared registry views and inline sections. Existing views keep their previous behavior; feeds default to content-sized and other types to limited. Full-width gallery cards have no minimum height, so short notes remain compact. Table/list horizontal scrolling and sticky columns remain owned by the table. The height limit is adjustable from 1 to 100% of the window (70% by default) and is retained when switching modes. `heightPercent` is validated on load and save and applied as a viewport-height cap.

Page properties use the registered field type for controls and icons. Checkboxes preserve both boolean states, and numeric zero remains visible. Edits persist numeric and boolean values without converting them to text. Stable field IDs take precedence over legacy names when reading and are saved under the current name. Formula and rollup results use the shared evaluators; derived fields and audit values remain read-only. A page lock or viewer role also disables empty dates, periods and option selectors. Rich text retains line breaks, and Zotero properties offer the same resource-opening action as table cells.

Image properties and image links share `ImageHoverPreview` across page properties, tables, galleries and feeds. The complete image file chip, including its label and open control, activates the same portal preview on hover or keyboard focus; Escape, leaving the trigger or an image error dismisses it. Existing thumbnails, opening, editing and removal actions remain unchanged. `toAssetPreviewUrl(value, true)` permits extensionless sources only for declared image fields and preserves safe legacy Vault asset normalization; ordinary URL fields still require image evidence. Table selection retains its recognized object, array and comma-separated image fallback before trying declared extensionless sources.

The page keeps the field order saved in the table configuration, including keyboard navigation and compact previews. The title field is not duplicated as a local property. Manage Fields lists page-only properties separately, shows their values and can remove them from this page without changing the table schema. Local deletions save immediately, restore their value on failure and preserve pending property edits.

The view dialog always shows its source table. A new view opened without an active table allows selecting one and enables the corresponding fields, filters, sorting and grouping options. Views with a configured table keep that source.

The embedded Add view action offers a new view or an existing view from the same table. Existing views are added as tabs without duplication or configuration changes; already displayed tabs are excluded. The selected tab and membership persist when reopening the page. New views inherit the embedded source table.

Grouping selectors include every registered or discovered field type. Gallery, table/list and Kanban grouping preserve zero and false, split and deduplicate multi-value fields, resolve stable field IDs and page titles, and keep empty values separate. Relations retain distinct IDs while displaying page names; structured values use canonical keys and readable labels. Formulas and rollups use the shared evaluators, and checkbox labels are localized. Kanban dragging is limited to writable string-valued fields so grouping by a number, date or computed result cannot corrupt its type. Embedded tab hints are suppressed while an options menu is open.

Numeric fields now share progress rendering on pages, tables, gallery, Kanban and feed. Field configuration offers a number, progress bar or progress ring. Percent fields and checked-percentage rollups default to a bar; zero is visible and empty values remain empty. The indicator bounds its drawing to 0–100 without changing the stored value, and computed percentages with a percent suffix are supported. The configurable maximum supports both fractional values (0.5 of 1 is 50%) and values already expressed out of 100.

### Table-local status catalogs

Status fields keep their own options unless `config.catalog_ref` explicitly links
them to a shared catalog. Existing links to the global `status` catalog remain
valid. Choosing the field's own catalog in the schema editor copies the shared
options into the field without changing other tables. The editor saves this
scope change before renaming or removing option values. Catalog maintenance,
record editors and action-rule persistence all honor the explicit reference;
local status options are never merged into the global catalog automatically.
Regression coverage: `backend/tests/test_status_catalog_isolation.py` and
`frontend/src/features/vault/schema/schema-config/SchemaConfigOptions.test.tsx`.

Schema saves keep catalog options, references, defaults, groups and plugin bindings in the canonical property `config`. An explicitly empty local status catalog is saved as `options: []`; base statuses initialize missing catalogs only and are not restored after a user removes them. Status values required by enabled translation or publishing features retain their existing seeding behavior.

## Interactive record timeline

The record timeline uses localized calendar boundaries, a resizable sticky title column, collapsible phases and a viewport-sized project overview. Move a task by dragging its bar, resize either boundary, or drag its end connection point onto a successor to create a finish-to-start dependency. The controller writes the configured period or start/end fields through the same metadata callback used by the table, preserves period progress and existing dependencies, and recognizes predecessor relation columns. Scheduling considers all table records, including filtered-out successors, rejects dependency cycles and propagates converging branches against the latest predecessor finish. The dependency and resulting dates are saved together per record; failed batches restore completed writes where possible and report incomplete restoration. Undo restores changed fields during the current view session. Embedded timelines retain their own zoom and navigation controls and own their scroll cap. Keyboard arrows move a focused bar, Shift+arrow adjusts its end, and Escape cancels the current drag.

The timeline footer is outside the vertical row scroller and stays visible while the containing page scrolls. Its persistent horizontal scrollbar synchronizes with the timeline in both directions, including navigation controls and task dragging.

The scale selector supports day, week, month and year views; year view aligns complete calendar years and shows monthly columns. Parent tasks can collapse and restore all nested subtasks.

Click a dependency line, or focus it and press Enter/Delete, to open the shared removal dialog. Confirming removes only that predecessor from the period or relation metadata, keeps dates and other connection details unchanged, updates the shared table and supports undo. Read-only timelines do not expose this action.

## Display titles and exposed filters

Saved views have an optional `displayTitle` independent of the catalog `name`.
Insertion pickers retain the catalog name; embedded headings and tabs use the
short title when present, with existing headings and names as the fallback.
The setting applies to every view type and round-trips through registry views,
inline sections, copying and modal autosave.

The Rename action (including embedded tab double-click) edits only `displayTitle`
and starts from the current visible title. Catalog names remain editable in Configure.
Main views permit this presentation change while retaining their deletion lock.

Each filter rule can opt into `exposed: true`. Its typed value control and an
enable switch appear above embedded views and table panes. Overrides belong to
the mounted view and active page/tab configuration, never to the saved registry.
Reset restores the saved defaults. Nested AND/OR groups and fixed rules remain
intact; disabled groups are removed without turning OR branches into matches.
Whole-table search temporarily disables the controls. Result counts use the same
runtime filters as the body, and saving layout changes preserves the original
filter configuration. Zero, false and period boundaries survive serialization.

Regression coverage includes `exposedFilters.test.ts`, `PageViewModal.test.tsx`,
`DbViewEmbed.test.tsx`, `TablePane.test.tsx` and
`backend/tests/test_exposed_view_configuration.py`.

The General tab of the embedded view dialog provides up/down controls to order pinned tabs, including the anchor view. The anchor stays visible and cannot be unpinned. The dialog lists pinned views in their saved order before available views, and the embed renders the same order. Block preferences are stored per page and anchor view in local browser storage; registry tabs supply defaults only when no block preference exists. Reopening or reloading retains both the chosen order and explicit removals.

Embedded Kanban boards own their height cap and both scroll axes. The horizontal scrollbar stays within the bounded viewport so every column remains accessible; content-height boards grow without a vertical cap.

## Keyboard navigation and spreadsheet cells

Focus a record view and press Enter to enter its records; Escape returns to the view frame. Arrow keys move between records. Canvas-based views expose the current record in a keyboard navigation strip. Editors and dialogs retain their own keyboard handling.

Tables and lists expose numbered rows and lettered, named columns. Arrow keys move between cells; Shift+arrow selects a range. Enter or F2 edits a cell, and Escape cancels editing before leaving the grid. Copy and paste transfer rectangular ranges; a copied single cell can fill selected rows, including nonadjacent rows. Ctrl/Cmd+D or the fill button copies the first selected row down, preserving relative formula references and reporting failed saves.

Text and number cells accept formulas beginning with `=`, such as `=SUM(B1:B3)` or `=[Amount]*2`. The formula bar shows the stored expression while the cell shows its result. References follow the current view's row and column order; named references address fields in the same record. Absolute references such as `$B$1` stay fixed when copied. Arithmetic, comparisons, concatenation and basic aggregate, rounding and conditional functions are supported, with localized aliases. Evaluation is bounded, detects cycles and uses no dynamic code execution. This is a view-local formula subset, not complete Excel workbook compatibility; schema formulas remain independently computed and read-only.

Select a cell range by dragging or Shift-clicking; Ctrl/Cmd-click adds or removes individual cells. Pasting a single value fills every selected writable cell, including nonadjacent cells, without changing the gaps between them. Native paste events also work, and titles use the title update endpoint contract. Changes are grouped into one request per record; a failed record restores its previous displayed values. After committing an inline title with Enter, Cmd/Ctrl+Z is handled by the active table even if the save is still pending. The table consumes that shortcut so another editor cannot also undo it.

Title undo and redo read the current record before writing. A different title stops restoration. Each write supplies `expected_etag` so an intervening edit can still cause a conflict. An active text input keeps its native undo history.

Embedded tables explicitly own a noneditable grid boundary inside the rich-text editor. Cell pointer selection ignores editable ancestors outside that grid, transfers DOM focus into it, and allows Shift+arrows to expand or shrink the cell range before pasting; actual cell editors retain text selection.

Selected table cells use an opaque accent-colored background mixed with the current theme surface and an inset contour on every cell. A thicker contour distinguishes the active cell. The same styling covers sticky title cells, rectangular ranges and disjoint selections in light and dark themes.

Table headers separate actions from sort state. A single click sorts by that field and alternates ascending/descending; a double click selects the entire current-view column, including rows beyond the initially loaded batch, without changing the order. Only the sorted field shows a passive direction arrow. Enter or Space sorts a focused header; Shift+Enter selects its column. Column dragging uses a separate grip. Sorting updates locally before optional serialized saves, remains usable without a save callback, honors later external configuration changes and restores the saved order on failure. System date columns can be selected and copied but remain read-only.

## Subitems across views

With `enableSubitems` enabled for the active view, the add-subitem button appears beside the record title in table, list, board, gallery, feed, calendar and timeline views. Visualizations expose the same action beside the focused record title; genograms also expose it beside the selected person. Embedded and full-page views use the same parent association and defaults. Table/list creation retains the inline name field and expands the parent. Nested descendants are rendered recursively, and matching children remain visible when their parent is filtered out.

Views without an explicit subitem setting inherit the main table view’s setting; an explicit disabled setting remains respected. The plus button stays visible beside the title, including when the row is not hovered.

Task rows support manual sibling order and hierarchy changes. Use the row arrows or Alt+Up/Down to reorder a subtree; Alt+Right makes it a child of the preceding sibling and Alt+Left moves it after its parent. Drag the row handle onto the top, center or bottom of another title cell to place it before, inside or after that task. Metadata stores the sibling order and parent link without changing dates or dependencies. Moves reject descendant targets, include hidden records when planning order, and wait for saved writes. Remove explicit view sorting before moving rows manually. Failed saves report that the move could not be completed; already saved sibling ranks may remain changed.

Embedded record saves retain the latest registry configuration fetched after a view configuration save. Consecutive timeline row moves must not restore stale sorting from the editor context. A newer registry snapshot replaces the retained snapshot; cancelled configuration reads do not mark the save as consumed.

Date fields share one editor with independent single-date/period and optional-time controls. A period can span several days with separate start and finish clocks; its finish may remain pending. Natural duration is inclusive calendar days without clocks, and elapsed hours with clocks. Switching modes keeps the saved interval and clocks; project-planning options remain available. The explicit task migration preserves field IDs, note IDs, bodies, imported offsets, planning extensions, recurrence and view references. It verifies an external compressed backup, detects concurrent edits and retains conflicting values for review. Start, finish, duration, recurrence and scheduling-rule help follow the selected interface language.

## Creation in a page-filtered view

For any source table, an embedded view infers creation metadata from active `equals` rules whose value is `this`. The containing page ID is sent in the corresponding field on the initial create request, so the record still matches after reload. Inline table/list rows, the New menu, template creation and subitems share the same metadata. Nested AND groups combine defaults; OR groups contribute only equalities required by every branch. Disabled exposed rules do not contribute. Record identity and source-table fields are preserved. Page context overrides template values before explicit creation values, and inline defaults are present before evaluating property formulas. Switching the active tab or containing page recomputes the defaults without modifying the saved filter or existing records.

## Column order persistence

Dragging a column grip saves the configured order for main, secondary and embedded table views. Main-view rendering, saving and migration preserve that order instead of rebuilding it from the schema. Registered embedded anchor views save to the registry; legacy sections update their synthetic tab as well as the section. Record reloads fetch the current registry configuration so the columns do not return to an older order. Composite descriptors retain their source table and field metadata. A virtual main view receives a unique saved identity on its first update.

The unified date property follows the date format chosen in Settings for visible scalar dates, period boundaries, constraints, deadlines and recurrence end dates. Editing converts that numeric order back to canonical stored dates. The same preference applies to period summaries and the table formula bar. Invalid nonempty edits retain the saved value; explicitly clearing a field remains available. Historical and extended years use canonical numeric dates to keep editing lossless.

The retained embedded-view registry is scoped to the active Vault, containing page and view. Configuration changes trigger a fresh read; failed reads retry on a later reload. Renaming, deleting or duplicating a view publishes the refreshed registry to the same cache, so later record saves preserve the current tabs and settings. Unrelated editor context updates do not restore an older snapshot.

Table and list rows keep Open and Delete compact, with table-specific actions in the options menu. An opened record uses the same action catalogue, connector availability, field requirements and processing state as its row. Interrupted processing resumes without forcing a completed resource; translation refresh retains returned record IDs and retries pending reads. Menus support keyboard focus, Escape and outside clicks, and stay within the viewport.

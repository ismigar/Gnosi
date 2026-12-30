---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/domains/vault/citations/apple_books_api.py
  - backend/domains/vault/citations/apple_reading.py
  - backend/services/resource_kind.py
  - backend/tests/test_apple_books.py
  - backend/services/podcast_brief_review.py
  - backend/services/podcast_automatic.py
  - backend/services/podcast_brief_edits.py
  - backend/agent/behavior/operations/podcast/revision-contract.md
  - backend/agent/behavior/operations/podcast/brief-review-contract.md
  - backend/agent/behavior/operations/podcast/assignment-contract.md
  - backend/services/podcast_outline.py
  - backend/services/podcast_policy.py
  - backend/domains/configuration/source_sections_schema.py
  - frontend/src/features/vault/properties/sourceSectionRelations.ts
  - backend/domains/llm_wiki
  - backend/services/llm_wiki.py
  - backend/services/reading_queue.py
  - backend/services/reading_replacement.py
  - frontend/src/features/literature/records/process-resource
  - backend/services/llm_wiki_reading_runtime.py
  - frontend/src/shared/notifications/resourceProcessingError.ts
  - frontend/src/features/vault/properties/FileAttachmentField.tsx
  - backend/domains/reader
  - backend/domains/literature
  - backend/domains/literature/review_logic.py
  - backend/domains/literature/connectors
  - backend/api/reader.py
  - backend/models/reader.py
  - backend/models/pdf_annotation.py
  - backend/api/vault_routes.py
  - backend/domains/vault/citations/exporting.py
  - backend/domains/vault/citations/normalizers
  - backend/domains/vault/citations/cover_metadata.py
  - backend/domains/vault/citations/metadata_lookup.py
  - frontend/src/features/vault/dashboard/useSources.ts
  - frontend/src/shared/resources/pdfCover.ts
  - backend/api/literature_routes.py
  - backend/services/literature_models.py
  - backend/services/academic_connectors.py
  - backend/services/lookup_normalizers.py
  - backend/services/literature_service.py
  - backend/services/literature_review_service.py
  - backend/services/literature_import_service.py
  - backend/services/literature_ai_service.py
  - backend/services/references_io.py
  - backend/services/import_dedup.py
  - backend/services/audio_summarizer.py
  - backend/services/podcast_feedback.py
  - backend/services/podcast_briefing.py
  - backend/services/podcast_feedback_repair.py
  - backend/agent/behavior/operations/podcast/feedback-contract.md
  - frontend/src/features/reader
  - frontend/src/features/literature
  - frontend/src/features/literature/settings/ResourcesPluginConfig.tsx
  - frontend/src/features/reader/zotero/ZoteroReaderTab.ts
tests:
  - backend/tests/test_reading_safe_retirement.py
  - backend/tests/test_reading_publication_identity.py
  - backend/tests/test_reading_queue.py
  - frontend/src/features/literature/records/ProcessResourceBudget.test.tsx
  - frontend/src/features/literature/records/ProcessResourceWarnings.test.tsx
  - backend/tests/test_podcast_brief_edits.py
  - backend/tests/test_podcast_bounded_rewrites.py
  - backend/tests/test_podcast_synthesis_context.py
  - backend/tests/test_podcast_preparation.py
  - backend/tests/test_podcast_feedback.py
  - backend/tests/test_podcast_feedback_repair.py
  - backend/tests/test_podcast_feedback_repair_transport.py
  - backend/tests/test_reader_source_registry.py
  - backend/tests/test_reader_source_routes.py
  - backend/tests/test_feed_ingester_savepoint.py
  - backend/tests/test_mail_ingester_savepoint.py
  - backend/tests/test_pdf_extraction_cache.py
  - backend/tests/test_llm_wiki_source_sections.py
  - frontend/src/features/vault/properties/sourceSectionRelations.test.ts
  - backend/tests/test_llm_wiki_recovery.py
  - backend/tests/test_llm_wiki_contextual_reading.py
  - backend/tests/test_llm_wiki_reading_runtime.py
  - frontend/src/shared/notifications/resourceProcessingError.test.ts
  - backend/tests/test_reference_covers.py
  - frontend/src/features/vault/dashboard/useSources.test.tsx
  - frontend/src/shared/resources/pdfCover.test.ts
  - frontend/src/features/vault/properties/FileAttachmentField.test.tsx
  - backend/tests/test_reader_analysis_domain.py
  - backend/tests/test_pr6_domain_facades.py
  - backend/tests/test_vault_export_domain_contract.py
  - backend/tests/test_citation_key_and_pubmed.py
  - backend/tests/test_references_io.py
  - backend/tests/test_import_dedup.py
  - backend/tests/test_llm_wiki_pdf_annotations.py
  - backend/tests/test_e2e_import_references_item_type.py
  - backend/tests/test_literature_models.py
  - backend/tests/test_academic_connectors.py
  - backend/tests/test_academic_connectors_domain_contract.py
  - backend/tests/test_lookup_normalizers.py
  - backend/tests/test_html_meta_attr_order.py
  - backend/tests/test_literature_service.py
  - backend/tests/test_literature_import_service.py
  - backend/tests/test_literature_review_service.py
  - frontend/src/features/reader/ReaderDashboard.test.tsx
  - frontend/src/features/reader/page/ReaderArticleContent.test.tsx
  - frontend/src/features/reader/page/ReaderResourceButton.test.tsx
  - frontend/src/features/reader/public-entry.test.ts
  - frontend/src/features/literature/LiteraturePage.test.tsx
  - frontend/src/features/literature/public-entry.test.ts
  - frontend/src/features/literature/settings/ResourcesPluginConfig.test.tsx
---

# Reader, references, and citations

The strictly typed `features/reader/` and `features/literature/` frontend
domains own their respective pages, local components, state, and tests.
Each exposes a public lazy entry, keeping feed reading and bibliographic
search independently loaded. Literature styles retain their existing cascade
order under the feature. Shared request adapters, Zotero integration, provider
configuration and citation rendering are not duplicated into these domains.

The bibliographic search header places the profile action beside Search and Reviews. It opens the editor for the assistant assigned to the literature operation in the settings dialog. Closing the dialog returns focus to the action and preserves the current search. The action refreshes when the configuration is saved.

Reader routing, storage, analysis, and source access now live in
`backend/domains/reader/`; literature repositories, search, synchronization and
storage live in `backend/domains/literature/`. Existing API and service modules
remain compatibility facades with unchanged public contracts.

Vault-dependent Reader analysis, result access, resume, cancellation, article
backfill and podcast generation all pass through one active-Vault guard. Missing
context returns a recoverable service-unavailable response before creating a
job or thread; valid Vault paths and all existing route payloads remain stable.
Podcast generation consumes the canonical typed database-session generator
directly and closes it in the existing `finally` boundary; no cast or duplicate
session factory sits between Reader orchestration and persistence.

Literature HTTP routes, canonical models, and systematic-review services are
strictly typed. PRISMA counting, screening transitions, open-access evidence,
and CSV/JSON/Markdown/SVG exports live in the pure `review_logic.py` domain;
the historical service functions remain compatibility facades.

## Automatic covers and resource templates

Creating a resource from a source loads the target table's templates before
matching the detected Zotero item type, including translated type labels. The
matching template supplies content and defaults; imported metadata takes
precedence, while an existing template cover is preserved. An unmatched type
uses the table default template. New records never inherit template flags.

ISBN lookups try Open Library, the Biblioteca Nacional de España (BNE), then
Google Books. BNE requires no key. For Google Books, set the optional backend
process variable `GOOGLE_BOOKS_API_KEY` to use your own project quota. Open
Library and Google Books can supply edition covers. DOI and other
web lookups use the publisher's declared image through the existing public-URL
fetch boundary. Covers are optional: missing images never discard reference
metadata. If an uploaded PDF has no proposed or template cover, the browser
renders its first page to a bounded JPEG and uploads it to Assets/Covers before
creating the resource. The original PDF remains attached. Rendering or cover
upload failures do not block creation. Online covers remain external URLs;
PDF-generated covers are local assets. Metadata enrichment previews proposed
covers and does not preselect replacement of an existing cover.

A single progress notification remains visible after the lookup dialog closes. It
reports preparation, PDF upload, cover generation, saving, and opening as each
stage starts. The same notification becomes a success only after the record has
opened, or an error if creation fails. Identifier imports use the applicable
stages without showing file or cover progress.

PDF imports validate ISBN-10 and ISBN-13 from the first five pages of extracted
text and use the shared ISBN lookup described above. When no DOI, arXiv ID or
ISBN is detected, the importer searches Open Library editions using the PDF title
and author. The filename supplies the title when PDF metadata lacks one. A single
edition is applied automatically when a complete result confirms both title and
author. Otherwise the user can choose an edition or retain the PDF metadata.

Source metadata and template defaults use existing destination columns. Current
names and registered aliases take precedence over unambiguous bibliographic
equivalences. Fields without a destination are omitted.

## Complete bibliographic metadata

New reference tables use the structured `Autoria` field. Source imports and
identifier enrichment resolve the provider's author to the destination author
field. Manual enrichment keeps other available suggestions selectable, including
fields outside the table schema. Reference imports normalize structured authors
before resolving field aliases, so a corporate name stays intact through import
and citation. Existing references can still be read from legacy author fields.

Resources creator columns (`Autoría`, `Editors`, `Traductors`, and the other CSL roles) all use the existing `autoria` field editor. The `citation_role` property configuration and internal `_citation_roles` metadata keep roles distinct across renamed fields. Schema completion is additive and idempotent.

The pinned Zotero schema generates `reference_catalog.py` and `referenceCatalog.ts` through `pipeline/skills/zotero_schema/scripts/build_reference_catalog.py`. Both CSL mappers consume the same scalar/date catalog; dates retain year, month and day precision, and old `Zotero Extras` values remain usable. Academic-work ingestion retains supplemental bibliographic metadata through deduplication and import.

BibTeX and RIS expose supported fields and role tags. Their `gnosimetadata` field and `GN` tag carry a bibliographic-only extension for exact surname boundaries, corporate names, unsupported fields and item types. Gnosi restores it on reimport, while externally edited standard fields take precedence. Other tools may discard this extension, so their round trips cannot guarantee recovery of fields absent from the standard format. Local page paths and unrelated personal properties are excluded.

## Responsibility

This domain combines feed/newsletter reading with a Zotero-compatible reference
manager, CSL citation rendering, identifier and web import, PDF/EPUB reading,
and annotations that can become citable evidence.

## Reference ingestion

Crossref, Open Library, arXiv, PubMed and HTML metadata have separate typed
normalizers under `backend/domains/vault/citations/normalizers/`. They preserve
canonical Zotero payloads and pure-function behavior, while
`backend/services/lookup_normalizers.py` remains the import-compatible facade.

References enter through DOI, ISBN, arXiv, PMID, BibTeX, RIS, files, or web URLs.
Identifier resolvers and Zotero translation-server produce provider-specific
metadata. Normalizers map it to the configured reference schema, generate a
stable citation key, deduplicate candidates, and write a Vault record.

`backend/services/references_io.py` is the typed, deterministic BibTeX/RIS
boundary. Small parser, normalization, field-mapping, and serialization helpers
preserve field order, escaping, item-type resolution, and the public import/export
contract without hidden persistence or network access.
The pure import deduplicator uses explicit metadata and identifier-index shapes;
its priority remains citation key, DOI, ISBN and normalized title, and an entry
created earlier in the same import is added idempotently to those same indexes.
CSL catalog entries and the declarative Zotero-to-Recursos mapper expose explicit
serializable contracts while retaining arbitrary provider extras at the external
JSON boundary. Managed Brain citation highlights use SQLAlchemy's typed mapping;
the only untyped exception is localized to the optional `pypdfium2` adapter,
which does not publish a `py.typed` marker.

The read-only lookup orchestration lives in the citations domain, preserves the
DOI → arXiv → PMID → ISBN → URL priority, and routes user URLs through the
SSRF-hardened downloader before suggesting any field.
The designated Resources table is read from one canonical configuration; only
legacy vaults that have never been configured may auto-adopt the first table
with a Citation Key, under the same lock used by Settings.

Translation-server is an optional sidecar. Native operation may run without it;
identifier-specific resolvers and existing references continue to work. Web
translation failures return actionable errors rather than an empty successful
record.

`citations/pdf_fallback.py` derives a citable record from embedded PDF metadata
when identifier resolution fails. `citations/web_capture.py` owns Zotero result
selection and mapping, while `platform/translation_server.py` owns HTTP transport.

## Federated academic discovery

The built-in Resources plugin owns repository configuration while
`/api/vault/reference-table` remains the single source of truth for the target
Resources table. `/literature` runs each selected connector independently and
streams partial results; a quota or provider failure is attached to that source
without discarding healthy results.

`backend/domains/literature/connectors/` owns bounded HTTPS transport, request
auditing, canonical normalization, OAI-PMH/custom JSON support, citation graph
lookups, and provider-family adapters. `backend/services/academic_connectors.py`
is a compatibility facade only. Its typed runtime port resolves facade
collaborators at call time so existing tests and integrations can still replace
network, validation, parser, and dispatch seams without duplicating mutable
state.

The Dimensions adapter treats `dimensions_api_key` as an API key. Each search
first posts `{ "key": "..." }` to `https://app.dimensions.ai/api/auth`, validates
the returned token, then posts the UTF-8 DSL query to `/api/dsl/v2` with
`Authorization: JWT <token>`. Tokens are obtained per search and are not persisted.
An enabled Dimensions API subscription is still required.

The shared POST transport keeps HTTPS validation, timeouts, response-size limits,
and safe credential/rate-limit errors. It rejects redirects rather than forwarding
the key or token. Request audits record the actual HTTP method and never include
request bodies or authorization headers. Missing or malformed authentication
tokens and provider query errors are reported as connector failures.
`backend/tests/test_dimensions_connector.py` verifies this exchange and its failure
paths with mocked HTTP responses; live access requires an enabled API key.

`AcademicWork` is the canonical connector contract. Deterministic unions use,
in order, normalized DOI, PMID or PMCID, versionless arXiv identifier, ISBN-13,
and normalized title plus year plus first-author surname. A fuzzy title match is
only a warning. Merged works retain every source occurrence, open location,
provider-specific citation count, field provenance, and conflicting variant.

Preview is read-only and links to a direct PDF when the provider reports an
open location. Adding an individual search result to Resources requests only the
PDF URL recorded for that saved result, validates public HTTPS destinations with
DNS-pinned TLS, and enforces a size limit and PDF signature. It applies the
configured file name and storage and preserves existing attachments. When no
direct PDF can be downloaded, the reference can still be saved by itself.
Import maps the merged work through the shared Zotero-compatible Resources
mapper and repeats identity matching
inside an atomic lock. When a matching Resources record exists, the API returns
that record instead of creating a duplicate.

The import adapter narrows all provider-owned nested objects—publication,
identifiers, dates, open-access locations and Zotero extras—through one mapping
boundary before conversion. Creator payloads remain intentionally heterogeneous
only at the Zotero seam; deterministic work keys, citation-key injection,
notebook membership and duplicate reuse keep their existing behavior.

Async literature routes and background search orchestration (`create_search` via
`start_search_async`, `_execute_search`, `_execute_source`, `stream_search_events`,
`discover_review_citations`, `manual_capture`, and `run_ai_operation`) offload
synchronous Vault metadata reads, credential lookups, and search-state writes via
`asyncio.to_thread(...)` while keeping task scheduling on the ASGI event loop. This
ensures cloud-backed Vault files (such as OneDrive FileProvider mounts) can request
and await local materialization instead of failing immediately with `MetadataUnavailable`
on the event loop.

## Literature reviews

Systematic review state is stored in four idempotently managed Vault tables:
`Literature Reviews`, `Literature Activities`, `Literature Candidates`, and
append-only `Literature Decisions`. Search strategies, exact provider queries,
partial errors, AI operations, screening decisions, and exports therefore
remain auditable and synchronized with the principal vault.

Single-reviewer and dual-blind screening share the same phase model. In blind
mode, one reviewer's decision is hidden until both reviewers submit; conflicts
move to explicit consensus. AI may propose editable queries, rerank, screen, or
synthesize retrieved metadata, but cannot exclude a candidate or claim evidence
beyond the title, abstract, or full text actually supplied.
Both the token-overlap fallback and optional local-embedding reranker use one
typed ranking record shape, preserving score and original-rank ordering across
the two implementations.

OAI indexes and temporary search state are reconstructible and live below
`LOCAL_DATA`; protocols, histories, candidates, decisions, and audit artifacts
remain in the principal vault. Repository credentials use the native Keychain
or deployment environment and are never written to the vault or plugin state.
Filtered OAI rows retain the connector's canonical typed work list without a
post-hoc cast. Optional PDF OCR and EPUB parsing keep their only typing
exceptions on the exact `pypdfium2` and `ebooklib` imports, whose packages do
not publish `py.typed`; dynamic objects do not escape the document adapter.

## Citation path

```mermaid
flowchart LR
    Record["Reference page"] --> CSL["CSL item normalization"]
    CSL --> Citeproc["citeproc engine + selected style"]
    Citeproc --> Text["In-text citation"]
    Citeproc --> Bibliography["Bibliography"]
    Annotation["PDF annotation"] --> Evidence["Persistent quote/evidence"]
    Evidence --> Record
```

CSL values are derived from reference front matter using explicit field
mappings. Name lists, dates, item types, escaped BibTeX/LaTeX, and Zotero
`extra` metadata require normalization. The pinned schema protects compatible
item types and fields from upstream drift.

`backend/domains/vault/citations/exporting.py` owns Markdown cleanup, citation
subset resolution, bibliography-marker replacement, Pandoc invocation and
download packaging for Vault exports. The compatibility route retains its
public signature and injects late-bound filesystem, CSL and process ports.

## Reader and annotations

The bundled Zotero reader displays PDF and EPUB content. Gnosi owns the bridge
that locates files, serves safe byte ranges, receives annotations, and links
selected evidence back to Vault records. Annotation rows include source URI,
page, type, geometry, text, comment, tags, stable managed key, and timestamps.

File endpoints validate containment and handle cloud hydration. Persistent
annotation identifiers prevent a generated quote from duplicating every time a
document is reopened.

Resource processing retains complete citations in reading notes and selects a
sparse subset for PDF highlighting. A local relevance heuristic compares each
whole quotation with its note's title and body, preferring direct primary
evidence. Highlights cover at most 15% of a page's text, with at most two
nonoverlapping quotations from distinct source passages. These are ceilings,
not quotas; unsuitable or long quotations stay in the notes without a highlight.
Full citation geometry is validated independently of this display selection.
Synchronizing again removes only obsolete highlights managed by that resource;
manual annotations and other resources' annotations remain intact.

File properties open PDF and EPUB attachments in the internal reader through
the shared file-opening action. Vault-relative paths are converted to served
asset URLs; local links and external document URLs use the same reader route.
If no dashboard handles the open event, navigation falls back to the reader
page. Opening an attachment never changes the stored property value. Reader
assets must be built with the existing runtime script and remain untracked.

## Feeds and newsletters

Reader models store sources, articles, read state, extracted full content, and a
newsletter account. Feed ingestion uses transaction savepoints so one malformed
entry cannot roll back the whole batch. Excerpts and full-text extraction are
separate; truncation at ingest must not permanently discard recoverable source
content.

Subscriptions are authoritative in `<Vault>/.gnosi/reader_sources.json` (version 1).
The local SQLite source rows are a projection, keyed by feed URL. First access
migrates existing database sources when the registry is absent; subsequent
access restores a fresh local database after moving the Vault or changing the
application data directory. Source IDs remain local and existing article links
are preserved. Articles, read state, newsletter account credentials and bodies
remain in local SQLite; moving the Vault does not migrate those records.

Creating/deleting a source, OPML import and newsletter sender creation publish
the registry atomically before committing the local projection. A local process
lock serializes changes; the registry is read again inside the lock. An empty
source list is authoritative, so deleted sources cannot be resurrected by an old
local database. Invalid, unsupported or unavailable cloud metadata fails closed
with a retryable error instead of replacing it with an empty list. URLs with
embedded user/password credentials must be cleaned before registry migration.
Cloud synchronization still uses the provider's normal file-conflict handling;
this local lock does not coordinate simultaneous writes on different devices.

## Reader navigation and Resources capture

The article list keeps read and unread articles visible. Arrow Up and Arrow
Down move focus between articles and scroll the focused row into view. After
focus remains on a row for 500 ms, Reader opens that article and marks it read.
Moving focus, switching sources or leaving the list cancels the pending opening;
clicking opens immediately. Read-state updates preserve the selected article and
list position. Article bodies load on demand, and a late response for a previous
selection cannot replace the current body.

The manual mark-read action is replaced by Add to Resources when the Resources
plugin is enabled. The action waits for the complete article body and checks
`/api/vault/reference-table`; an unconfigured destination produces an actionable
error without creating a record. Saving calls `/api/vault/literature/imports`
with the title, publication date, source name, original URL and body text. The
existing importer resolves the designated table and handles persistence; Reader
does not introduce a second table setting or a separate record-writing path.

News uses `newspaper-article`, mapped to Zotero's `newspaperArticle`. When no
stronger bibliographic identifier is available, news deduplication uses the
original HTTP(S) URL without its fragment before considering title, year and
author. The stored work key lets repeated imports reuse the existing resource
even if the article appears under a different local Reader ID. The save button
blocks overlapping submissions, reports success and permits retry after failure.

## Invariants

- Citation keys remain stable unless the user explicitly changes identity data.
- Import is deduplicated by authoritative identifiers and normalized metadata.
- A federated source failure cannot invalidate results already returned by other sources.
- Fuzzy similarity never merges academic works automatically.
- Citation metrics remain separate by provider and are never added together.
- AI suggestions never become final screening decisions without a human action.
- Reader file paths cannot escape allowed roots.
- An annotation's document identity and page geometry survive restarts.
- Vendored reader internals are treated as upstream code; local integration
  modifications are explicit and reproducible.
- Passwords from legacy newsletter configuration are treated as secrets even
  when an old model still exposes a compatibility field.

## Verification focus

Run citation-key, PubMed, item-type, CSL-style, BibTeX escaping, reference I/O,
annotation, path-containment, import deduplication, and feed savepoint tests.
Add connector normalization, OAI token and tombstone, SSRF/XML, partial-error,
review-blinding, concurrent import, and PRISMA count tests. Browser validation
must open an actual fixture document and exercise a citation or annotation
round trip, then run one progressive literature search, inspect provenance, and
import a deduplicated result.

## Full-source processing and timeouts

Source processing retains the selected model's context capacity and sends complete
sources when they fit. The context limit and the execution timeout are independent.
Requests above 96,000 UTF-8 bytes receive up to 900 seconds per attempt, with a
1,920-second overall retry budget; smaller phases retain the 240-second request and
360-second overall budgets. The existing five-attempt and 120-second backoff limits
still apply. This threshold changes waiting time only, never truncation or chunking.

Provider timeouts persist a nonempty, actionable message, localized in the modal
and background notifications. Directed reading copies saved plans to the new job
before contacting the provider, so repeated failed resumes retain earlier progress.
Structured calls enforce the same model context limit as ordinary reading calls.

## PDF reader runtime assets

The reader build installs the upstream lockfile with `npm ci`, preserves the caller’s Node heap limit and compiles only the web PDF engine and webpack configuration consumed by Gnosi. Zotero, development and mobile variants are not built in parallel. CI transfers the resulting reader assets to native smoke tests under the exact candidate SHA; a missing artifact remains a validation failure.

The embedded PDF reader requires its complete generated Zotero runtime in `frontend/public/zotero-reader`. Run `bash scripts/runtime/build-zotero-reader.sh` before building a fresh checkout. Vite checks the source assets before compiling and the output after writing, including the PDF engine, worker, viewer and fallback locale. Desktop packaging uses the same validator. Frontend-only installations must copy this directory as well as the application chunks; a missing host otherwise times out before the document is opened. Both frontend CI and release jobs prepare these assets.

Citation evidence with an empty source URL falls back to the resource attachment. Local attachment and active-vault HTTP routes share the same reader tab and annotation identity. The reader loads existing highlights from both URI forms, deduplicates them by database identifier, and saves new annotations under the canonical attachment URI. Generated and manual annotations remain available without reprocessing the source; documents from other vaults and external URLs retain separate identities.

## Generated note field assignments

Each source selects `assignment_field_ids` independently from `index_field_ids`. An absent assignment list preserves legacy index-based behavior; an explicit empty list disables assignments. Rules support `ai`, `source`, `fixed` and `empty`. Only editable destination fields can be assigned. AI values follow typed schemas and categorical values must belong to existing options. Source and fixed assignments preserve zero and false; empty rules clear the value during reprocessing, while removing a rule preserves existing metadata.

The shared `backend/domains/llm_wiki/options.py` resolver reads `config.catalog_ref` from the active vault before inline options, so settings and processing use the same categorical values. An empty legacy `agent_id` selects the principal agent. The settings editor waits for complete source and fixed-value rules before saving. Regression coverage includes `backend/tests/test_llm_wiki_field_assignments.py` and `backend/tests/test_llm_wiki_processing_domain_contract.py`.

## Source sections and paratext

Source processing excludes covers, publication metadata, opening epigraphs and
forewords, prologues or prefaces from reading notes unless the user explicitly
requests them. Coverage still records these passages and they remain context.

The Brain keeps numeric `Position` and adds a single `Section` relation to a
managed source-sections table. Native headings retain their hierarchy, original
labels and distinct identities even without numbering or with repeated titles.
Each section belongs to one source and input document; selectors reject sections
from other sources. Equality filters match one section; inclusion filters also
match its descendants. Pages and timestamps stay citation locators. Audio and
video use native chapter metadata when available; no chapters are invented.

Schema updates preserve existing notes and do not launch processing. Explicit
reprocessing assigns sections and marks removed sections stale while retaining
historic relations. The application derives assignments from verified source
segments, including when it resumes a reviewed checkpoint.


### Stable PDF evidence and citation lookup

PDF extraction is cached locally using the complete file-byte SHA-256, extractor
version and a checksum of the ordered text and locators. Estimate and processing
share this extraction, so repeating OCR cannot invalidate saved reading work for
an unchanged PDF. Concurrent cache misses share one extraction. Changed bytes,
corrupt entries, failed OCR and files modified during extraction cannot reuse or
publish the cache. Missing OCR on image pages is an explicit extraction failure;
blank pages remain allowed. Native rendering resources close even after failure.
This cache preserves evidence, not a certificate of OCR accuracy.

If an image page has no embedded text and OCR succeeds but returns no text, extraction continues only when the rendered interior is entirely white. At 144 dpi the check ignores a border of up to eight pixels (1.4 mm) on each side to tolerate scanner shadows. Marks confined to this border can be missed. Subsequent pages keep their original numbers.

Citation geometry caches its native-character text index once per page and per
synchronization. Indexes never survive a synchronization or cross attachments.
Full-span, exact-letter and ambiguity checks remain unchanged; only repeated
native character scans are eliminated.

Review workers share a process-wide lock for PDFium. Page rendering, citation lookup, crops and OCR image preparation use the same lock through native resource cleanup. Tesseract and model calls run outside the lock.

Partial publication preserves existing generated highlights and adds highlights from validated notes only on PDF pages without a generated highlight for that resource. When processing finishes, open readers reload their annotations on `resource-annotations-updated` without navigating away from the current page.

When PDFium returns an unknown U+FFFE glyph, a second PDF decoder can restore
it only if the complete normalized page has the same length and every other
character agrees. Values never come from the requested quote; any other mismatch
rejects reconciliation. The original native geometry indices are preserved.

Newsletter mailbox inputs also accept `newsletter://address@example.test` and
store the canonical `mailto:address@example.test`, including OPML and registry
imports. Alias/canonical duplicates are rejected; passwords, encoded delimiters,
controls, paths and query parameters are not accepted in the alias. Existing
article links survive normalization. Existing RSS and mailto inputs keep their
semantics; this alias does not configure a mailbox account or credentials.

### Whole-day podcast coverage and unreadable articles

The default review mode is `brief`: it reviews the narration against source briefs and themes, allows at most one corrective rewrite and, if rewritten, reviews the final narration again before generating speech. The narration must pass review. The exhaustive original-fragment audits and up to three complete writing/review rounds below apply to explicit `full` mode. Shared source selection, word-budget and publication safeguards apply to both modes; the editable preferences section below describes the default path.

The daily podcast freezes all articles published within the preceding 24 hours,
including articles already read and excluding future-dated entries. Retries keep
the original selection, period, language and filename under the private parent
job, including older snapshots without behavior resources.

Generation normalizes the complete article body, then tries its feed summary.
Articles with neither are omitted before synthesis. The status exposes
`skipped_articles` with IDs and titles; the Reader shows a localized omission
notice. If every article is unreadable, `podcast_no_readable_articles` preserves
the previous MP3. Omission reports are scoped to the job and its frozen inputs.

`podcast_briefing.py` splits complete originals into bounded parts and extraction
batches of at most eight. Each part is at most 10,000 counted tokens and must
produce a nonempty brief with an exact original quote, a summary of at most 400
characters and a quote of at most 160 characters. Missing, extra or incorrectly
quoted entries fail before checkpointing. Versioned private checkpoints do not
depend on optional model conversation memory.

`podcast_outline.py` classifies all summary-aware cards together when the request
fits the 80,000-token/application-context bound, producing up to 32 editorial
groups. Larger collections use bounded hierarchical routing with at most 48
cards and a 40,000-token/context bound per planning call. Required assignment
fields cover every opaque card handle. The server expands source memberships,
validates exact nonduplicated partitions and retains every child subject.

The automatic writer produces one natural narration. Initial requests retain every original source summary when the complete request fits the selected model’s resolved context budget. Otherwise they may use thematic digests with application-owned source membership; corrective requests retain the original evidence. Every substantive source development requires an explicit coverage decision. A secondary detail can be grouped with an already covered development, but an independent minority subject cannot disappear through grouping.

Word counts guide composition rather than impose an exact quota. The default duration tolerance is 20%: a ten-minute target allows approximately eight to twelve minutes. Actual audio duration must be measured separately; a script word estimate does not establish MP3 duration.

When an initial narration misses the duration guidance, the remaining writing call receives the rejected draft, the word target and the prepared evidence. Episodes whose maximum word count is below 4,096 use one bounded array of spoken words for the complete narration. Provider and local validation reject joined prose, transport markers and word items longer than 128 characters. The server anchors the replacement to the complete original episode, restores every returned word and performs the same semantic review before speech. Paragraph boundaries are flexible and there are no per-topic caps. Larger episodes retain complete original-or-compressed passage selection. Context-limited calls recompose from the same evidence and target. The automatic scheduler reports the saved filename, an empty source window, or a failure separately. Native OpenAI and DeepInfra output schemas omit the unsupported uniqueness keyword before transport. The complete schema enforces uniqueness during local validation. The OpenAI transport also omits literal enums containing double quotes or backslashes. Their complete choices remain in the operation envelope and local validation.

A reviewed automatic draft is corrected with source-bound local edits, including when many omissions are found. Every edit must anchor to exact original text and the immutable draft hash, account for the required findings, and preserve prose outside its edit range. If the grounded correction cannot fit the existing context, generation fails explicitly instead of replacing the entire episode. The corrected narration receives a final semantic review before speech. Brief mode permits two semantic reviews and one correction; approval is bound to the current review-policy revision. Brief review checks supplied summaries and does not certify every qualification in every original article. Full source review through `podcast_review.py` retains its separate evidence checks. The `podcast-coverage-report` records the effective review mode and final validation.

Resuming a podcast preserves the frozen article selection and instructions while refreshing the explicitly configured model, upstream route and reasoning choice. Prepared briefs are reusable only when their complete source fingerprint matches; older preparation must match the exact frozen originals and literal quotes. Completed podcasts with an obsolete approval policy can be revalidated through the normal resume path; other completed operations keep their existing protection.

Model selection must consider the actual upstream, reasoning setting, useful output capacity, context and deadline together. Validate the chosen combination on a representative day, including final content review, measured MP3 duration and native playback. Changing providers does not select a different editorial algorithm. Compatibility adapters may simplify the wire schema for a pinned endpoint or use JSON-object transport, but the original complete schema remains validated locally. A successful resumed test with cached preparation is not a benchmark for a cold full-day run. No route fallback or extra model call is implied by changing the agent configuration.


### Bounded internal correction guidance

When confirmed findings alone exceed the existing writer context budget,
bounded digest operations produce one schema-required correction guide per
finding. The writer receives a compact columnar transport with every original
finding ID, kind and source scope; complete grounded findings and confirmations
remain in their existing checkpoints. This does not approve findings or
narration. The unchanged original-source fidelity, coverage and whole-episode
reviews still gate publication of the complete rewritten episode. No context,
word, call, deadline or semantic-pass limit is increased.

Internal correction guides use a schema-constrained printable ASCII alphabet
without double quotation marks, backslashes or control characters. The dynamic
character limit therefore equals the guide's doubly serialized UTF-8 byte
limit, at most 160 bytes; the backend also checks the actual encoded size.
Invalid output uses the existing bounded validation repair and cannot reach the
writer unchecked. Original sources, complete confirmed findings and the final
Catalan narration retain their Unicode text. The transport restriction neither
changes source membership nor approves the final episode; its complete semantic
reviews and word budget remain required before speech or publication.

The provider schema uses a portable end anchor rather than lookaround, which
Xiaomi rejects as an invalid request. The backend independently requires every
character to be printable ASCII and excludes quotes, backslashes and line
breaks, including a trailing newline accepted by some regex validators. The
closed schema, exact finding membership and actual byte limit remain enforced.

Internal guidance repair inspects every returned guide, rather than only the
first schema diagnostic. Its remaining existing model call receives exactly
all invalid finding IDs, their original confirmed findings, actual character
and serialized-byte counts, and an advisory target below the unchanged hard
limit. The patch cannot add a key or rewrite a valid guide. The application
restores the complete map and repeats the original schema, alphabet and byte
checks before checkpointing. Oversized rejected internal drafts may be omitted
from the repair request; original findings and measured counts remain, and the
request must still fit the existing 40,000-token/context bound. The original
call allowance, shared deadline and final semantic reviews remain unchanged.

A rejected guide containing invalid Unicode has no valid UTF-8 byte count. Its
internal text is excluded from the repair payload and the count is explicitly
unavailable; its original confirmed finding and character count remain. The
replacement still must pass the same printable ASCII and byte constraints.

The provider regex also encodes the same dynamic byte ceiling with a bounded quantifier. This keeps the limit explicit for endpoints that do not reliably enforce the separate `maxLength` field. The schema limit, local ASCII/byte validation and complete semantic reviews remain unchanged.

Length repairs transport the same complete ordered word stream as a single `token_text` string instead of one JSON array item per word. The provider schema checks the string and complete flag map without a global word-count regex; the server enforces the unchanged exact spoken-word interval before semantic review or speech. Out-of-range replies receive the existing bounded automatic correction with measured counts and the exact rejected model object. Every ordered structural marker, explicit exclusion and qualification remains checked, with legacy array decoding retained. No prose is clipped or manually substituted, and all original-source fidelity, coverage and whole-episode reviews, context, call and deadline limits remain unchanged. Actual timeouts on the count-constrained transport motivated this separation; only a completed real automatic generation can establish runtime success.

## Editable daily podcast preferences

The assigned `core.gnosi-daily-briefing` skill owns the editorial approach and a `podcast_preferences` JSON block in its editable instructions. Users can personalize it in Settings → AI. Defaults request ten minutes and at most twelve thematic groups. The same block configures the short-day article threshold, words per article and minimum length. `podcast_policy.py` reads only the effective canonical skill, including an assigned personal replacement; article text, other skills and profile context cannot supply these parameters. Partial blocks inherit the packaged defaults. Invalid, duplicated or ambiguous configuration fails before any model request. A job freezes the resolved preferences, passes them to planning/writing/review, and records them in the coverage report.

The planner may return fewer topics than the configured maximum; it no longer pads a broad day to 32 positions. Every card still has exactly one assignment to a declared topic, and all original IDs and child subjects survive routing. The engine retains technical capacity bounds, strict schema/evidence checks, original-source reviews, word-range validation, persistence, cancellation and publication safeguards. Custom duration changes the target; the default broad-day target remains 1,380 words.

The editable `review_mode` defaults to `brief`: one whole-day review of source briefs and main themes, at most one corrective rewrite and, after a rewrite, another review of the final narration before normal speech publication. `full` explicitly opts into exhaustive original-fragment audits. The persisted review metadata identifies the actual scope.

In default `brief` mode, at most four independent extraction batches run concurrently. Each retains its original request and cache key, authenticated context and validation; results are assembled in source order. Cancellation or a failed batch prevents partial publication. Resuming reuses the same validated checkpoints. Optional provider-default reasoning is disabled for source extraction when the model declares support; explicit profile choices remain authoritative. Explicit `full` mode keeps serial extraction.

Brief synthesis uses the selected model’s resolved context budget after the existing output and instruction reserves. Planning, writing and the single review send all source briefs directly when they fit, instead of forcing intermediate summaries at an unrelated 80,000-unit cap. Conservative token accounting and the final request-budget guard remain enforced. Smaller contexts retain the compression fallback; explicit `full` mode retains its existing 80,000-unit synthesis cap.

Concise semantic `brief` rewrites retain the existing `word_tokens_v1` array contract when the maximum word count plus group markers is at most 2,048 items. Overlong `brief` length-only repairs use the same bounded array when eligible; other initial length repairs retain compact `word_text_v1`; the server still enforces the same exact global word range, ordered group markers and exclusion flags before review or speech. An overlong `brief` composition uses the existing length-only shortening request even when full evidence would fit: it keeps the exact rejected composition, current measured guidance, every subject group and every source-part identifier, without resending original brief bodies or stale semantic feedback. This step may only shorten supported prose; the single whole-day review still receives all original source summaries afterward. Underlength expansion retains evidence. No prose is clipped, no hard per-group cap is introduced, and call, stage, context and deadline limits remain unchanged. Full mode and longer episodes retain their existing behavior; cached supported transports remain readable.

Planning merges repeated accounts and complementary angles of one development before allocating groups. It avoids using several positions for one event while hiding smaller domains in generic groups. The brief review checks all child subjects for concrete coverage before factual fidelity; a group headline does not establish coverage of its independent strands. Routine details may be compressed, while absent substantive domains and distinct public-interest investigations remain material omissions. The single review and its existing call, deadline and output limits remain unchanged.

When a reviewed `brief` draft already meets the global word range and its full evidence fits the selected context, semantic correction uses `grounded_edits_v1` instead of regenerating the episode. The model returns bounded replacements anchored uniquely in the exact immutable draft, with zero-based finding indices and its SHA-256. The server rejects stale hashes, ambiguous or overlapping anchors, uncovered findings and out-of-range resulting prose. Unaffected prose is preserved verbatim; every source brief, thematic group and finding remains available. The ordinary stage retains its two-call, 300-second and output-token limits. No partial edit is published, and normal speech generation follows only after validation. Full rewrites and initial length repairs retain the transports described above.


Factual edits may partially overlap a quoted passage at its original position; shared words elsewhere do not bind an edit. Revision requests include the original word count and net global word allowance. Validation returns anchor, finding and whole-episode length errors together within the existing repair allowance; partial-anchor counts are explicitly labelled and never published. Review claims are checked against all supplied evidence so reported actions remain distinct from the rules they violated.

When complete literal clause choices are available, `grounded_anchor_ids_v1` uses one nullable replacement per server-owned anchor ID and schema-required assignments for every finding. Null keeps the original clause verbatim; an empty string deliberately deletes it. The model never recopies original anchor strings. The server restores the original edit schema, hash, nonoverlap, finding coverage and whole-episode budget. The remaining `grounded_edit_alternatives_v1` repair requires compact and full complete replacements for every fixed ID. Each variant must resolve its assigned findings. The server selects only whole offered phrases within the shared replacement word range, restores all markers itself and reruns the original validators and final semantic review. No text is truncated, no per-clause word quota is imposed, and the same deadline/call allowance applies.

A rejected unchanged replacement may retain its validated unique original anchor in that same remaining word repair. The replacement must actually change and address its assigned findings; stale, ambiguous, overlapping, incomplete or still unchanged edits remain rejected. This exposes the complete word budget alongside that error without expanding the edit footprint or call allowance.

Citation-key indexing checks known cached table ownership before opening keyless files. Unrelated task or note tables do not trigger cloud file hydration while saving a reference. Sparse metadata and reference-table files retain the existing frontmatter fallback, and an unconfigured reference table retains legacy unscoped behavior.

The processing dialog shows the book's spending limit in the selected display currency. The default is 5 USD. When the owner authorizes a local exception for one existing book, the dialog uses its approved cumulative ceiling and remaining additional allowance. It deducts previous charges and reservations for this resource, including earlier processing attempts. A book with no available budget remains pending with its saved passages.

Each reviewer decision belongs to one passage. Gnosi saves each new finding before reserving the cost of a correction. A malformed decision leaves its valid siblings available. On resume, the reviewer must address every saved finding for the passage, and Gnosi verifies the assessment quotation against the PDF before synthesis.


### Editing a generated resource index

The visual editor recognizes the generated two-level outline between resource
index markers and exposes its headings, ideas and subnotes as native editor
blocks. The chevron opens a branch without switching to code view. Saving
preserves the original Markdown when unchanged and writes edits as an ordinary
numbered outline with nested bullets, retaining links and citations. Custom
outlines the visual editor cannot safely represent stay in the preview and can
still be edited in code view. This changes the index text, not the linked
reading notes.

### Importing from Apple Books

On macOS, the desktop app can list files and purchases without importing them. Choose a reference or a copy for selected items. Gnosi checks the active Resources table again before writing and applies the template for the detected item type. A protected book cannot be copied. Reading updates require a linked resource. A background check returns an unavailable status when it cannot read the local metadata.

## Resource processing queue and recovery

The authenticated editor reads and changes the queue at `/llm-wiki/queue` under the Vault API. `backend/services/reading_queue.py` persists a FIFO queue per user, workspace and Vault. A waiting entry can be moved, paused or removed. Pausing the queue blocks new starts and lets active jobs finish. The concurrency setting accepts one to eight resources. After a server restart, inspect interrupted resources and resume explicitly. Loading status never authorizes paid work.

Queue accounting includes pending reservations and settled charges. A blank cumulative USD ceiling leaves each book’s limit in force. A request to lower the ceiling below committed costs is rejected. Before a delayed start, Gnosi rechecks the resource and the estimate. An interruption can leave compatible fragments, review decisions or a partial synthesis available. Resume outstanding work to continue paid processing.

Starting from scratch discards saved progress at dispatch. In `backend/services/reading_replacement.py`, `index_and_retire` verifies the new notes before and after indexing. Only a complete, validated replacement with one resource index and no warnings, omissions or pending work can retire the confirmed originals. Their revisions must still match. Gnosi then refreshes the index. Incomplete replacement retains the originals for review. Resuming protects them without renewing permission to trash them.

When eligible, publishing with warnings reuses saved work without a new model call. Pending notes keep the reason and source. An unfinished check or PDF highlight stays pending. Check queue behavior in `backend/tests/test_reading_queue.py` and warning publication in `frontend/src/features/literature/records/ProcessResourceWarnings.test.tsx`.

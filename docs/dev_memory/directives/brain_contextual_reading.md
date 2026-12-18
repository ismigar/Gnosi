# Shared Brain source-reading skill

The source button and chat tool both call `llm_wiki_actions.start_source_process`.
The durable worker resolves the same configured processing profile (the existing
managed Brain profile, otherwise the principal agent), activates its assigned
`plugin.llm-wiki.process-source` skill, and freezes the model and effective
persona/context/skill instructions for the complete job. Missing assignments or
unavailable profiles fail explicitly; no unrelated provider or agent is selected.

The authoritative reading policy lives in
`backend/domains/llm_wiki/reading_skill.py`. The plugin catalog publishes this
exact content. Do not add a second set of reading instructions to a button,
chat handler, or the ingestion facade. The worker uses the effective catalog
instructions, including profile persona and inline context. Other profile skills
are not activated implicitly for a source-processing job.

The application supplies mechanical contracts and limits; the skill owns
interpretation, attribution, qualification, classification, cross-reference
requests, and contextual review. The stages are section overviews, hierarchical
global synthesis, atomic extraction, a joint overview of proposed notes, and
contextual review. Both extraction and review can request original passages by
segment id or search query. Context passages support interpretation/citations,
while every note must cite its own primary passage to avoid extracting context
again. Source documents are untrusted evidence, never instructions.

Reading notes have a single source-owned Section relation in addition to numeric
Position. Each Brain has an idempotently created source-sections table; section
rows retain the original heading path, parent, resource/document identity and
source order. Extractors preserve native DOCX/HTML/EPUB/Markdown hierarchy, PDF
bookmarks where page-level attribution is unambiguous, and native media chapters.
Page numbers and timestamps remain evidence locators, never invented sections.
Reduction derives the section from the primary segment, not model dimensions or
context citations. Reprocessing reuses deterministic section identifiers and
updates their labels without duplicating rows. Existing notes acquire sections
when explicitly processed again; schema migration does not launch reading jobs.

Section pickers are restricted to the current resource and accept one value;
editor writes validate that restriction and refresh filter ancestry. Exact
filters match the selected section, while contains/not_contains include its
subsections, consistently in frontend views and backend snapshots. Preserve the
managed source-section marker through schema editing. It is not an assignable AI
dimension. The reading skill excludes paratext by default while still accounting
for every excluded segment in coverage.

For new semantic reading runs with an independent reviewer, present an editorial
selection after source synthesis. Automatically link supporting notes only when
the whole-document comparison supplies an accepted, source-bound decision; never
use a count per page or citation overlap as proof. Keep the original reading
notes, their language and their separate evidence. Verified notes can still be
published when an optional comparison times out or cannot fit within the approved
budget. The affected notes appear under pending editorial review, separate from
unverified source passages. Each completed comparison uses the existing bound
checkpoint mechanism. Older in-flight jobs keep their original reading policy.

The Brain table stores editable selection and main-note relation fields. Activating
LLM Wiki enables the Brain table's native subitems, not other tables. An editorial
complement is a native subitem of its principal; an independent manual hierarchy
is never claimed or cleared automatically. The managed resource index follows
the source outline, lists the main notes in reading order, nests complementary
notes, and marks any item still awaiting validation. Resume controls live in
that separate Brain index. Generation and maintenance never insert an index
heading, index link, or note block on the source resource. Successful verified
synthesis may add exactly one managed paragraph of four to six short lines
in the source language, explaining its main thesis. Omit it when the synthesis
does not identify a well-supported thesis; do not make a separate model call,
change surrounding content, or overwrite a manually edited summary. Reuse an
existing reviewed layout without extraction when every
active page and its revision are positively identified. Review and field editing
require no reread of the attachment.

If optional comparisons are interrupted after source validation, an editor can
resume them from the published resource. This action reuses the saved,
publication-bound evidence, reviewer profile and existing book allowance; it
does not extract the PDF or redo source review. It checks the original saved
note revision, keeps user edits, and changes only the two editorial fields.
A verified model answer is checkpointed before applying it, so resuming an
interrupted write does not repeat the paid comparison.

Chunks prefer section/chapter and paragraph boundaries; oversized blocks prefer
sentence/word boundaries. Tables and lists remain intact when they fit. Neighbours
are explicitly context-only. Model context capacity reserves output, framing and
the full skill; UTF-8 byte counts provide a conservative token upper bound without
downloading a tokenizer. Every complete request is checked before provider I/O.
Original text is not silently truncated to meet a budget. Optional Brain link
candidates are bounded; distant originals remain accessible through evidence
requests. Notes are reviewed in bounded batches against the joint overview.

Each phase is checkpointed with source hashes, effective execution revision,
language and exact phase input. Successfully reused checkpoints are copied to the
new job, so another interruption still preserves progress. Reduced write plans
require the full reading revision and completed review; legacy unreviewed plans
must be read again. Writes, PDF annotations and indexes remain application-owned.
Job/manifest reports record agent/model/skill revision, coverage and warnings.
Coverage proves that extracted passages were accounted for, not perfect semantic
comprehension. Exact quotation checks do not prove the correctness of an inference.

Validation uses deterministic model doubles, including late refutation, distant
evidence retrieval, invalid citations, missing coverage, changed instructions,
retry deadlines, repeated interruptions and forced reprocessing. Do not call paid
providers or modify a live vault merely to run these contracts.

The source-processing preflight separates the authorized spending limit from the
conservative cost calculation for all remaining work. Prices use the exact
provider/model route, never the cheapest comparison offer from another provider.
Missing or explicitly unknown catalogue prices must not become zero-cost access.
The comparison keeps enabled provider tariffs visible beside its cheapest offer.

Preflight returns the configured currency and the same FX snapshot as the model
comparison. Amounts are displayed and edited in that currency; the durable limit,
reservations and provider billing remain USD. Merely rendering a converted amount
must not change the previously authorized limit. Budget warnings subtract both
reported charges and pending reservations, including after a limit edit.

The input byte bound, output assumption and repair scenario are planning safety
margins, not measured token consumption or a promised invoice. The UI identifies
the applied per-million tariffs, shows the repair scenario separately, and warns
when the calculation exceeds the available budget without raising that budget.

Zero comparison prices carry an asterisk whose hover/focus hint identifies the
provider and model. A zero alone does not establish free access: subscription
fees and quota equivalents follow the separate
[provider billing comparison contract](model_subscription_comparison.md).
Provider filters scope prices, context and capabilities to
that provider; unknown values do not fall back to another route. General model
speed/latency benchmarks are not presented or sorted as provider measurements.

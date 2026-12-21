"""Reuse only chapter reductions whose verified evidence still matches exactly."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, TYPE_CHECKING

from backend.domains.llm_wiki.chunking import encoded, record, records
from backend.domains.llm_wiki.independent_review import fits_review
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.semantic_contracts import MAP_SCHEMA
from backend.domains.llm_wiki.source_structure import document_key, section_path

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader
    from backend.domains.llm_wiki.ingestion import ReviewRuntime
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

Row = dict[str, Any]


@dataclass
class Chapter:
    document: str
    heading: Row
    sources: list[str] = field(default_factory=list)
    evidence: list[Row] = field(default_factory=list)
    compact: bool = False

    def identity(self) -> str:
        return canonical_hash([self.document, self.heading, self.sources, self.evidence, self.compact])


def _notes(chapter: Chapter, note: Row, anchors: dict[object, str]) -> None:
    citations = []
    for citation in records(note.get("citations")):
        target = citation.pop("segment_id", "")
        chapter.sources.append(anchors.get(target, canonical_hash(target)))
        citations.append(citation)
    chapter.sources.append(anchors[note["source_segment_id"]])
    chapter.evidence.append({"verified_note": {"title": note["title"], "body": note["body_md"],
                                                "citations": citations}})


def _collect(documents: dict[str, str], reviewed: list[tuple[Row, Row]]) -> tuple[list[Chapter], dict[str, set[int]]]:
    chapters: list[Chapter] = []
    locations: dict[str, set[int]] = {}
    for chunk, plan in reviewed:
        document = documents.get(chunk.get("origin_id", ""))
        segments = records(chunk.get("segments"))
        if not document or not segments:
            return [], {}
        anchors = {s["id"]: canonical_hash({k: v for k, v in s.items() if k != "id"})
                   for s in [*records(plan.get("evidence_segments")), *segments]}
        owners = {}
        for segment in segments:
            locator = segment.get("locator")
            heading = next(iter(section_path(locator)), {})
            if not chapters or (document, heading) != (chapters[-1].document, chapters[-1].heading):
                chapters.append(Chapter(document, heading))
            chapter = chapters[-1]
            chapter.sources.append(anchors[segment["id"]])
            location = canonical_hash([chunk.get("origin_label"), locator])
            locations.setdefault(location, set()).add(len(chapters) - 1)
            owners[segment["id"]] = chapter
        for note in records(plan.get("notes")):
            owner = owners.get(note.get("source_segment_id"))
            if not owner or note.get("review_status") == "pending":
                return [], {}
            _notes(owner, note, anchors)
    return chapters, locations


def _findings(chapters: list[Chapter], locations: dict[str, set[int]], findings: list[Row]) -> bool:
    for finding in findings:
        matches = locations.get(canonical_hash([finding.get("document"), finding.get("location")]), set())
        if len(matches) != 1:
            return False
        chapter = chapters[next(iter(matches))]
        corrections = records(finding.get("corrections"))
        if len(corrections) > 1:
            chapter.evidence.extend({**finding, "corrections": [change]} for change in corrections)
        else:
            chapter.evidence.append(finding)
    return True


def plan_chapters(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                  reviewed: list[tuple[Row, Row]] | None, findings: list[Row], payload: Row) -> list[Chapter]:
    if not engine.state.get("chapter_synthesis") or not reviewed or fits_review(
            reviewer, "source-synthesis", worker.title, worker.language, payload):
        return []
    documents = {str(o["origin_id"]): document_key(o) for o in worker.origins}
    if len(set(documents.values())) != len(worker.origins):
        return []
    chapters, locations = _collect(documents, reviewed)
    if not _findings(chapters, locations, findings):
        return []
    active = [c for c in chapters if c.evidence]
    if sum(bool(c.heading) for c in active) < 2:
        return []
    # Keep short sections verbatim. Bound the number of chapter calls by the
    # size of the original request, even with many headings and verbose notes.
    for chapter in active:
        chapter.compact = bool(chapter.heading) and reviewer.count_tokens(encoded(chapter.evidence)) >= reviewer.input_budget // 2
    calls = sum(c.compact for c in active)
    if not calls or (calls - 1) * reviewer.input_budget >= reviewer.count_tokens(encoded(payload)):
        return []
    # Check every atomic input before spending anything on the first chapter.
    # An oversized quotation can still use the original synthesis without citations.
    from backend.domains.llm_wiki.review_synthesis import map_request
    maximum = max(160, min(2000, reviewer.input_budget // 12))
    if any(not fits_review(reviewer, "source-synthesis", worker.title, worker.language,
                           map_request(maximum, [item])) for c in active for item in c.evidence):
        return []
    return active


def _prior(engine: SemanticReader) -> Row:
    source = getattr(getattr(engine, "deps", None), "draft_source", None)
    if not source:
        return {}
    previous = record(engine.deps.load_checkpoint(source["job"], "semantic-state"))
    return record(previous.get("chapter_summaries")) if previous.get("completed") is True else {}


def _summarize(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
               chapter: Chapter, prior: Row) -> str:
    from backend.domains.llm_wiki.review_synthesis import reduce_for_context, validate_summary

    maximum = max(160, min(2000, reviewer.input_budget // 12))
    request = {"reading_engine": "semantic", "output_schema": MAP_SCHEMA, "chapter": chapter.heading,
               "instruction": f"Summarize only the verified chapter material in the requested language within {maximum} "
               "UTF-8 bytes. Apply audit findings and corrections. Preserve attribution, qualifications, disagreements "
               "and gaps. Never infer missing content or extrapolate to the book."}
    key = canonical_hash(["chapter-v1", worker.title, worker.language, reviewer.identity, request, chapter.identity()])
    cache = engine.state.setdefault("chapter_summaries", {})

    def validate(answer: Row) -> None:
        validate_summary(answer)
        if len(str(answer["summary"]).encode()) > maximum:
            raise ValueError("Compress the chapter within its synthesis size")

    receipt = record(cache.get(key, prior.get(key)))
    answer = record(receipt.get("answer"))
    if receipt.get("binding") == canonical_hash([key, answer]):
        validate(answer)
        cache[key] = receipt
    else:
        def fits(items: list[Row]) -> bool:
            return fits_review(reviewer, "source-synthesis", worker.title, worker.language,
                               {**request, "material": items})
        material = reduce_for_context(worker, reviewer, chapter.evidence, fits)
        answer = worker.ask("review-chapter-" + key[:24], "source-synthesis", {**request, "material": material},
                            validate, MAP_SCHEMA, executor=reviewer)
        cache[key] = {"answer": answer, "binding": canonical_hash([key, answer])}
        engine.save()
    return str(answer["summary"]).strip()


def chapter_material(engine: SemanticReader, worker: ContextualReader, reviewer: ReviewRuntime,
                     chapters: list[Chapter]) -> list[Row]:
    prior = _prior(engine)
    material = []
    for chapter in chapters:
        if not chapter.compact:
            material.extend(chapter.evidence)
        else:
            material.append({"chapter": chapter.heading, "summary": _summarize(engine, worker, reviewer, chapter, prior)})
    return material

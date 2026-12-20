"""Offline-only transport for replaying answers through a fresh contextual reader."""
from copy import deepcopy
import json
from types import SimpleNamespace


class MissingAnswer(RuntimeError):
    """No matching receipt. There is deliberately no fallback transport."""


def offline_transport(receipts, reader_id, reviewer_id, count, reduce_plans, *, simulate=None):
    """Never import job state, final plans, credentials or provider callbacks."""
    saved = {k: deepcopy(v) for k, v in receipts.items()
             if k.startswith(("semantic-overview-", "semantic-extract-", "semantic-review-",
                              "semantic-note-map-", "independent-", "correct-batch-"))
             and v.get("identity") and ("answer" in v or "summary" in v)}
    memory = {}
    events = []

    def load(job, key):
        return deepcopy(memory.get((job, key), saved.get(key)))

    def save(job, key, value):
        memory[job, key] = deepcopy(value)
        if key in saved and value == saved[key]:
            events.append(("restored", key))

    def generate(prompt, *args, **kwargs):
        try:
            request = json.loads(prompt)
        except (ValueError, TypeError):
            request = {}
        phase = request.get("phase", "prose") if isinstance(request, dict) else "prose"
        if simulate is None:
            events.append(("missing", phase))
            raise MissingAnswer(phase)
        events.append(("simulated", phase))
        return simulate(prompt, *args, **kwargs)

    reviewer = SimpleNamespace(identity=reviewer_id, input_budget=48000, count_tokens=count,
                               generate_structured=generate, generate_prose=generate, generate=generate)
    deps = SimpleNamespace(input_budget=48000, count_tokens=count, execution_revision=reader_id,
        semantic_reading=True, agent_directed=False, batch_size=4, resume_candidates=None, resume_job_status=None,
        generate_structured=generate, generate_prose=generate, generate_text=generate,
        update_job=lambda *args, **kwargs: None, save_checkpoint=save, load_checkpoint=load,
        reduce_plans=reduce_plans, reviewer=reviewer, check_write=lambda: None,
        citation_issues=None, legacy_reader_revision=None, execution_metadata={}, granularity="balanced",
        pdf_quote_excerpts=None, draft_source=None, expected_reading_identity="")
    return deps, events, memory


def blockers(result, segments):
    """Additional replay checks. Never authorize publication from a test result."""
    from backend.domains.llm_wiki import resource_thesis, synthesis_grounding
    from backend.domains.llm_wiki.reading_coherence import coherence_observations

    issues = set()
    sources = {s["id"]: s for s in segments}
    notes = result.get("notes", [])
    summary = result.get("summary", "")
    if not result.get("reviewed") or not notes or result.get("warnings"):
        issues.add("review")
    if not sources or {c["segment_id"] for c in result["coverage"]} != set(sources):
        issues.add("coverage")
    if not resource_thesis.extract(summary):
        issues.add("thesis")
    if not synthesis_grounding.supported_saved(summary, notes):
        issues.add("grounding")
    if coherence_observations(notes, "en") or len({n["body_md"].strip() for n in notes}) != len(notes):
        issues.add("coherence")
    for note in notes:
        if note.get("review_status") == "pending":
            issues.add("pending")
        citations = note.get("citations", [])
        if not citations or not synthesis_grounding.supported_saved(note["body_md"], [note]):
            issues.add("evidence")
        for citation in citations:
            source = sources.get(citation["segment_id"])
            if (not source or not citation["quote"].strip() or citation["quote"] not in source["text"]
                    or citation["locator"].get("page") != source["locator"].get("page")):
                issues.add("citation")
    return issues

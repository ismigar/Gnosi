"""Use an outline during extraction only for self-contained, headed reference material."""
from __future__ import annotations

import re
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.review_risk import _SIGNAL
from backend.domains.llm_wiki.retrospective_checks import route
from backend.domains.llm_wiki.semantic_map_reduction import map_limit
from backend.domains.llm_wiki.source_structure import section_path

_REFERENCE = re.compile(r"\b(manual|glossary|glossari|glosario|glossaire|handbook|manuel|reference guide)\b", re.I)
_ARGUMENT = re.compile(
    r"\b(argument\w*|philosoph\w*|filosof\w*|thesis|tesi\w*|therefore|because|however|"
    r"if|si|but|però|pero|mais|although|següent|anterior|preceding|previous|following|"
    r"premis\w*|prémiss\w*|proofs?|proves?|demostr\w*|démonstr\w*|theorem\w*|teorem\w*|"
    r"logic\w*|lògic\w*|lógic\w*|logique|syllog\w*|sil·log\w*|dedu\w*|axiom\w*|"
    r"as above|as noted|see also|see section|vegeu|véase|voir|chapter \d+|capítol \d+|"
    r"conclu\w*|infer\w*|thus|per tant|por tanto|malgrat|tanmateix|sin embargo)\b", re.I)


def _entry(source: dict[str, object]) -> str:
    from backend.domains.llm_wiki.semantic_context import terms
    nodes = section_path(source.get("locator"))
    heading = " / ".join(str(n["title"]) for n in nodes)
    body = str(source["text"])
    text = heading + " " + body
    if not nodes or _SIGNAL.search(text) or _ARGUMENT.search(text):
        return ""
    # A book label alone is insufficient. Require a local subject named in
    # the heading and explicitly introduced in this passage.
    subject = terms(str(nodes[-1]["title"])) - {"section", "apartat", "part", "capítulo", "chapter"}
    if not subject.intersection(terms(body[:160])) or not body.strip().endswith((".", "!", "?")):
        return ""
    return heading


def outline(engine: Any) -> str:
    reader = engine.reader
    if (not engine.state.get("precise_review") or not _REFERENCE.search(reader.title)
            or _ARGUMENT.search(reader.title) or len(reader.origins) != 1
            or engine.state.get("overview_complete") or engine.state.get("global_map")
            or getattr(engine.deps, "draft_source", None) or reader.granularity == "exhaustive"):
        return ""
    headings: list[str] = []
    for chunk in reader.chunks:
        if chunk.get("kind") not in {"text", "epub", "html", "markdown"}:
            return ""
        for source in records(chunk.get("segments")):
            heading = _entry(source)
            if not heading:
                return ""
            if not headings or headings[-1] != heading:
                headings.append(heading)
    sketch = "Reference outline in reading order. Headings are navigation only.\n" + encoded(headings)
    if len(set(headings)) < 3 or engine.deps.count_tokens(sketch) > map_limit(reader.budget) // 2:
        return ""
    return sketch


def progress(engine: Any, initial: str) -> str:
    if not engine.state.get("reference_outline"):
        return initial
    themes = list(dict.fromkeys(str(t) for item in engine.state["observations"].values()
                               for t in item.get("themes", [])))
    if not themes:
        return initial
    candidate = initial + "\nProvisional themes from completed passages:\n" + encoded(themes)
    return candidate if engine.deps.count_tokens(candidate) <= map_limit(engine.reader.budget) else initial


def extract_with_overview(engine: Any) -> str:
    state = engine.state
    if "overview_route" not in state:
        sketch = outline(engine)
        state["overview_route"] = "reference" if sketch else "full"
        if sketch:
            state["reference_outline"] = sketch
        engine.save()
    reference = state["overview_route"] == "reference"
    if reference:
        engine.reader.phase("overview", 10)
        initial = state["reference_outline"]
    else:
        initial = engine.overview()
    engine.extract(initial)
    # Keep local concerns separate from changes to the overall argument.
    findings = any(o.get(k) for o in state["observations"].values()
                   for k in ("contradictions", "warnings", "questions", "review_passages"))
    if findings and (reference or any(o.get(k) for o in state["observations"].values()
                                      for k in ("contradictions", "warnings", "questions"))):
        state["recheck_scope"], state["unit_rechecks"] = route(engine.reader.chunks, state)
    if not reference:
        return str(initial)
    if state.get("recheck_scope") in {"structural", "global"}:
        state["overview_route"] = "full"
        state.pop("reference_outline", None)
        engine.save()
        return str(engine.overview())
    state["global_map"] = progress(engine, initial)
    engine.save()
    return str(state["global_map"])

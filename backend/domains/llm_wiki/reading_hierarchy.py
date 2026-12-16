"""Plan reading by source ancestry, independently of provider windows and note counts."""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from backend.domains.llm_wiki.chunking import encoded, records
from backend.domains.llm_wiki.source_structure import section_path

Chunk = dict[str, object]
Route = tuple[str, ...]


def path(chunk: Chunk) -> list[dict[str, object]]:
    segments = records(chunk.get("segments"))
    return section_path(segments[0].get("locator")) if segments else []


def route(chunk: Chunk) -> Route:
    return (str(chunk.get("origin_id", "")), *(str(n["key"]) for n in path(chunk)))


def _depth(a: Route, b: Route) -> int:
    return next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))


def section_batches(run: list[Chunk], views: list[Any], count: Callable[[str], int],
                    limit: int, cap: int, visual: dict[str, dict[int, tuple[str, ...]]] | None = None) -> list[list[Any]]:
    """Partition a contiguous run. Prefer full sections and high-level breaks.

    A natural break may justify another call for a section that would fit
    whole. A mandatory split of a long section is cheaper at a paragraph
    break. Ties fill the early windows first. No additional overlap.
    """
    from backend.domains.llm_wiki.semantic_context import source_view

    # The uncompressed envelope must fit too. Leave at least three fifths
    # for the schema, review instructions and contextual evidence.
    raw = [[source_view({**s, "origin_label": c.get("origin_label")})
            for s in records(c["segments"])] for c in run]
    paths = [route(c) for c in run]
    size = len(run)
    best = [0] * (size + 1)
    ends = [0] * size
    lengths = [1] * size
    start = 0
    for end in range(1, size + 1):
        if end == size or paths[end] != paths[start]:
            lengths[start:end] = [end - start] * (end - start)
            start = end
    for i in reversed(range(size)):
        options = []
        for j in range(i + 1, min(i + cap, size) + 1):
            if count(encoded(views[i:j])) > limit:
                break
            if j > i + 1 and count(encoded(raw[i:j])) > 2 * limit:
                break
            cost = 0
            if j < size and len(paths[j]) > 1:
                if paths[j - 1] == paths[j]:
                    cost = 7 if lengths[j] <= cap else 2
                    last = str(records(run[j - 1]["segments"])[-1]["text"]).rstrip()
                    if not last.endswith((".", "!", "?", "…", "»")):
                        cost += 3
                else:
                    cost = min(2, max(0, _depth(paths[j - 1], paths[j]) - 1))
            options.append((5 + cost + best[j], -j))
        if not options:
            raise RuntimeError("A reading item exceeds the selected model's context budget")
        best[i], stop = min(options)
        ends[i] = -stop
    result = []
    i = 0
    while i < size:
        result.append(views[i:ends[i]])
        i = ends[i]
    if cap == 4:
        from backend.domains.llm_wiki.adaptive_sections import adaptive_batches
        return adaptive_batches(run, views, count, limit, result, visual)
    return result


def landmarks(chunks: list[Chunk], selected: list[Chunk], excluded: set[object]) -> list[Chunk]:
    """Bring parent prose and both ends of a divided argument into the evidence pool."""
    wanted = {r for c in selected if len(r := route(c)) > 1}
    if not wanted:
        return []
    ancestors = {r[:i] for r in wanted for i in range(2, len(r))}
    first: dict[Route, Chunk] = {}
    last: dict[Route, Chunk] = {}
    for c in chunks:
        key = route(c)
        if key in wanted or key in ancestors:
            data = records(c["segments"])
            first.setdefault(key, {**data[0], "origin_label": c.get("origin_label", "")})
            last[key] = {**data[-1], "origin_label": c.get("origin_label", "")}
    return [s for group in (first, last) for s in group.values() if s["id"] not in excluded]


def local_map(chunks: list[Chunk], selected: list[Chunk], windows: list[list[Any]],
              state: dict[str, Any], count: Callable[[str], int], limit: int) -> list[str]:
    """Reuse complete overview windows touching this section, including earlier/later lots."""
    paths = {r for c in selected if len(r := route(c)) > 1}
    if not paths or len(windows) <= 1:
        return []
    hits = []
    offset = 0
    for i, window in enumerate(windows):
        part = chunks[offset:offset + len(window)]
        offset += len(window)
        if any(route(c) in paths for c in part):
            hits.append((not any(c["id"] == s["id"] for c in part for s in selected), i))
    result: list[str] = []
    for _, i in sorted(hits):
        for summary in state.get("overview_complete", {}).get(str(i), []):
            if summary not in result and summary != state.get("global_map") and count(encoded([*result, summary])) <= limit:
                result.append(summary)
    return result


def upward_windows(chunks: list[Chunk], state: dict[str, Any], count: Callable[[str], int],
                   limit: int) -> list[list[Any]]:
    """Roll up the actual drafts in source order. Each new window restates its ancestry."""
    from backend.domains.llm_wiki.semantic_context import groups

    windows: list[list[Any]] = []
    current: list[Any] = []
    prior: Route = ()
    for chunk in chunks:
        key = route(chunk)
        for note in records(state["plans"][str(chunk["id"])].get("notes")):
            item = {"title": note["title"], "body_md": note["body_md"]}
            heading = {"document": chunk.get("origin_label", ""), "section": [n["title"] for n in path(chunk)]}
            entry = {**item, **heading} if prior != key else item
            if current and count(encoded([*current, entry])) > limit:
                windows.append(current)
                current = []
                entry = {**item, **heading}
            if count(encoded([entry])) > limit:
                entry = item
                prior = ()
            else:
                prior = key
            if count(encoded([entry])) > limit:
                raise RuntimeError("A reading item exceeds the selected model's context budget")
            current.append(entry)
    current.extend({"title": "Reading observations", "body_md": encoded(v)} for v in state["observations"].values())
    if current:
        windows.extend(groups(current, count, limit))
    return windows


def local_sources(anchors: list[Chunk], count: Callable[[str], int], limit: int) -> list[Chunk]:
    chosen: dict[object, Chunk] = {}
    for source in anchors:
        if source["id"] not in chosen and count(encoded([*chosen.values(), source])) <= limit:
            chosen[source["id"]] = source
    return list(chosen.values())


def orient(engine: Any, selected: list[Chunk], payload: dict[str, Any]) -> None:
    """Only add a local overview if it fits the existing optional navigation allowance."""
    from backend.domains.llm_wiki.front_matter import opening_index, opening_roles
    from backend.domains.llm_wiki.semantic_context import auxiliary_limit

    count = engine.deps.count_tokens
    limit = auxiliary_limit(engine.reader.budget, 20, 4000)
    extra = limit - count(encoded(payload["related_observations"]))
    if extra > 0:
        local = local_map(engine.reader.chunks, selected, getattr(engine, "overview_windows", []),
                          engine.state, count, extra)
        if local:
            payload["section_maps"] = local
            extra -= count(encoded(local))
        from backend.domains.llm_wiki.implicit_sections import orient_units
        orient_units(engine, selected, payload, extra)
    if not hasattr(engine, "_opening_index"):
        engine._opening_index = opening_index(engine.reader.chunks)
    if roles := opening_roles(selected, index=engine._opening_index):
        payload["opening_candidates"] = roles
        payload["instruction"] += (
            " For opening_candidates assess each passage independently. Omit purely ornamental epigraphs,"
            " thanks and roadmaps with specific reasons. Preserve substantive framing, methods, scope,"
            " qualifications and dissent with the right speaker. A quotation is not the author's position."
            " Consolidate repeats only with evidenced coverage. If a later claim is merely expected, retain"
            " the idea here. Flag uncertain omissions for review.")


def interpretation_wave(engine: Any, remaining: list[Chunk], cap: int, workers: int) -> list[list[Any]]:
    """Plan once per contiguous queue. A retry or a changed cap invalidates the remaining schedule."""
    from backend.domains.llm_wiki.semantic_context import extraction_groups

    schedule = getattr(engine, "_section_schedule", None)
    if not schedule or schedule[0] != cap or schedule[1] != [c["id"] for c in remaining]:
        groups = extraction_groups(engine.reader.chunks, remaining, engine.deps.count_tokens,
                                   engine.reader.budget, cap, engine.reader.pdf_visual_pages)
        from backend.domains.llm_wiki.adaptive_sections import funded_context
        engine._context_batches = funded_context(engine.reader.chunks, remaining, groups,
                                                 engine.deps.count_tokens, engine.reader.budget) if cap == 4 else set()
        from backend.domains.llm_wiki.panel_cost import choose_layout
        engine._planned_pages = {}
        engine._large_sections = set()
        engine._section_links = {}
        if cap == 4:
            groups = choose_layout(engine, remaining, groups)
    else:
        groups = schedule[2]
    selected: list[list[Any]] = groups[:workers]
    index = sum(map(len, selected))
    engine._section_schedule = (cap, [c["id"] for c in remaining[index:]], groups[workers:])
    return selected


def grounded_plans(reviewed: list[tuple[Chunk, Chunk]]) -> list[tuple[Chunk, Chunk]]:
    """Expose reviewed supporting passages to the reducer, preserving primary ownership.

    Reduction still checks each quote and slice against the frozen origin.
    Only the review code may extend this evidence scope.
    """
    return [({**chunk, "evidence_segments": [*records(chunk.get("evidence_segments")),
                                            *records(plan.get("evidence_segments"))]}, plan)
            for chunk, plan in reviewed]

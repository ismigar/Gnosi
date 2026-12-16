"""Find supporting passages independently of the sections sent for interpretation."""
from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable
from hashlib import file_digest
from itertools import groupby
import math
from pathlib import Path
import re

from backend.domains.llm_wiki.chunking import encoded, reading_chunk_budget, reading_chunks, record, records
from backend.domains.llm_wiki.media_structure import pdf_sections
from backend.domains.llm_wiki.pdf_headings import apply_pdf_heading, detect_pdf_typographic_headings, merge_pdf_section
from backend.domains.llm_wiki.reading_hierarchy import Chunk, Route
from backend.domains.llm_wiki.semantic_context import source_view, terms
from backend.domains.llm_wiki.semantic_repairs import original_spans
from backend.domains.llm_wiki.source_structure import HeadingContext, section_path

Count = Callable[[str], int]
Support = tuple[Chunk, str]


def visual_outline(path: Path, digest: str, segments: list[Chunk]) -> list[Chunk]:
    """Build a local search view without the inferred numbering. Never replace actual locators."""
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        with path.open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                return []
            stream.seek(0)
            reader = PdfReader(stream)
            bookmarks = pdf_sections(reader)
            headings = detect_pdf_typographic_headings(reader)
    except (OSError, ValueError, IndexError, KeyError, TypeError, PdfReadError):
        return []
    visual = HeadingContext(prefix="pdf-typo:")
    native: Chunk = {}
    pending = iter(sorted(bookmarks))
    next_page = next(pending, None)
    view = []
    for segment in segments:
        locator = record(segment.get("locator"))
        page = locator.get("page")
        if not isinstance(page, int):
            return []
        while next_page is not None and next_page <= page:
            native = bookmarks[next_page]
            visual.stack.clear()
            next_page = next(pending, None)
        apply_pdf_heading(visual, str(segment["text"]), headings.get(page, {}),
                          base_depth=len(section_path(native)), base_title=str(native.get("section", "")))
        locator.pop("section", None)
        locator.pop("section_path", None)
        locator.update(merge_pdf_section(native, visual))
        view.append({**segment, "locator": locator})
    return view


def _path(segment: Chunk) -> Route:
    return tuple(str(n["key"]) for n in section_path(segment.get("locator")))


def _sibling_leads(segments: list[Chunk]) -> dict[str, str]:
    """A heading-only neighbour hides the first paragraph that explains the heading."""
    result = {}
    previous: Route = ()
    lead = ""
    for path, group in groupby(segments, key=_path):
        first = next(group)
        if path and lead and path[:-1] == previous[:-1]:
            result[str(first["id"])] = lead
        heading = str(record(first.get("locator")).get("section", ""))
        body = next(group, None)
        standalone = str(first["text"]).rstrip(". ").casefold() == heading.rstrip(". ").casefold()
        lead = str(body["id"]) if path and standalone and body else ""
        previous = path
    return result


class TopicIndex:
    """One source, two views. Only original, unambiguous passages can become evidence."""

    def __init__(self, chunks: list[Chunk], visual: list[Chunk], count: Count, budget: int) -> None:
        self.count = count
        self.limit = min(6000, budget // 32)
        segments = [{**s, "origin_label": c.get("origin_label", "")} for c in chunks for s in records(c["segments"])]
        occurrences = Counter(str(s["id"]) for s in segments)
        # A long paragraph may be split into several chunks sharing an ID.
        self.originals = {str(s["id"]): s for s in segments if occurrences[str(s["id"])] == 1}
        self.leads = _sibling_leads(segments)
        self.words = {k: terms(re.sub(r"(\w)-\s+(\w)", r"\1\2", str(s["text"]))) for k, s in self.originals.items()}
        df = Counter(w for words in self.words.values() for w in words)
        self.weights = {w: math.log((len(self.words) + 1) / (n + 1)) ** 2 for w, n in df.items()}
        self.norms = {k: math.sqrt(max(1, math.fsum(self.weights[w] for w in words))) for k, words in self.words.items()}
        origin = {"origin_id": chunks[0]["origin_id"], "kind": "pdf", "segments": visual}
        windows = reading_chunks([origin], budget=reading_chunk_budget(budget), count=count)
        self.topics = []
        lookup = _Lookup(visual, str(chunks[0].get("origin_label", "")), count)
        # Four short search chunks approximate a local topic. This does not set a batch limit.
        for start in range(0, len(windows), 4):
            group = windows[start:start + 4]
            owners = {str(s["id"]) for c in group for s in records(c["segments"])}
            neighbours = [s for c in group for s in records(c["context_segments"]) if str(s["id"]) not in owners]
            adjacent = {str(s["id"]) for s in neighbours}
            self.topics.append((owners, adjacent, lookup.matches(owners, adjacent), self._edges(neighbours)))

    def _edges(self, neighbours: list[Chunk]) -> set[tuple[str, str]]:
        # Preview boundaries can attach whitespace differently. A candidate still
        # requires positive PDF geometry before it can become a quote choice.
        result = set()
        for neighbour in neighbours:
            key = str(neighbour["id"])
            if key in self.originals:
                text = str(self.originals[key]["text"])
                usual = set(original_spans(text))
                sentences = {s.strip() for s in usual}
                for q in original_spans(str(neighbour["text"])):
                    if q.strip() and q not in usual and q.strip() in sentences and q in text:
                        result.add((key, q))
        return result

    def _similarity(self, primary: set[str], target: str) -> float:
        def score(key: str) -> float:
            shared = self.words[key] & self.words[target]
            return math.fsum(self.weights[w] for w in shared) / (self.norms[key] * self.norms[target])
        return max((score(k) for k in primary if k in self.words), default=0.0)

    def supports(self, selected: list[Chunk], evidence: list[Chunk]) -> list[Support]:
        primary = [s for c in selected for s in records(c["segments"])]
        ids = {str(s["id"]) for s in primary}
        paths = {path for s in primary if (path := _path(s))}
        lead = self.leads.get(str(primary[0]["id"]))
        related: set[str] = set()
        near = {lead} if lead else set()
        variants: set[tuple[str, str]] = set()
        for owners, adjacent, matches, edges in self.topics:
            overlap = len(ids & owners)
            if not overlap:
                continue
            variants.update(edges)
            if overlap * 2 >= len(owners):
                related.update(matches)
            if overlap < len(owners):
                near.update(adjacent)
        present = {(s["id"], s["text"]) for s in evidence}
        ranked = []
        for key in (near | related) - ids:
            item = self.originals.get(key)
            if not item or (key, item["text"]) in present:
                continue
            priority = _priority(paths, _path(item), key == lead, key in related)
            if priority:
                ranked.append((priority, self._similarity(ids, key), key))
        candidates = [*sorted(variants), *((key, "") for _, _, key in sorted(ranked, reverse=True))]
        return self._bounded(candidates, present)

    def _bounded(self, candidates: list[tuple[str, str]], present: set[tuple[object, object]]) -> list[Support]:
        result = []
        additions: list[Chunk] = []
        for key, quote in candidates:
            item = self.originals[key]
            if (key, item["text"]) not in present:
                view = source_view(item)
                if self.count(encoded([*additions, view])) > self.limit:
                    continue
                present.add((key, item["text"]))
                additions.append(view)
            elif not quote:
                continue
            result.append((item, quote))
        return result


def _priority(paths: set[Route], target: Route, lead: bool, lexical: bool) -> int:
    if lead or any(target and p != target and (p[:len(target)] == target or target[:len(p)] == p) for p in paths):
        return 3
    if not lexical:
        return 0
    return 2 if any(len(p) > 1 and p[:-1] == target[:-1] for p in paths) else 1


class _Lookup:
    """Reuse word postings across windows, ranking as in semantic_context.relevant."""

    def __init__(self, segments: list[Chunk], label: str, count: Count) -> None:
        self.count = count
        self.items = {str(s["id"]): {**s, "origin_label": label} for s in segments}
        self.words = {k: terms(str(s["text"])) for k, s in self.items.items()}
        self.postings: dict[str, set[str]] = defaultdict(set)
        for key, words in self.words.items():
            for word in words:
                self.postings[word].add(key)
        self.positions = {key: i for i, key in enumerate(self.items)}

    def matches(self, owners: set[str], adjacent: set[str]) -> set[str]:
        excluded = owners | adjacent
        size = len(self.items) - len(excluded)
        scores: dict[str, float] = defaultdict(float)
        for word in sorted({w for k in owners for w in self.words[k]}):
            hits = self.postings[word] - excluded
            if hits:
                weight = math.log(1 + size / len(hits))
                for k in hits:
                    scores[k] += weight
        result: list[Chunk] = []
        for k in sorted(scores, key=lambda x: (-scores[x], self.positions[x])):
            if scores[k] <= 2:
                break
            if self.count(encoded([*result, self.items[k]])) <= 4000:
                result.append(self.items[k])
        return {str(s["id"]) for s in result}

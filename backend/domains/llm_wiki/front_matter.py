"""Deterministic detection of non-substantive book front matter and back matter."""
from __future__ import annotations

from collections import defaultdict
from collections.abc import Set
import re
import unicodedata

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

COVER_REASON = "Non-substantive cover or title page omitted automatically."

_TOC_HEADING = re.compile(
    r"^(?:table\s+of\s+contents|contents|sommaire|table\s+des\s+matieres|"
    r"indice(?:\s+general|\s+de\s+contenidos)?|index(?:\s+general)?|"
    r"sumario|sumari|contenidos?|continguts?)\b",
    re.I,
)
_COPYRIGHT_MARKER = re.compile(
    r"\b(?:isbn(?:-1[03])?|issn|deposito\s+legal|diposit\s+legal|copyright|"
    r"all\s+rights\s+reserved|todos\s+los\s+derechos\s+reservados|"
    r"tots\s+els\s+drets\s+reservats|tous\s+droits\s+reserves|"
    r"primera\s+edicion|primera\s+edicio|first\s+(?:published|edition)|"
    r"impreso\s+en|impres\s+a|printed\s+in|edicion\s+en\s+formato\s+digital|"
    r"editorial\s+planeta|penguin\s+random\s+house)\b|©",
    re.I,
)
_DEDICATION_HEADING = re.compile(
    r"^(?:dedicatoria|dedication|dedicace|"
    r"dedico\s+(?:este|aquest)\s+(?:libro|llibre)|"
    r"dedicado\s+a|dedicat\s+a|dedicated\s+to|"
    r"para\s+[\w\s,.'-]{1,60}[.:!]?$|a\s+[\w\s,.'-]{1,60}[.:!]?$)",
    re.I,
)
_ACKNOWLEDGEMENTS_HEADING = re.compile(
    r"^(?:agradecimientos|agraiments|acknowledgements?|remerciements?)\b",
    re.I,
)
_COLOPHON_HEADING = re.compile(
    r"^(?:colofon|colofo|colophon|creditos|credits|sobre\s+el\s+autor|"
    r"sobre\s+la\s+autora|sobre\s+l['’]?autor|about\s+the\s+author|"
    r"indice\s+(?:analitico|alfabetico|de\s+materias|onomastico)|"
    r"index\s+(?:analitic|alfabetic|de\s+materies)|subject\s+index)\b",
    re.I,
)
_TOC_ENTRY = re.compile(r"(?:\.{2,}\s*\d+\b|\b(?:portada|portadilla|dedicatoria|indice|prologo|introduccion|epilogo|capitulo|capitol|chapter|parte|part)\b)", re.I)
_SENTENCE_END = re.compile(r"[.!?](?:\s|$)")


def _fold(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    ascii_text = "".join(ch for ch in normalized if not unicodedata.combining(ch))
    return " ".join(ascii_text.split()).strip()


def _page_number(segment: dict[str, object]) -> int:
    page = record(segment.get("locator")).get("page")
    return page if type(page) is int and page > 0 else 0


def _section_title(segments: list[dict[str, object]]) -> str:
    for segment in segments:
        section = str(record(segment.get("locator")).get("section") or "").strip()
        if section:
            return _fold(section)
    return ""


def _classify_front_or_back(
    texts: list[str], combined: str, first: str, section: str, sentence_count: int,
) -> str | None:
    total_chars = len(combined)
    toc_hits = sum(1 for t in texts if _TOC_ENTRY.search(t))
    if sentence_count == 0 and toc_hits >= 2 and (
        _TOC_HEADING.fullmatch(first) or _TOC_HEADING.fullmatch(section)
        or (len(texts) >= 4 and toc_hits >= max(3, len(texts) // 2))
    ):
        return "Non-substantive table of contents omitted automatically."
    if _COPYRIGHT_MARKER.search(combined) and total_chars < 2200 and all(
        _COPYRIGHT_MARKER.search(t) or not _SENTENCE_END.search(t) for t in texts
    ):
        return "Non-substantive publication and copyright metadata omitted automatically."
    if sentence_count <= 1 and total_chars < 500:
        if _ACKNOWLEDGEMENTS_HEADING.search(first) or _ACKNOWLEDGEMENTS_HEADING.search(section):
            return "Non-substantive acknowledgements omitted automatically."
        if _COLOPHON_HEADING.search(first) or _COLOPHON_HEADING.search(section):
            return "Non-substantive editorial or colophon metadata omitted automatically."
    return None


def _classify_page(
    page_number: int,
    total_pages: int,
    body_segments: list[dict[str, object]],
    *,
    in_front_zone: bool,
    in_back_zone: bool,
) -> str | None:
    if not body_segments:
        return "Non-substantive recurring margin or blank page omitted automatically."
    texts = [t for s in body_segments if (t := _fold(str(s.get("text") or "")))]
    if not texts:
        return "Non-substantive blank or decorative page omitted automatically."
    combined = " ".join(texts)
    first, section = texts[0], _section_title(body_segments)
    sentence_count = len(_SENTENCE_END.findall(combined))

    if any(record(s.get("locator")).get("requires_visual_review")
           or record(s.get("locator")).get("block") in {"table", "diagram"} for s in body_segments):
        return None
    if re.search(r"\d(?:[.,]\d+)?\s*(?:%|‰|[mµk]?g\b|ml\b)|[≤≥±=]", combined, re.I):
        return None
    # A short preface, quotation or mixed page needs semantic triage, even
    # when it shares a page with copyright, a dedication or the contents.
    if opening_roles([{"segments": body_segments}]) or any(_QUOTE.match(t) for t in texts):
        if not (_TOC_HEADING.fullmatch(first) and sentence_count == 0):
            return None
    if in_front_zone or in_back_zone:
        if shared := _classify_front_or_back(texts, combined, first, section, sentence_count):
            return shared
    if not in_front_zone:
        return None
    if (_DEDICATION_HEADING.search(first) or _DEDICATION_HEADING.search(section)) and (
        len(combined) < 320 and sentence_count <= 1 and not re.match(r"^(?:a|para)\s", first, re.I)
    ):
        return "Non-substantive dedication omitted automatically."
    if page_number <= 4 and total_pages >= 8 and len(combined) < 320 and sentence_count == 0 and len(texts) >= 2:
        return COVER_REASON
    return None


def _origin_pages(chunks: list[dict[str, object]]) -> dict[str, dict[int, list[dict[str, object]]]]:
    by_origin: dict[str, dict[int, list[dict[str, object]]]] = defaultdict(lambda: defaultdict(list))
    for chunk in chunks:
        origin = str(chunk.get("origin_id") or "")
        if not origin:
            continue
        for raw in records(chunk.get("segments")):
            segment = {**raw, "origin_label": chunk.get("origin_label", "")}
            if page := _page_number(segment):
                by_origin[origin][page].append(segment)
    return by_origin


def _omitted_pages_for_origin(
    pages: dict[int, list[dict[str, object]]],
    running_margins: Set[str],
) -> dict[int, str]:
    if len(pages) < 6:
        return {}
    max_page = max(pages)
    front_limit = min(20, max(6, max_page // 5))
    back_start = max(front_limit + 1, max_page - min(10, max(3, max_page // 10)))
    front_active = True
    omitted: dict[int, str] = {}
    for page_number in sorted(pages):
        in_front = front_active and page_number <= front_limit
        in_back = page_number >= back_start
        if not (in_front or in_back):
            continue
        body = [s for s in pages[page_number] if segment_source_key(s) not in running_margins]
        reason = _classify_page(page_number, max_page, body, in_front_zone=in_front, in_back_zone=in_back)
        if reason is not None:
            omitted[page_number] = reason
        elif in_front and page_number >= 2:
            front_active = False
    return omitted


def _chunk_omission_reason(chunk: dict[str, object], omitted_pages: dict[tuple[str, int], str]) -> str | None:
    origin = str(chunk.get("origin_id") or "")
    segments = records(chunk.get("segments"))
    if not origin or not segments:
        return None
    reasons: list[str] = []
    for segment in segments:
        page = _page_number(segment)
        reason = omitted_pages.get((origin, page)) if page else None
        if reason is None:
            return None
        if reason not in reasons:
            reasons.append(reason)
    return reasons[0] if reasons else None


def classify_non_substantive_chunks(
    chunks: list[dict[str, object]],
    *,
    running_margins: Set[str] = frozenset(),
) -> dict[str, str]:
    """Identify chunks consisting solely of non-substantive book front/back matter.

    Returns a mapping ``chunk_id -> omission_reason`` for chunks that can be
    settled locally with zero AI calls while preserving exact chunk identities
    and coverage records.
    """
    omitted_pages: dict[tuple[str, int], str] = {
        (origin, page): reason
        for origin, pages in _origin_pages(chunks).items()
        for page, reason in _omitted_pages_for_origin(pages, running_margins).items()
    }
    if not omitted_pages:
        return {}
    return {
        str(chunk["id"]): reason
        for chunk in chunks
        if (reason := _chunk_omission_reason(chunk, omitted_pages)) is not None
    }


def build_omitted_chunk_plan(chunk: dict[str, object], reason: str) -> dict[str, object]:
    """Create a schema-valid zero-note plan for a locally omitted front/back-matter chunk."""
    segments = [
        {**segment, "origin_label": chunk.get("origin_label", "")}
        for segment in records(chunk.get("segments"))
    ]
    return {
        "notes": [],
        "coverage": [{"segment_id": segment["id"], "reason": reason} for segment in segments],
        "warnings": [],
        "evidence_segments": segments,
    }


_OPENING = re.compile(
    r"^(?:(?:[ivxlcdm]+|\d+)[.\s]+)?(?:proleg|prologo|prologue|prefaci|prefacio|preface|foreword|"
    r"avant[- ]propos|preliminars?|introduccio|introduccion|introduction|presentacio|presentacion|"
    r"nota (?:del|dels|de los|de l)|translator.s note|epigraf|epigrafe|epigraph|exergue)\b", re.I)
_QUOTE = re.compile(r'^[«“"‘„].+?[»”"’](?:\s*[-—–]?\s*.{0,90})?$', re.S)


def opening_index(chunks: list[dict[str, object]]) -> dict[tuple[str, int], str]:
    """Route possible paratext to the existing interpretation, never suppress it by position."""
    from backend.domains.llm_wiki.source_structure import section_path

    roles = {}
    continuation: tuple[str, int] | None = None
    for chunk in chunks:
        unheaded = False
        for offset, segment in enumerate(records(chunk.get("segments"))):
            key = (str(chunk.get("id")), offset)
            text = _fold(str(segment.get("text", "")))
            titles = [_fold(str(node["title"])) for node in section_path(segment.get("locator"))]
            page = _page_number(segment)
            order = segment.get("order")
            here = (str(chunk.get("origin_id")), page)
            unheaded = not titles and (unheaded or continuation == here)
            if _OPENING.match(text) or any(_OPENING.match(t) for t in titles):
                unheaded = not titles
                roles[key] = "opening"
            elif (page or (order if type(order) is int else 1)) <= 12 and _QUOTE.match(text):
                roles[key] = "possible epigraph"
            elif unheaded:
                roles[key] = "opening context"
            continuation = here if unheaded and page else None
    return roles


def opening_roles(chunks: list[dict[str, object]], *,
                  index: dict[tuple[str, int], str] | None = None) -> dict[str, str]:
    roles = index if index is not None else opening_index(chunks)
    keys = ((str(c.get("id")), i) for c in chunks for i, _ in enumerate(records(c.get("segments"))))
    return {f"passage_{i}": roles[k] for i, k in enumerate(keys, 1) if k in roles}


_DEFERRED = re.compile(
    r"\b(?:later|elsewhere|redundant|repetit\w*|reiter\w*|duplicate\w*|mes endavant|mes tard|"
    r"mas adelante|despues|posteri\w*|plus loin|plus tard|repetid\w*|duplicad\w*)\b", re.I)


def unverified_deferral(opening: bool, reason: object) -> bool:
    """A promise of coverage elsewhere is not evidence that a substantive idea survived."""
    return opening and bool(_DEFERRED.search(_fold(str(reason))))


def omitted_cover_ids(chunk: dict[str, object], plan: dict[str, object]) -> set[str]:
    """Only exempt first-page cover segments, even when later pages share a plan."""
    if chunk.get("kind") != "pdf" or plan.get("notes") != []:
        return set()
    covered = {str(row["segment_id"]) for row in records(plan.get("coverage"))
               if row.get("reason") == COVER_REASON and row.get("segment_id")}
    return {str(s["id"]) for s in records(chunk.get("segments"))
            if _page_number(s) == 1 and str(s.get("id")) in covered}


def exclude_cover_audits(chunks: list[dict[str, object]], state: dict[str, object]) -> None:
    """Remove obsolete sampling obligations from a working copy, never the saved job."""
    from backend.domains.llm_wiki.review_selection import passage_occurrence

    pending = record(state.get("pending_audits"))
    if not pending:
        return
    plans = record(state.get("plans"))
    covers = {passage_occurrence(chunk, segment) for chunk in chunks
              if (ids := omitted_cover_ids(chunk, record(plans.get(str(chunk["id"])))))
              for segment in records(chunk.get("segments")) if str(segment["id"]) in ids}
    if covers:
        state["pending_audits"] = {key: value for key, value in pending.items() if key not in covers}

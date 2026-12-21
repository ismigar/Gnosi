"""Private offline experiment. Select intact sentences, never publish or generate new claims."""
from __future__ import annotations

from pathlib import Path
import re
import unicodedata

from backend.domains.llm_wiki import synthesis_grounding as grounding
from backend.domains.llm_wiki.claim_alignment import terms
from backend.domains.llm_wiki.claim_final import check_final_notes
from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.domains.llm_wiki.reading_language import AUTO, reading_language
from backend.domains.llm_wiki.reading_quality import prose_issues
from backend.services.reading_edition import revalidate
from backend.services.reading_local_trial import Row, _groups, _spans
from backend.services.reading_offline_trial import trial_origin
from backend.services.reading_receipt_letters import restore_letter
from backend.services.reading_receipt_sources import _attributions, verify_attributions


def words(text: str) -> set[str]:
    """Retrieval only. Keep original strings for evidence and all final checks."""
    clean = unicodedata.normalize("NFKD", text.replace("\x02", "").replace("\u00ad", ""))
    clean = "".join(c for c in clean if not unicodedata.combining(c))
    return {w[:5] for w in terms(clean) if len(w) >= 4}


def _aligned(text: str, pool: list[Row]) -> str:
    """Use the verbatim source for equivalent typography or intact paired additions."""
    def key(value: str) -> str:
        value = unicodedata.normalize("NFC", value).replace("’", "'")
        return " ".join(value.split())
    def additive(value: str) -> str:
        for start, end, conjunction in (
            ("no només", "sinó també", "i"), ("no sólo", "sino también", "y"),
            ("no solo", "sino también", "y"), ("not only", "but also", "and"),
        ):
            value = re.sub(rf"\b{start} ([^,.;!?]+),? {end} (?=\w)", rf"\1 {conjunction} ", value)
        return value
    matches = [x["quote"] for x in pool if additive(key(x["quote"])) == key(text)]
    return matches[0] if len(matches) == 1 else text


def _match(text: str, pool: list[Row]) -> list[Row]:
    tokens = words(text)
    ranked = sorted(pool, key=lambda x: -len(words(x["quote"]) & tokens))
    if not tokens or not ranked:
        return []
    chosen: list[Row] = []
    missing = tokens.copy()
    for item in ranked:
        common = words(item["quote"]) & missing
        if not common:
            continue
        chosen.append(item)
        missing -= common
        if len(chosen) == 3:
            break
    if len(tokens - missing) < min(2, len(tokens)) or len(missing) > len(tokens) * .75:
        return []
    if not grounding.supported_saved(text, [dict(body_md="", citations=chosen)]):
        return []
    return chosen


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ])", text.strip())
            if s.endswith((".", "!", "?")) and len(s.split()) >= 5]


_DEPENDENT = re.compile(
    r"^(?:Tanmateix|Alhora|Aquests?|Aquesta|Aquestes|Això|Ell[as]?|Li|En canvi|Per això|"
    r"En aquests|En aquestes|Quan els|Tot i reconèixer|També inicia|El text presenta aquest\w*|El relat presenta aquest\w*)\b"
)
_ANCHOR = re.compile(r"\b[A-ZÀ-Þ]\w+ [A-ZÀ-Þ]\w+|[«“]|\b(?:possible|potser|com si|sembla|segons)\b")
_BOUNDARY = re.compile(r"\b(?:passatge|fragment|pàgina) (?:següent|anterior)\b", re.I)


def _similar(left: Row, right: Row) -> bool:
    a, b = words(left["text"]), words(right["text"])
    shared = len(a & b) / max(1, min(len(a), len(b)))
    overlap = any(x["page"] == y["page"] and (x["quote"] in y["quote"] or y["quote"] in x["quote"])
                  for x in left["citations"] for y in right["citations"])
    return shared >= .5 or (overlap and shared >= .28)


def _options(c: Row, pages: set[int]) -> list[Row]:
    options = []
    # Keep even short intervening sentences as boundaries for dependent clauses.
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ])", c["body"].strip())
    for i, sentence in enumerate(sentences):
        if not _sentences(sentence) or not sentence[0].isupper() or _DEPENDENT.match(sentence) or _BOUNDARY.search(sentence):
            continue
        block = [sentence]
        if (i + 1 < len(sentences) and _sentences(sentences[i+1])
                and _DEPENDENT.match(sentences[i+1]) and not _BOUNDARY.search(sentences[i+1])):
            block.append(sentences[i+1])
        for length in range(len(block), 0, -1):
            lines = [_aligned(line, c["pool"]) for line in block[:length]]
            text = " ".join(lines)
            if prose_issues(dict(title=c["title"], body_md=text), c["pool"], "ca"):
                continue
            if c["source"] == "original":
                matches = [[span for span in c["pool"] if span["quote"].count(line) == 1] for line in lines]
                if any(len(group) != 1 for group in matches):
                    continue
            else:
                matches = [_match(line, c["pool"]) for line in lines]
            if not all(matches):
                continue
            links = [link for group in matches for link in group]
            if c["source"] == "original" and length == 1:
                continue
            if any(x["page"] in pages for x in links):
                options.append(dict(text=text, citations=links, source=c["source"], ordinal=i))
    return options


def _pick(candidates: list[Row], evidence: list[Row], pages: set[int], *, recover: bool = False) -> list[Row]:
    options = [item for c in candidates for item in _options(c, pages)]
    themes = set().union(*(words(c["body"]) for c in candidates if str(c["source"]).startswith("summary-")))
    selected: list[Row] = []
    covered: set[str] = set()
    while options and len(selected) < 5:
        def score(item: Row) -> float:
            tokens = words(item["text"])
            hits = tokens & set().union(*(words(c["quote"]) for c in item["citations"]))
            detailed = bool(_ANCHOR.search(item["text"]))
            relevance = len((tokens - covered) & themes) / max(1, len(tokens))
            protected = recover and re.search(
                r"\b(?:però|tanmateix|excepte|rebutja|només si|en canvi|malgrat|tot i|sempre que)\b", item["text"], re.I)
            weight = 1 + .7 * bool(protected) + .6 * detailed + .4 * relevance
            gain = len(hits - covered) + len(tokens - covered) * .3
            return float(weight * gain / (len(tokens) + 6) ** .65)
        best = max(options, key=score)
        options.remove(best)
        tokens = words(best["text"])
        if any(_similar(best, x) for x in selected):
            continue
        if len(tokens - covered) < 2:
            continue
        trial = selected + [best]
        probe: Row = dict(title="", body_md=" ".join(x["text"] for x in trial),
                     citations=[c for x in trial for c in x["citations"]])
        check_final_notes([probe], [], "ca")
        if probe.get("review_status") or not grounding.supported_saved(probe["body_md"], [probe]):
            continue
        selected.append(best)
        covered |= tokens
    # Do not keep a detached aside merely because it was printed on the same page.
    related = [item for item in selected if any(
        item is not other and words(item["text"]) & words(other["text"]) for other in selected)]
    if len(related) >= 2 and pages <= {c["page"] for item in related for c in item["citations"]}:
        selected = related
    return sorted(selected, key=lambda x: (x["citations"][0]["page"], next(
        (i for i, c in enumerate(evidence) if x["citations"][0]["quote"] in c["quote"]), len(evidence)), x["ordinal"]))


def _pool(ids: list[int], evidence: list[Row]) -> list[Row]:
    if not ids or any(type(i) is not int or not 1 <= i <= len(evidence) for i in ids):
        raise ValueError("Invalid source index")
    return [evidence[i-1] for i in sorted(set(ids))]


def _summary(answers: list[Row], evidence: list[Row], edits: list[Row]) -> tuple[Row, list[Row]]:
    findings: list[Row] = []
    support = []
    lines = []
    number = 0
    accepted: list[Row] = []
    for part in ("summary", "thesis"):
        if part == "thesis":
            lines.append("<resource-thesis>")
        picked: list[Row] = []
        for answer in answers:
            for item in answer[part]:
                text = item["text"].strip()
                links = _match(text, _pool(item["ids"], evidence))
                if not links or len(grounding._pieces(text)[1]) != 1:
                    continue
                if any(len(words(text) & words(x["text"])) >= .6 * min(len(words(text)), len(words(x["text"])))
                       for x in picked):
                    continue
                trial = [*accepted, dict(text=text, links=links)]
                extra = [c for x in trial for c in x["links"]]
                if not all(grounding.supported_saved(x["text"], [*edits, dict(citations=extra)]) for x in trial):
                    continue
                if any(not grounding.supported_saved(e["body_md"], [dict(e, citations=e["citations"] +
                           [c for c in extra if c["page"] in e["pages"]])]) for e in edits):
                    continue
                if len(picked) < 4:
                    picked.append(trial[-1])
                    accepted.append(trial[-1])
        for row in sorted(picked[:4], key=lambda x: evidence.index(x["links"][0])):
            lines.append(row["text"])
            number += 1
            for link in row["links"]:
                if link not in findings:
                    findings.append(link)
                support.append(dict(sentence=number, finding=findings.index(link)+1))
                if not any(link in e["citations"] for e in edits):
                    owner = next((e for e in edits if link["page"] in e["pages"]), None)
                    if owner:
                        owner["citations"].append(link)
    lines.append("</resource-thesis>")
    return dict(summary="\n".join(lines), support=support), findings


def _group_candidates(group: Row, pages: set[int], answers: list[Row], evidence: list[Row],
                      plan: Row, backup: list[Row], language: str) -> list[Row]:
    candidates = []
    for j, answer in enumerate(answers):
        for note in answer["notes"]:
            if note["page"] in pages:
                candidates.append(dict(title=note["title"], body=note["body"], source=f"review-{j}",
                                       pool=_pool(note["ids"], evidence)))
        for sentence in answer["summary"]:
            linked = _pool(sentence["ids"], evidence)
            if {x["page"] for x in linked} <= pages:
                candidates.append(dict(title="", body=sentence["text"], source=f"summary-{j}", pool=linked))
    for label, drafts in (("draft", plan["notes"]), ("alternate", backup)):
        for pos, draft in enumerate(drafts, 1):
            pool = [dict(page=s["locator"]["page"], quote=c["quote"]) for s in group["segments"]
                    for c in draft["citations"] if c["segment_id"] == s["id"] and s["text"].count(c["quote"]) == 1]
            if pool:
                candidates.append(dict(title=draft["title"], body=draft["body_md"],
                                       source=f"{label}-{pos}", pool=pool))
    if language == "ca":
        for segment in group["segments"]:
            pool = [x for x in evidence if x["page"] == segment["locator"]["page"]]
            candidates.append(dict(title="", body=segment["text"], source="original", pool=pool))
    return candidates


def _prefer_supported_titles(edits: list[Row], answers: list[Row]) -> None:
    for edit in edits:
        titles = [n["title"] for a in answers for n in a["notes"] if n["page"] in edit["pages"]]
        for title in sorted(titles, key=len):
            if _match(title, edit["citations"]) and grounding.supported_saved(title, [edit]):
                edit["title"] = title
                break


def run_receipts(origin: Row, pdf: Path, digest: str, extraction: Row, answers: list[Row], *,
                 alternate: Row | None = None, archived_summary: str = "", recover: bool = False) -> Row:
    trial_origin(origin, pdf, digest)
    plan, groups = _groups(origin, extraction)
    evidence = [dict(page=x["page"], quote=x["quote"]) for s in origin["segments"] for x in _spans(s)]
    if archived_summary:
        prose, _, thesis = archived_summary.partition("<resource-thesis>")
        ids = list(range(1, len(evidence) + 1))
        answers = [*answers, dict(notes=[], summary=[dict(text=t, ids=ids) for t in _sentences(prose)],
                                 thesis=[dict(text=t, ids=ids) for t in thesis.partition("</resource-thesis>")[0]
                                         .strip().splitlines() if t.strip()])]
    language = reading_language(AUTO, [origin], {})
    backup = _groups(origin, alternate)[0]["notes"] if alternate else []
    edits = []
    issues = []
    for group in groups:
        pages = {s["locator"]["page"] for s in group["segments"]}
        positions = group["replaces"]
        candidates = _group_candidates(group, pages, answers, evidence, plan, backup, language)
        picks = _pick(candidates, evidence, pages, recover=recover)
        citations = []
        for pick in picks:
            for link in pick["citations"]:
                if link not in citations:
                    citations.append(link)
        if not picks or not pages <= {x["page"] for x in citations}:
            issues.append("Incomplete passage evidence")
        excerpts = _attributions(candidates, picks, pages)
        body = " ".join(x["text"] for x in picks)
        titles = sorted((c["title"] for c in candidates if c["title"]),
                        key=lambda t: (len(t) > 65, -len(words(t) & words(body))))
        title = next((t for t in titles if _match(t, citations)), titles[0])
        edits.append(dict(title=title, body_md=body, citations=citations, replaces=positions,
                          reason="Selection from archived responses", pages=sorted(pages), selected=picks, attributions=excerpts))
    answer, findings = _summary(answers, evidence, edits)
    _prefer_supported_titles(edits, answers)
    edits = [restore_letter(edit, answers, evidence) for edit in edits]
    if recover:
        from backend.services.reading_receipt_recovery import recover_context, voice_transitions
        recover_context(edits, origin, answers)
        voice_transitions(edits, origin)
    if not answer["summary"].partition("<resource-thesis>")[0].strip():
        issues.append("Missing summary")
    if language != AUTO and mismatched_fields({"body_md": answer["summary"].partition("<resource-thesis>")[2]}, language):
        issues.append("Thesis language")
    if mismatched_fields({"body_md": answer["summary"].partition("<resource-thesis>")[0]}, "ca"):
        issues.append("Summary language")
    coverage = [dict(segment_id=s["id"], reason=e["title"])
                for e, group in zip(edits, groups) for s in group["segments"]]
    edition = dict(plan_hash=canonical_hash(plan), origin_hash=canonical_hash(origin), pdf_sha256=digest,
                   edits=edits, answer=answer, findings=findings, coverage=coverage)
    result = dict(edition=edition, issues=issues, automatic_approval=False,
                  inputs=canonical_hash([origin, digest, extraction, answers, alternate, archived_summary]))
    try:
        verify_attributions(edits, origin, pdf, digest)
        checks = revalidate(plan, edition, origin, pdf, digest, "ca")
    except ValueError as exc:
        issues.append(str(exc))
    else:
        result["checks"] = checks
        issues.extend(checks["issues"])
        if any(n.get("review_status") == "pending" or mismatched_fields(n, "ca") for n in checks["notes"]):
            issues.append("Pending or wrong note language")
    return result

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


def _pick(candidates: list[Row], evidence: list[Row], pages: set[int]) -> list[Row]:
    options = []
    for c in candidates:
        for i, sentence in enumerate(_sentences(c["body"])):
            sentence = _aligned(sentence, c["pool"])
            if re.match(r"^(?:Tanmateix|Alhora|Aquests?|Aquesta|Aquestes|Això|Ell[as]?|Li|En canvi)\b", sentence):
                continue
            if prose_issues(dict(title=c["title"], body_md=sentence), c["pool"], "ca"):
                continue
            links = _match(sentence, c["pool"])
            if not links or not any(x["page"] in pages for x in links):
                continue
            options.append(dict(text=sentence, citations=links, source=c["source"], ordinal=i))
    selected: list[Row] = []
    covered: set[str] = set()
    while options and len(selected) < 5:
        def score(item: Row) -> float:
            tokens = words(item["text"])
            hits = tokens & set().union(*(words(c["quote"]) for c in item["citations"]))
            detailed = bool(re.search(r"\b[A-ZÀ-Þ]\w+ [A-ZÀ-Þ]\w+|[«“]|\b(?:possible|potser|com si|sembla|segons)\b", item["text"]))
            return (1 + .6 * detailed) * (len(hits - covered) + len(tokens - covered) * .3) / (len(tokens) + 6) ** .65
        best = max(options, key=score)
        options.remove(best)
        tokens = words(best["text"])
        if any(len(tokens & words(x["text"])) >= .55 * min(len(tokens), len(words(x["text"]))) for x in selected):
            continue
        if any(set(c["quote"] for c in best["citations"]) <= set(c["quote"] for c in x["citations"])
               and len(tokens & words(x["text"])) >= .35 * len(tokens) for x in selected):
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


def run_receipts(origin: Row, pdf: Path, digest: str, extraction: Row, answers: list[Row], *,
                 alternate: Row | None = None, archived_summary: str = "") -> Row:
    trial_origin(origin, pdf, digest)
    plan, groups = _groups(origin, extraction)
    evidence = [dict(page=x["page"], quote=x["quote"]) for s in origin["segments"] for x in _spans(s)]
    if archived_summary:
        prose, _, thesis = archived_summary.partition("<resource-thesis>")
        ids = list(range(1, len(evidence) + 1))
        answers = [*answers, dict(notes=[], summary=[dict(text=t, ids=ids) for t in _sentences(prose)],
                                 thesis=[dict(text=t, ids=ids) for t in thesis.partition("</resource-thesis>")[0]
                                         .strip().splitlines() if t.strip()])]
    backup = _groups(origin, alternate)[0]["notes"] if alternate else []
    edits = []
    issues = []
    for group in groups:
        pages = {s["locator"]["page"] for s in group["segments"]}
        positions = group["replaces"]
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
        for pos in positions:
            draft = plan["notes"][pos-1]
            pool = [dict(page=s["locator"]["page"], quote=c["quote"]) for s in group["segments"]
                    for c in draft["citations"] if c["segment_id"] == s["id"] and s["text"].count(c["quote"]) == 1]
            candidates.append(dict(title=draft["title"], body=draft["body_md"], source=f"draft-{pos}", pool=pool))
        picks = _pick(candidates, evidence, pages)
        if not picks and backup:
            fallback = []
            for pos, draft in enumerate(backup, 1):
                pool = [dict(page=s["locator"]["page"], quote=c["quote"]) for s in group["segments"]
                        for c in draft["citations"] if c["segment_id"] == s["id"] and s["text"].count(c["quote"]) == 1]
                if pool:
                    fallback.append(dict(title=draft["title"], body=draft["body_md"],
                                         source=f"alternate-{pos}", pool=pool))
            picks = _pick(fallback, evidence, pages)
            candidates.extend(fallback)
        citations = []
        for pick in picks:
            for link in pick["citations"]:
                if link not in citations:
                    citations.append(link)
        if not picks or not pages <= {x["page"] for x in citations}:
            issues.append("Incomplete passage evidence")
        body = " ".join(x["text"] for x in picks)
        titles = sorted((c["title"] for c in candidates if c["title"]),
                        key=lambda t: (len(t) > 65, -len(words(t) & words(body))))
        title = next((t for t in titles if _match(t, citations)), titles[0])
        edits.append(dict(title=title, body_md=body, citations=citations, replaces=positions,
                          reason="Selection from archived responses", pages=sorted(pages), selected=picks))
    answer, findings = _summary(answers, evidence, edits)
    for edit in edits:
        titles = [n["title"] for a in answers for n in a["notes"] if n["page"] in edit["pages"]]
        for title in sorted(titles, key=len):
            if _match(title, edit["citations"]) and grounding.supported_saved(title, [edit]):
                edit["title"] = title
                break
    if not answer["summary"].partition("<resource-thesis>")[0].strip():
        issues.append("Missing summary")
    language = reading_language(AUTO, [origin], {})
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
        checks = revalidate(plan, edition, origin, pdf, digest, "ca")
    except ValueError as exc:
        issues.append(str(exc))
    else:
        result["checks"] = checks
        issues.extend(checks["issues"])
        if any(n.get("review_status") == "pending" or mismatched_fields(n, "ca") for n in checks["notes"]):
            issues.append("Pending or wrong note language")
    return result

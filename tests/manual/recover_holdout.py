"""Private, network-disabled recovery. Keep the frozen trial and all review flags."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from backend.services.reading_local_model import offline
from backend.services.reading_local_trial import _decode, _groups, _spans
from backend.services.reading_receipt_recovery import reconcile
from backend.services.reading_receipt_sources import verify_attributions
from backend.services.reading_receipt_trial import _summary, run_receipts, words
from calibrate_semantic_review import fingerprint, read
from quater_selection import sentences
from replay_holdout35 import ROOT, INPUTS, EXPECTED, reproduce
from replay_unseen_reading import normalize, passages_for
from semantic_receipts import validate


def clean(answer, evidence):
    """Recognize pre-punctuation references only with matching structured evidence."""
    data = normalize(answer, evidence)
    marker = re.compile(r" +\[([0-9]+(?:, *[0-9]+)*)\](?=[.!?])")
    for field in ("notes", "summary", "thesis"):
        key = "body" if field == "notes" else "text"
        for item in data[field]:
            text = item[key]
            hits = marker.findall(text)
            if (len(hits) > 1 or any("," in hit for hit in hits)) and {
                int(v) for hit in hits for v in hit.split(",")
            } == set(item["ids"]):
                item[key] = marker.sub("", text)
    return data


def unpack(primary, evidence, pages):
    """Move duplicate page drafts to alternatives without changing evidence IDs."""
    first, extra = {}, []
    for item in primary["notes"]:
        if item == dict(page=0, title="", body="", ids=[]) and type(item["page"]) is int:
            continue
        page = item["page"]
        if type(page) is not int or page not in pages or not item["body"].strip():
            raise ValueError("Invalid draft page or body")
        if page in first:
            extra.append(item)
        else:
            first[page] = item
    if set(first) != set(pages):
        raise ValueError("Incomplete primary pages")
    answers = [clean(dict(primary, notes=list(first.values())), evidence)]
    if extra:
        answers.append(clean(dict(notes=extra, summary=[], thesis=[]), evidence))
    return answers


def restore_spacing(origin, pdf):
    """Use native word spacing only when every evidence ID retains all characters."""
    from contextlib import closing
    import pypdfium2 as pdfium
    from backend.domains.llm_wiki.origins import finalize_origin

    segments = []
    with closing(pdfium.PdfDocument(pdf)) as doc:
        for seg in origin["segments"]:
            with closing(doc[seg["locator"]["page"]-1]) as page, closing(page.get_textpage()) as tp:
                text = " ".join(tp.get_text_bounded().replace("\x02", "\xad").split())
            old = seg["text"]
            def stream(value):
                return "".join(value.split())
            def spans(value):
                return [stream(x["quote"]) for x in _spans(dict(seg, text=value))]
            if (len(old.split()) > 1.1 * len(text.split()) and stream(old) == stream(text)
                    and spans(old) == spans(text)):
                old = text
            segments.append(dict(text=old, locator=seg["locator"]))
    return finalize_origin(dict(kind="pdf", label="Book", input_order=0, segments=segments))


def prepare(k, row, origin, raw):
    spans = [x for s in origin["segments"] for x in _spans(s)]
    pages = [s["locator"]["page"] for s in origin["segments"]]
    answers = unpack(_decode(raw[k+".raw"]["text"]), spans, pages)
    for prefix in ("review-", "thesis-"):
        name = prefix+k+".raw"
        if name in raw:
            answers.append(clean(_decode(raw[name]["text"]), spans))
    pdf, sha = Path(row["pdf"]), row["sha256"]
    source, answers = reconcile(origin, pdf, sha, answers)
    source = restore_spacing(source, pdf)
    extraction = passages_for(source, answers)
    plan = _groups(source, extraction)[0]
    base = run_receipts(source, pdf, sha, extraction, answers, recover=True)
    base["source"] = source
    edition = base["edition"]

    verify_attributions(edition["edits"], source, pdf, sha)
    return base, plan, answers


def complete(base, answers, blocked=()):
    """Offer intact paid note sentences and short original thesis evidence as fallbacks."""
    from semantic_receipts import evidence
    ev = evidence(base)
    edition = base["edition"]
    fallback = dict(notes=[], summary=[], thesis=[])
    for edit in edition["edits"]:
        if set(edit["pages"]).intersection(blocked):
            continue
        pool = [ev.index(c)+1 for c in edit["citations"] if c in ev]
        for line in sentences(edit["body_md"]):
            if pool and 9 <= len(line.split()) <= 31 and line.endswith("."):
                fallback["summary"].append(dict(text=line, ids=pool))
    ids = {i for a in answers for item in a["thesis"] for i in item["ids"]}
    for i in sorted(ids):
        quote = ev[i-1]["quote"]
        if (8 <= len(quote.split()) <= 32 and len(quote) <= 203 and quote.endswith(".")
                and quote[0].isupper() and not re.search(r"\d|\xad|\w- |\b[A-Z]{3,}\b|\b\w+[A-Z]\b", quote)
                and not re.search(r"\b\w{1,2} \w{1,2} \w{1,2}\b", quote)):
            fallback["thesis"].append(dict(text='«'+quote+'»', ids=[i]))
    edits = deepcopy(edition["edits"])
    answer, findings = _summary([*answers, fallback], ev, edits)
    edition.update(answer=answer, findings=findings, edits=edits)


def titles(edit, answers):
    yield edit["title"]
    for answer in answers:
        for note in answer["notes"]:
            if note["page"] in edit["pages"]:
                yield note["title"]
    for sentence in sentences(edit["body_md"]):
        lead = sentence.split(", però ")[0].rstrip(".")
        if 5 <= len(lead.split()) <= 11 and not re.search(r"[;:«»()]", lead):
            yield lead


def preserve(base, plan, row, answers, edition):
    """Retry complete paid statements with their full, original evidence group."""
    from backend.domains.llm_wiki.synthesis_grounding import supported_saved
    from semantic_receipts import evidence
    ev = evidence(base)
    changes = []
    for pos, edit in enumerate(edition["edits"]):
        if len(edit["body_md"].split()) >= 80:
            continue
        page, = edit["pages"]
        candidates = []
        prior = words(edit["body_md"])
        for ans in answers:
            for note in ans["notes"]:
                if note["page"] != page:
                    continue
                pool = [ev[i-1] for i in note["ids"]]
                if not pool or any(c["page"] != page for c in pool):
                    continue
                for line in sentences(note["body"]):
                    novel = words(line) - prior
                    if (len(novel) < 3 or not 8 <= len(line.split()) <= 38 or not line.endswith(".")
                            or re.search(r"\[|\]|^(?:Això|També|Aquest|Però|En canvi)\b", line)):
                        continue
                    if len(sentences(edit["body_md"])) > 1 and not re.search(
                            r"\b(?:però|excepte|mentre que|en canvi|només|llevat|malgrat|tot i)\b", line):
                        continue
                    if not supported_saved(line, [dict(citations=pool)]):
                        continue
                    candidates.append((len(novel), line, pool))
        for _, line, pool in sorted(candidates, key=lambda x: -x[0]):
            proposal = deepcopy(edition)
            new = proposal["edits"][pos]
            new["body_md"] += " " + line
            new.pop("selected", None)
            new["citations"].extend(c for c in pool if c not in new["citations"])
            try:
                if validate(base, proposal, row, plan)["issues"]:
                    continue
            except ValueError:
                continue
            changes.append(dict(page=page, added=line))
            edition = proposal
            break
    return edition, changes


def recover(case, row, origin, raw, frozen):
    from backend.domains.llm_wiki.claim_final import check_final_notes
    from backend.domains.llm_wiki.synthesis_grounding import supported_saved
    base, plan, answers = prepare(case, row, origin, raw)
    if "edition" in frozen:
        prior = read(ROOT / "Resultats" / (case+".json"))
        if fingerprint(prior) != frozen["edition"]:
            raise ValueError("Changed prior edition")
        edition = prior["edition"]
        old, _, thesis = edition["answer"]["summary"].partition("<resource-thesis>")
        if len(old.strip().splitlines()) < 4:
            trial = dict(base, edition=deepcopy(edition))
            complete(trial, answers, frozen["pending"])
            proposal = trial["edition"]
            new, _, revised = proposal["answer"]["summary"].partition("<resource-thesis>")
            if (thesis == revised and set(old.splitlines()) < set(new.splitlines())
                    and not validate(base, proposal, row, plan)["issues"]):
                edition = proposal
    else:
        complete(base, answers)
        edition = base["edition"]
        for edit in edition["edits"]:
            for title in dict.fromkeys(titles(edit, answers)):
                trial = dict(edit, title=title)
                check_final_notes([trial], [], "ca")
                if not trial.get("review_status") and supported_saved(title, [trial]):
                    edit["title"] = title
                    break
    checks = validate(base, edition, row, plan)
    changes = []
    if not checks["issues"]:
        edition, changes = preserve(base, plan, row, answers, edition)
        checks = validate(base, edition, row, plan)
    remaining = sorted(set(frozen.get("pending", [])) | {x["page"] for x in changes})
    if "edition" not in frozen:
        remaining = sorted(e["pages"][0] for e in edition["edits"])
    summary_changed = "edition" not in frozen or prior["edition"]["answer"] != edition["answer"]
    return dict(edition=edition, checks=checks, changes=changes, review_pages=remaining,
                summary_requires_review=summary_changed,
                previous=frozen, automatic_approval=False)


def main(out):
    from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
    sys.addaudithook(offline)
    raw = {p.name: read(p) for p in ROOT.glob("*.raw")}
    rows = read(ROOT / "inputs.json")
    origins = {k: read(Path(r["origin"])) for k, r in rows.items()}
    manifest = {k: [r["sha256"], r["language"], origins[k]] for k, r in rows.items()}
    if fingerprint([manifest, raw]) != INPUTS:
        raise ValueError("Changed inputs")
    baseline = {k: reproduce(k, r, origins[k], raw) for k, r in rows.items()}
    if fingerprint(baseline) != EXPECTED:
        raise ValueError("Frozen experiment changed")
    out.mkdir(mode=0o700)
    hashes = {}
    with whole_page_trial():
        for k, row in rows.items():
            value = recover(k, row, origins[k], raw, baseline[k])
            print(k, value["checks"]["issues"], [x["page"] for x in value["changes"]], flush=True)
            hashes[k] = fingerprint(value)
            (out / (k+".json")).write_text(json.dumps(value, ensure_ascii=False))
    (out / "freeze.json").write_text(json.dumps(hashes))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

"""Reversible, offline proposal and separate full-edition verification."""
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

from backend.domains.llm_wiki.editorial_restoration import Evidence, audit_recovery, propose
from backend.services.reading_edition import revalidate
from contrast316 import FINDINGS, fingerprint, read, replay
from relations316 import reassess


def prepare(root, paid):
    findings, reports, states = replay(paid)
    if fingerprint(findings) != FINDINGS:
        raise ValueError("Changed coverage review")
    decisions = reassess(root, paid, {})
    rows = defaultdict(list)
    for r, decision in zip(findings, decisions, strict=True):
        if (r["reading"], r["idea"], r["pos"]+1) != (decision["reading"], decision["idea"], decision["note"]):
            raise ValueError("Displaced decision")
        rows[r["reading"]].append(dict(r, diagnosis=decision["decision"]["kind"]))
    pending = {(r["reading"], r["warning"]) for r in reports if not r["retained"]}
    if len(pending) != 121:
        raise ValueError("Changed baseline")
    return rows, pending, states


def edited(data, correction):
    """Apply a supplied, source-bound correction only to the exact frozen edition."""
    edition = deepcopy(data["edition"])
    if correction and fingerprint(edition) == correction["before"]:
        edit, = [e for e in edition["edits"] if correction["old"] in e["body_md"]]
        if correction["source"] not in edit["citations"] or edit["body_md"].count(correction["old"]) != 1:
            raise ValueError("Changed correction source")
        edit.update(body_md=edit["body_md"].replace(correction["old"], correction["new"]),
                    reason=correction["reason"])
        if fingerprint(edition) != correction["after"]:
            raise ValueError("Changed correction")
    return edition


def candidates(data, origin, rows, states, correction):
    edition = edited(data, correction)
    notes = deepcopy(data["checks"]["notes"])
    tools = Evidence([origin])
    for n, edit in zip(notes, edition["edits"], strict=True):
        n["body_md"] = edit["body_md"]
    attempts, restored = [], set()
    for r in sorted(rows, key=lambda a: a["verdict"] != "partial"):
        uid, i = r["idea"], r["pos"]
        if uid in restored or states[r["reading"], uid] not in {"missing", "partial"}:
            continue
        if r["diagnosis"] != "omission":
            continue
        updated, reason = propose(notes, i, r["text"], r["source"]["quote"], tools, "ca",
                                  support=r["source"]["support"], coverage=r["verdict"])
        if updated:
            veto = audit_recovery(notes[i], updated, r["text"], r["source"]["quote"], tools)
            if veto:
                reason, updated = veto, None
        attempts.append(dict(idea=uid, pos=i, result=reason))
        if updated:
            edit = edition["edits"][i]
            notes[i] = updated
            edit["body_md"] = updated["body_md"]
            edit["reason"] = "Source-bound coverage repair"
            edit["citations"] = [dict(page=c["locator"]["page"], quote=c["quote"]) for c in updated["citations"]]
            restored.add(uid)
    return edition, attempts


def verify(data, edition, origin, pdf):
    plan = read(Path("Etapa-3.15/Plans") / (data["edition"]["plan_hash"] + ".json"))
    from backend.domains.llm_wiki.parallel_contrast import bilingual_trial
    from backend.domains.llm_wiki.pdf_quote_matching import whole_page_trial
    from backend.domains.llm_wiki.running_head import verified_heading
    from backend.domains.llm_wiki.note_language import mismatched_fields
    from backend.domains.llm_wiki.resource_thesis import extract
    from backend.services.reading_receipt_sources import verify_attributions

    digest = data["edition"]["pdf_sha256"]
    source = dict(origin, _annotation_pdf_path=str(pdf), _annotation_pdf_sha256=digest)
    heads = [h for n in data["checks"]["notes"] if (h := verified_heading(n, [source]))]
    with whole_page_trial(), bilingual_trial(heads):
        verify_attributions(edition["edits"], origin, pdf, digest)
        result = revalidate(plan, edition, origin, pdf, digest, "ca")
    if any(n.get("review_status") == "pending" or mismatched_fields(n, "ca") for n in result["notes"]):
        result["issues"].append("pending or wrong language")
    if edition["answer"] != data["edition"]["answer"] or len(extract(edition["answer"]["summary"])) != 4:
        result["issues"].append("changed or invalid synthesis")
    if result["edition_hash"] != fingerprint(edition) or result["automatic_approval"]:
        raise ValueError("Unbound validation")
    return result


def reconcile(rows, pending, data, candidate, checks, attempts):
    """Report source-backed recovery separately from a new editorial approval."""
    if (checks["issues"] or checks["automatic_approval"] or checks["edition_hash"] != fingerprint(candidate)
            or len(checks["notes"]) != len(data["checks"]["notes"])):
        raise ValueError("Unverified candidate")
    restored = {a["idea"]: a["pos"] for a in attempts if a["result"] == "proposed"}
    # An error in one destination cannot be cancelled by a positive in another.
    vetoed = {r["idea"] for r in rows if r["verdict"] in {"contradiction", "unsupported", "uncertain", "marker"}}
    retained = set()
    grouped = defaultdict(list)
    for r in rows:
        key = r["reading"], r["warning"]
        uid = r["idea"]
        note = checks["notes"][r["pos"]]
        if (uid not in vetoed and r["verdict"] == "present" and r["anchor"].strip() and r["anchor"] in note["body_md"]
                and r["source"]["support"] == "supported"):
            retained.add(uid)
        if key in pending:
            grouped[key].append(r)
    results = []
    for (reading, warning), group in grouped.items():
        gaps = []
        recovered = []
        for r in group:
            uid = r["idea"]
            if r["diagnosis"] == "scope_shift" and r["anchor"] and r["anchor"] not in checks["notes"][r["pos"]]["body_md"]:
                gaps.append(dict(idea=uid, verdict="edited_needs_audit", reasons=[]))
                continue
            if uid in retained:
                continue
            if uid in restored and uid not in vetoed:
                pos = restored[uid]
                note = checks["notes"][pos]
                if (r["source"]["support"] != "supported" or r["text"] not in note["body_md"]
                        or not any(c["quote"] == r["source"]["quote"] for c in note["citations"])):
                    raise ValueError("Missing recovery evidence")
                recovered.append(uid)
            else:
                gaps.append(dict(idea=uid, verdict=r["diagnosis"],
                                 reasons=[a["result"] for a in attempts if a["idea"] == uid]))
        results.append(dict(reading=reading, warning=warning, note=group[0]["pos"] + 1,
                            recovered=recovered, gaps=gaps, automatic_approval=False))
    return results


def new_gaps(before, after):
    """Reject lost coverage even when an edited note invalidates another receipt."""
    if [r["id"] for r in before["inventory"]] != [r["id"] for r in after["inventory"]]:
        raise ValueError("Changed inventory")
    return [old["id"] for old, new in zip(before["inventory"], after["inventory"], strict=True)
            if old["status"] not in {"unverified", "unmapped"} and new["status"] in {"unverified", "unmapped"}]


def rescan(data, edition, checks, origin, votes):
    from backend.domains.llm_wiki.editorial_agent import review
    from retention315 import receipts

    plan = read(Path("Etapa-3.15/Plans") / (edition["plan_hash"] + ".json"))
    revised = dict(data, edition=edition, checks=checks)
    return review([origin], plan["notes"], checks["notes"], "ca",
                  receipts=receipts(origin, plan, revised, votes))


def run(root, paid, correction, destination):
    from contrast316 import originals
    import json

    destination.mkdir(exist_ok=False)
    rows, pending, states = prepare(root, paid)
    from retention315 import load_votes

    votes = load_votes(Path("."))
    reports, hashes, applied = [], {}, 0
    for key, data, origin, pdf in originals(root):
        edition, attempts = candidates(data, origin, rows[key], states, correction)
        checks = verify(data, edition, origin, pdf)
        before = read(root / "Shadow" / (key + ".json"))
        after = rescan(data, edition, checks, origin, votes)
        lost = new_gaps(before, after)
        if lost or checks["issues"]:
            for attempt in attempts:
                if attempt["result"] == "proposed":
                    attempt["result"] = "prior_coverage_lost" if lost else "edition_failed"
            edition = edited(data, correction)
            checks = verify(data, edition, origin, pdf)
            after = rescan(data, edition, checks, origin, votes)
            if new_gaps(before, after):
                raise ValueError("Unresolved regression")
        if correction and fingerprint(data["edition"]) == correction["before"]:
            applied += 1
        reports.extend(reconcile(rows[key], pending, data, edition, checks, attempts))
        packet = dict(before=fingerprint(data), edition=edition, checks=checks, attempts=attempts, rescan=after, rejected_losses=lost)
        hashes[key] = fingerprint(packet)
        (destination / (key + ".json")).write_text(json.dumps(packet, ensure_ascii=False))
    if correction and applied != 1:
        raise ValueError("Missing or repeated correction")
    if len(hashes) != 42 or {(r["reading"], r["warning"]) for r in reports} != pending:
        raise ValueError("Incomplete review")
    (destination / "report.json").write_text(json.dumps(reports, indent=2))
    (destination / "index.json").write_text(json.dumps(dict(results=hashes, report=fingerprint(reports)), indent=2))

"""Reconcile archived decisions without changing the frozen pilot or granting approvals."""
from backend.domains.llm_wiki.editorial_relation import adjudicate
from contrast316 import FINDINGS, originals, fingerprint, read, replay


def reassess(root, paid, reviewed):
    findings, _, _ = replay(paid)
    if fingerprint(findings) != FINDINGS:
        raise ValueError("Changed evidence")
    books = {k: (d, o) for k, d, o, _ in originals(root)}
    readings = {k: d for k, (d, _) in books.items()}
    index = read(root / "Shadow/index.json")
    live = {}
    for key in readings:
        audit = read(root / "Shadow" / (key + ".json"))
        seal = audit.pop("seal")
        notes = readings[key]["checks"]["notes"]
        if (seal != fingerprint(audit) or seal != index["results"][key] or audit["automatic_approval"]
                or audit["destinations"] != [fingerprint(n) for n in notes]):
            raise ValueError("Different or unverified review")
        live[key] = {idea["id"]: idea for idea in audit["inventory"]}
    rows = []
    for row in findings:
        key, uid, pos = row["reading"], row["idea"], row["pos"]
        idea = live[key][uid]
        note = readings[key]["checks"]["notes"][pos]["body_md"]
        if row["text"] != idea["text"] or pos not in idea["candidates"]:
            raise ValueError("Misplaced claim")
        source = row["source"]
        if source.get("marker"):
            decision = dict(kind="marker", origin="local", reason="standalone_index")
        else:
            segments = [s for s in books[key][1]["segments"] if source["quote"] in s["text"]]
            if not segments:
                raise ValueError("Missing source")
            if len(segments) > 1:
                decision = dict(kind="unverified", origin="local", reason="ambiguous_source")
            else:
                decision = adjudicate(row["text"], note, row["anchor"], source["quote"], segments[0]["text"],
                                      row["coverage"]["coverage"], source["support"], reviewed)
        rows.append(dict(reading=key, idea=uid, note=pos + 1, previous=row["verdict"],
                         trace=idea["trace"]["relation"], decision=decision))
    return rows

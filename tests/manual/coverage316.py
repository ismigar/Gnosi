"""Offline batch preparation and replay for the frozen coverage warnings."""
from pathlib import Path
import re

from pilot316 import fingerprint, read
from pilot316bis import evidence, locate, receipt, rows
from pilot316ter import SUPPORT, combine, cover, foreign_numbers, recover, source
from replay315 import FREEZES

INDEX = "47bb5bfb6d639cfbf1a4ce6f8d5f8eb96e5f721e409cbf986c872e3f5030d1c1"


def prepare(root):
    index = read(root / "Shadow/index.json")
    if fingerprint(index) != INDEX:
        raise ValueError("Changed warning inventory")
    notes, books, keys = [], {}, set()
    for folder, digest in FREEZES.items():
        base = root / folder
        manifest = read(base / "freeze.json")
        if fingerprint(manifest) != digest:
            raise ValueError("Changed readings")
        for key, expected in manifest.get("results", manifest).items():
            data = read(base / (key + ".json"))
            audit = read(root / "Shadow" / (key + ".json"))
            seal = audit.pop("seal")
            if (key in keys or fingerprint(data) != expected or fingerprint(audit) != seal
                    or seal != index["results"][key]):
                raise ValueError("Unverified reading")
            keys.add(key)
            inventory = {idea["id"]: idea for idea in audit["inventory"]}
            for warning in audit["cases"]:
                if warning["code"] != "coverage":
                    continue
                pos = warning["note"]
                note = data["checks"]["notes"][pos]
                if fingerprint(note) != warning["before"]:
                    raise ValueError("Changed note")
                claims = []
                for uid in warning["ideas"]:
                    idea = inventory[uid]
                    if pos not in idea["candidates"]:
                        raise ValueError("Wrong note")
                    claims.append(((key, uid), idea["text"]))
                    group = (key, idea["draft"])
                    if group not in books:
                        quotes = [c["quote"] for c in audit["drafts"][group[1]]["citations"]]
                        books[group] = dict(quotes=quotes, targets={}, notes=set())
                    books[group]["targets"][key, uid] = idea["text"]
                    books[group]["notes"].add(note["body_md"])
                notes.append(dict(reading=key, pos=pos, warning=warning["key"], note=note["body_md"], claims=claims))
    sources = []
    for (key, _), group in books.items():
        case = dict(quotes=group["quotes"], claims=list(group["targets"].items()))
        if any("[" in n for n in group["notes"]):
            segments = verified_segments(root, key)
            for note in sorted(group["notes"]):
                case = recover(dict(case, note=note), segments)
        sources.append(case)
    if (len(keys), len(notes), sum(len(c["claims"]) for c in sources),
            sum(len(c["claims"]) for c in notes)) != (42, 139, 444, 491):
        raise ValueError("Incomplete benchmark")
    return notes, sources


def verified_segments(root, key):
    inputs = {k: v for stage in ("2-ter", "4", "5", "6", "7")
              for k, v in read(Path(f"Etapa-3.{stage}/inputs.json")).items()}
    base = next(root / f for f in FREEZES if (root / f / (key + ".json")).exists())
    digest = read(base / (key + ".json"))["edition"]["origin_hash"]
    origin = read(Path(inputs[key]["origin"]))
    if fingerprint(origin) != digest:
        origin = read(Path("Etapa-3.15/Sources") / (digest + ".json"))
    if fingerprint(origin) != digest:
        raise ValueError("Changed source")
    return [s["text"] for s in origin["segments"]]


def batches(cases, size=40):
    batch, ids = [], []
    for c in cases:
        if ids and len(ids) + len(c["claims"]) > size:
            yield batch, ids
            batch, ids = [], []
        claims = []
        for uid, text in c["claims"]:
            ids.append(uid)
            claims.append((len(ids), text))
        batch.append(dict(c, claims=claims))
    if batch:
        yield batch, ids


def source_check(case, row):
    ref = row["ref"]
    if (type(ref) is not int or not 1 <= ref <= len(case["quotes"]) or row["support"] not in SUPPORT
            or not isinstance(row["reason"], str) or not row["reason"].strip() or foreign_numbers(case, row)):
        raise ValueError("Invalid source evidence")
    return dict(row, quote=case["quotes"][ref-1])


def complete(cases, response, request, name, retry):
    """Fill omitted ids only. Reject duplicates, insertions and displaced answers."""
    expected = [n for c in cases for n, _ in c["claims"]]
    got = [r["id"] for r in response["results"]]
    if (any(type(n) is not int for n in got) or got != [n for n in expected if n in got]):
        raise ValueError("Ambiguous response")
    if got == expected:
        return response
    subset = [dict(c, claims=[claim for claim in c["claims"] if claim[0] not in got])
              for c in cases if any(n not in got for n, _ in c["claims"])]
    extra = rows(retry(name, subset, request(subset)), subset)
    ordered = iter(response["results"])
    return dict(results=[next(ordered) if n in got else next(extra) for n in expected])


def locations(root, i, cases, retry):
    response = receipt(root / f"loc{i}", locate(cases))
    result = complete(cases, response, locate, f"retryL{i}", retry)
    return evidence(cases, result)


def audit_sources(root, sources, retry):
    from pilot316ter import isolate

    decisions = {}
    for i, (cases, ids) in enumerate(batches(sources)):
        response = receipt(root / f"src{i}", source(cases))
        response = complete(cases, response, source, f"retryM{i}", retry)
        results = rows(response, cases)
        for c in cases:
            for claim in c["claims"]:
                row = next(results)
                uid = ids[row["id"]-1]
                if uid in decisions:
                    raise ValueError("Repeated source")
                if re.fullmatch(r"(?:\(\d+(?:, *\d+)*\)|\[\d+(?:, *\d+)*\])", claim[1].strip()):
                    # A standalone index cannot justify an approval or a semantic omission.
                    decisions[uid] = dict(id=row["id"], ref=None, quote="", support="uncertain",
                                          reason="Standalone numeric marker", original=row, marker=True)
                    continue
                try:
                    result = source_check(c, row)
                except ValueError:
                    single = dict(c, claims=[claim])
                    name = f"retryS{i}X{row['id']}"
                    replacement, = rows(retry(name, [single], isolate(single)), [single])
                    result = source_check(single, replacement)
                    passage = replacement["passage"]
                    if not isinstance(passage, str) or len(passage.strip()) < 25 or passage not in result["quote"]:
                        raise ValueError("Invalid isolated evidence")
                    result["retry"] = name
                decisions[uid] = result
    return decisions


def audit_notes(root, notes, decisions, retry):
    findings = []
    for i, (cases, ids) in enumerate(batches(notes)):
        links = locations(root, i, cases, retry)
        response = receipt(root / f"cov{i}", cover(cases, links))
        response = complete(cases, response, lambda subset: cover(subset, links), f"retryN{i}", retry)
        results = rows(response, cases)
        for c in cases:
            for claim in c["claims"]:
                number, text = claim
                uid = ids[number-1]
                single = [dict(c, claims=[claim])]
                support = dict(results=[dict(decisions[uid], id=number)])
                row = next(results)
                try:
                    outcome, = combine(single, links, support, dict(results=[row]))["results"]
                except ValueError:
                    name = f"retryC{i}X{number}"
                    response = retry(name, single, cover(single, links))
                    outcome, = combine(single, links, support, response)["results"]
                    row, = rows(response, single)
                    outcome["retry"] = name
                if decisions[uid].get("marker"):
                    outcome["verdict"] = "marker"
                findings.append(dict(reading=c["reading"], pos=c["pos"], warning=c["warning"],
                                     idea=uid[1], text=text, coverage=row, source=decisions[uid], **outcome))
    return findings


def summarize(findings):
    """Report retained ideas separately from local note coverage. Never approve a reading."""
    ideas, warnings = {}, {}
    for row in findings:
        key = (row["reading"], row["idea"])
        ideas.setdefault(key, []).append(row)
        warnings.setdefault((row["reading"], row["warning"]), []).append(row)
    states = {}
    for key, group in ideas.items():
        verdicts = {r["verdict"] for r in group}
        states[key] = next(v for v in ("marker", "unsupported", "uncertain", "contradiction", "present", "partial", "missing")
                           if v in verdicts)
    reports = []
    for (reading, warning), group in warnings.items():
        outcomes = [states[reading, r["idea"]] for r in group]
        reports.append(dict(reading=reading, warning=warning, note=group[0]["pos"] + 1,
                            local=all(r["verdict"] == "present" for r in group),
                            retained=all(v == "present" for v in outcomes), outcomes=outcomes))
    return reports, states


def replay(root):
    def offline(name, cases, request):
        return receipt(root / name, request)

    notes, sources = prepare(root)
    decisions = audit_sources(root, sources, offline)
    findings = audit_notes(root, notes, decisions, offline)
    reports, states = summarize(findings)
    if (len(reports), len(states), len(findings)) != (139, 444, 491):
        raise ValueError("Incomplete review")
    return findings, reports, states

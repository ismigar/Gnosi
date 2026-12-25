"""Offline-only companion to the semantic receipt replay. Never scores against an answer key."""
from difflib import SequenceMatcher
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
import unicodedata


def fingerprint(data):
    encoded = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(encoded.encode()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def normalize(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold())
                   if not unicodedata.combining(c) and c not in "\x02\xad")


def tokens(text):
    return re.findall(r"[a-z]+", normalize(text))


def similar(left, right):
    # Compare participles without feminine plural inflection across Romance languages.
    if left.endswith(("es", "as")) and right.endswith(("es", "as")):
        left, right = left[:-2], right[:-2]
    return SequenceMatcher(None, left, right).ratio() >= .65


def paired_gaps(variant, body, source):
    """Flag lost paired qualifiers only if the underlying passage also contains the pair."""
    words = tokens(body)
    original = tokens(source)
    for match in re.finditer(r"\b([a-z]{5,}) ([a-z]{3,}[aiu]d[ae]s?) i ([a-z]{3,}[aiu]d[ae]s?)\b",
                             normalize(variant)):
        noun, left, right = match.groups()
        if noun not in words or left == right or {left, right} <= set(words):
            continue
        for i, word in enumerate(original):
            if SequenceMatcher(None, noun, word).ratio() < .8:
                continue
            window = original[i+1:i+9]
            if any(w in {"i", "y", "e"} and
                   any(similar(left, a) for a in window[:j]) and
                   any(similar(right, b) for b in window[j+1:])
                   for j, w in enumerate(window)):
                yield match[0]
                break


def attribution_gaps(variant, body, headings, names):
    """A heading alone is not proof of authorship. Require a second voice in the paid text."""
    for heading in headings:
        if normalize(heading) not in normalize(variant):
            continue
        for name in sorted(names):
            if name in heading.split() or name not in re.findall(r"\b\w+\b", variant):
                continue
            if (normalize(heading) in normalize(body)) != (name in re.findall(r"\b\w+\b", body)):
                yield f"{heading} / {name}"


def calibrate(base, result, variants, initial):
    edits = result["edition"]["edits"]
    history = result["history"]
    if (fingerprint(result["edition"]) != history[-1]["edition_hash"]
            or result["checks"]["edition_hash"] != history[-1]["edition_hash"]):
        raise ValueError("Stale audit")
    current = history[-1]["findings"]
    prior = history[0]["findings"]
    headings = {r["text"].title() for r in base["running_heads"]}
    bodies = [e["body_md"] for e in edits]
    names = {name for text in bodies for name in re.findall(r"(?<![.!?]) (?P<name>[A-ZÀ-Þ][a-zà-ÿ]{3,})\b", text)}
    rows = []
    for edit in edits:
        page, = edit["pages"]
        key = str(page)
        body = edit["body_md"]
        source = " ".join(c["quote"] for c in edit["citations"] + edit["attributions"])
        signals = set()
        for variant in variants.get(page, []):
            signals.update(paired_gaps(variant, body, source))
            signals.update(attribution_gaps(variant, body, headings, names))
        if key in current or signals:
            stable = (len(history) > 1 and key in current and key not in prior
                      and body == initial[page])
            rows.append(dict(page=page, finding=current.get(key), contrasts=sorted(signals),
                             new_on_unchanged_text=stable))
    if not set(current) <= {str(r["page"]) for r in rows}:
        raise ValueError("Unmapped review finding")
    return dict(local_issues=result["checks"]["issues"], review=rows,
                needs_review=bool(rows or result["checks"]["issues"] or not result["clean"]),
                automatic_approval=False)


def run(folder, out):
    raw = {p.stem: read(p) for p in (folder / "Etapa-3.4-ter").glob("*.raw")}
    if fingerprint(raw) != "fa810cda1936295a3014d04877654efe6b99e74774c2fcd65cf536ae5691c8ab":
        raise ValueError("Changed receipts")
    before = folder / "Etapa-3.4-bis/Resultats"
    after = out / "replay"
    hashes = read(after / "freeze.json")
    baseline = read(before / "freeze.json")
    if (fingerprint(hashes) != "3ca7cd15600fed7fed6a51a9a26ca102cb1704ac397b7c5b388392fd67f1c444"
            or fingerprint(baseline) != "13f27e6c529e617b0eea5ce5148b7dfdf8585db4381f8945d29a551dcb9a4776"):
        raise ValueError("Changed replay manifests")
    output = {}
    for case, digest in hashes.items():
        result = read(after / f"{case}.json")
        base = read(before / f"{case}.json")
        if fingerprint(result) != digest or fingerprint(base) != baseline[case]:
            raise ValueError("Replay changed")
        variants = {}
        initial = {edit["pages"][0]: edit["body_md"] for edit in base["edition"]["edits"]}
        for tag, receipt in raw.items():
            if tag.endswith("-" + case):
                for change in json.loads(receipt["text"]).get("changes", []):
                    variants.setdefault(change["page"], []).append(change["body"])
                    if tag.startswith("patch-") and change["page"] not in result["history"][0]["rejected"]:
                        initial[change["page"]] = change["body"]
        output[case] = calibrate(base, result, variants, initial)
    with (out / "calibrated.json").open("x") as stream:
        json.dump(output, stream, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    run(Path.cwd(), Path(sys.argv[1]))

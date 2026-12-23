"""Replay a private, locked cohort with two local workers. No provider or publication path."""
import argparse
from contextlib import contextmanager
from hashlib import file_digest
import json
import os
from pathlib import Path
import sys

from backend.domains.llm_wiki.reading_identity import canonical_hash as fingerprint
from backend.services.reading_local_model import offline
from backend.services.reading_local_run import local_model
from backend.services.reading_shadow_context import prepare
from backend.services.reading_shadow_plan import propose
from backend.services.reading_shadow_verify import compare
from reading_review_replay import reencode


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def identity(model):
    files = {}
    for path in sorted(model.iterdir()):
        if path.is_file() and path.suffix in {".json", ".txt", ".jinja", ".safetensors", ".model"}:
            with path.open("rb") as stream:
                files[path.name] = file_digest(stream, "sha256").hexdigest()
    weights = sorted(d for k, d in files.items() if k.endswith(".safetensors"))
    if not weights or "config.json" not in files:
        raise ValueError("Missing local model")
    return dict(model=fingerprint(files), weights=fingerprint(weights))


def restore(spec):
    """No assessment, reference file, reason or suggested remedy enters a model request."""
    if set(spec) != {"pdf", "run", "binding", "legacy"} or type(spec["legacy"]) is not bool:
        raise ValueError("Invalid shadow input")
    folder = Path(spec["run"])
    receipt = read(folder / "result.json")
    trace = read(folder / "trace.json")
    seal = receipt.pop("seal")
    if seal != fingerprint(receipt) or fingerprint([seal, trace, spec["legacy"]]) != spec["binding"]:
        raise ValueError("Changed trial")
    texts = []
    for i, role in enumerate(("read", "review")):
        record = read(folder / f"{i:02}.json")
        text = record.pop("text")
        if (record != trace[i] or record["role"] != role or receipt["trace"][i]["role"] != role
                or fingerprint(text) != record["response"]):
            raise ValueError("Changed recorded response")
        texts.append(text)
    raw = json.loads(texts[1])
    if spec["legacy"]:
        raw = reencode(raw, receipt["draft"])
    return prepare(Path(spec["pdf"]), receipt, texts[0], raw)


@contextmanager
def worker(python, model, directory):
    directory.mkdir(mode=0o700)
    with local_model(python, model) as generate:
        trace = []

        def ask(task, data):
            request = fingerprint([task, data])
            text = generate(task, data)
            row = dict(request=request, response=fingerprint(text))
            save(directory / f"{len(trace):04}.json", dict(row, text=text))
            trace.append(row)
            return text

        yield ask, trace


def cohort(specs, binding):
    if (not isinstance(specs, list) or not specs or fingerprint(specs) != binding
            or len({s['binding'] for s in specs}) != len(specs)):
        raise ValueError("Unbound or duplicate cohort")
    return [restore(spec) for spec in specs]


@contextmanager
def playback(folder, records):
    """Never fall back to generation on a cache miss or a changed request."""
    expected = {f"{i:04}.json" for i in range(len(records))}
    if {p.name for p in folder.iterdir()} != expected:
        raise ValueError("Different response inventory")
    pending = iter(enumerate(records))
    failures = []

    def ask(task, data):
        failures.append(True)  # A parser may catch the exception and abstain.
        index, item = next(pending, (None, None))
        if index is None or item["request"] != fingerprint([task, data]):
            raise ValueError("Different request")
        raw = read(folder / f"{index:04}.json")
        text = raw.pop("text")
        if raw != item or fingerprint(text) != item["response"]:
            raise ValueError("Different response")
        failures.pop()
        return text

    yield ask
    if failures or next(pending, None) is not None:
        raise ValueError("Incomplete or changed replay")


def replay(specs, directory, expected_seal):
    """Rebuild the complete comparison from one externally pinned run, without models."""
    report = read(directory / "shadow.json")
    if report.pop("seal") != expected_seal or fingerprint(report) != expected_seal:
        raise ValueError("Different shadow report")
    editor, verifier = report["models"]
    if editor["weights"] == verifier["weights"]:
        raise ValueError("Identical workers")
    windows = cohort(specs, report["binding"])
    with playback(directory / "editor", report["editor"]) as ask:
        plans = [propose(w, ask) for w in windows]
    with playback(directory / "verifier", report["verifier"]) as ask:
        results = [compare(w, p, ask) for w, p in zip(windows, plans, strict=True)]
    if fingerprint(dict(report, plans=plans, results=results)) != expected_seal:
        raise ValueError("Different shadow decisions")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("python", "editor", "verifier", "manifest", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--binding", required=True, help="Frozen canonical hash of the manifest")
    args = parser.parse_args()
    sys.addaudithook(offline)
    os.umask(0o077)
    windows = cohort(read(args.manifest), args.binding)
    editor, verifier = identity(args.editor), identity(args.verifier)
    if editor["weights"] == verifier["weights"]:
        raise ValueError("Select independent local weights")
    args.output.mkdir(mode=0o700)
    plans = []
    with worker(args.python, args.editor, args.output / "editor") as (ask, edits):
        for i, window in enumerate(windows):
            plan = propose(window, ask)
            save(args.output / f"plan-{i}.json", plan)
            plans.append(plan)
    with worker(args.python, args.verifier, args.output / "verifier") as (ask, audits):
        results = [compare(w, p, ask) for w, p in zip(windows, plans, strict=True)]
    report = dict(binding=args.binding, models=[editor, verifier], editor=edits, verifier=audits,
                  plans=plans, results=results)
    save(args.output / "shadow.json", dict(report, seal=fingerprint(report)))


if __name__ == "__main__":
    main()

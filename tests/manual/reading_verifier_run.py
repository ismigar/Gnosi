"""Measure isolated note judgments locally. Accept no labels, pair IDs or reviewer output."""
import argparse
import os
from pathlib import Path
import sys

from backend.services.reading_shadow_context import statements
from backend.services.reading_shadow_verify import assess_note
from reading_shadow_run import fingerprint, identity, offline, playback, read, save, worker


def _text(x):
    return isinstance(x, str) and bool(x.strip())


def validate(inputs, binding):
    if (not isinstance(inputs, list) or not inputs or fingerprint(inputs) != binding
            or len(set(map(fingerprint, inputs))) != len(inputs)):
        raise ValueError("Changed, duplicate or empty inputs")
    for item in inputs:
        if (not isinstance(item, dict) or set(item) != {"source", "original", "candidate"}
                or not _text(item["source"])):
            raise ValueError("Expected passage and two versions")
        for note in (item["original"], item["candidate"]):
            if (not isinstance(note, dict) or set(note) != {"title", "body_md", "thesis"}
                    or not _text(note["title"]) or not _text(note["body_md"])
                    or not isinstance(note["thesis"], list) or len(note["thesis"]) != 1
                    or not _text(note["thesis"][0])
                    or set(statements(note)) != {"title.1", "body.1", "thesis1.1"}):
                raise ValueError("Expected one claim per field")


def evaluate(inputs, ask):
    # One worker and no persistent cache. Identical source-only requests recur across
    # the two histories. No label, prior note or other example enters their context.
    cache = {}

    def once(task, data):
        key = fingerprint([task, data])
        if key not in cache:
            cache[key] = ask(task, data)
        return cache[key]

    return [assess_note(x["original"], x["candidate"], {"S1": dict(page=1, quote=x["source"])}, once)
            for x in inputs]


def replay(inputs, folder, seal):
    report = read(folder / "audit.json")
    if report.pop("seal") != seal or fingerprint(report) != seal:
        raise ValueError("Changed audit")
    validate(inputs, report["binding"])
    if len(report["results"]) != len(inputs):
        raise ValueError("Incomplete audit")
    with playback(folder / "responses", report["trace"]) as ask:
        results = evaluate(inputs, ask)
    if fingerprint(dict(report, results=results)) != seal:
        raise ValueError("Changed decisions")
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("python", "model", "inputs", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--binding", required=True)
    parser.add_argument("--model-id", required=True)
    args = parser.parse_args()
    sys.addaudithook(offline)
    os.umask(0o077)
    inputs = read(args.inputs)
    validate(inputs, args.binding)
    model = identity(args.model)
    if model["model"] != args.model_id:
        raise ValueError("Unexpected local weights or tokenizer")
    args.output.mkdir(mode=0o700)
    with worker(args.python, args.model, args.output / "responses") as (ask, trace):
        results = evaluate(inputs, ask)
    if len(trace) < len(inputs) or any(row.get("issue") == "RuntimeError" or any(
            c.get("issue") == "RuntimeError" for c in row["checks"].values()) for row in results):
        raise ValueError("Missing local response")
    report = dict(binding=args.binding, model=model, trace=trace, results=results)
    seal = fingerprint(report)
    save(args.output / "audit.json", dict(report, seal=seal))
    print(seal)


if __name__ == "__main__":
    main()

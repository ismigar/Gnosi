"""Offline role qualification. Evidence is supplied by the trusted local evaluator only."""
from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

from backend.domains.llm_wiki.reading_strength import STRENGTH
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_source_fields import GUIDE, PATCH, PROTOCOL
from backend.services import reading_hybrid_review as fragments
from backend.services import reading_relation_review as relations
from backend.services.reading_cohort_score import strategy_gate
from backend.services.reading_verifier_score import score_fragments


@dataclass(frozen=True)
class Profile:
    provider: str
    model: str
    role: str
    contract: str
    revision: str
    context: int
    pricing: str

    @property
    def key(self):
        return canonical_hash(vars(self))


def profile(runtime, contract=None):
    """Fingerprint effective settings, not a model family or a display name."""
    from backend.services.llm_wiki_reading_runtime import SKILL_ID
    from backend.services.reading_estimate import _rates

    from backend.services.agent_operation_catalog import skill_id
    if runtime.skill_id not in {SKILL_ID, skill_id("reading-review")}:
        raise ValueError("Unknown reading role")
    if (runtime.snapshot.profile.get("provider"), runtime.snapshot.profile.get("model")) != (
            runtime.provider, runtime.model):
        raise ValueError("Profile changed")
    role = "reader" if runtime.skill_id == SKILL_ID else "verifier"
    contract = contract or ("book" if role == "reader" else "fragments")
    if contract not in ({"book"} if role == "reader" else {"fragments", "relations"}):
        raise ValueError("Wrong contract for role")
    rates = _rates(runtime)
    protocol = canonical_hash(["qualification-v1", STRENGTH, PROTOCOL, GUIDE, PATCH])
    if role == "verifier":
        judge = fragments if contract == "fragments" else relations
        protocol = canonical_hash([contract, judge.TASK, judge.CHECK, judge.SCHEMA,
                                   2560 if contract == "fragments" else None])
    revision = canonical_hash([runtime.identity, runtime.provider_base_url, runtime.performance_options,
                               runtime.skill_id, runtime.snapshot.revision, runtime.snapshot.skill_versions,
                               runtime.snapshot.behavior_resources, runtime.instructions, runtime.synthesis_only,
                               runtime.snapshot.catalog_revision, protocol])
    return Profile(runtime.provider, runtime.model, role, contract, revision, runtime.input_budget,
                   canonical_hash(rates) if rates else "")


def _verifier(runtime, identity, panels):
    """Replay two different 24-item panels, including a multi-fragment holdout."""
    if len(panels) != 2:
        raise ValueError("Incomplete panels")
    seen, calls, summaries = set(), set(), []
    for panel in panels:
        inputs, lock, exchanges = panel["inputs"], panel["lock"], panel["exchanges"]
        sources = {item["source"].strip().casefold() for item in inputs}
        if (len(inputs) != 24 or len(sources) != 24 or seen.intersection(sources)
                or len(exchanges) != 2 or canonical_hash(inputs) != lock["input"]):
            raise ValueError("Repeated or incomplete controls")
        seen.update(sources)
        claims = [fragments.Claim(item["claim"], str(i)) for i, item in enumerate(inputs)]
        citations = {str(i): dict(page=item["note"], quote=item["source"]) for i, item in enumerate(inputs)}
        trace = []

        def playback(prompt, schema):
            record = exchanges[len(trace)]
            if (record["profile"] != identity.key or record["model"] != identity.model
                    or record["request"] != canonical_hash([prompt, schema])
                    or not record["call"] or record["call"] in calls
                    or runtime.count_tokens(prompt, output_schema=schema) >= identity.context):
                raise ValueError("Incompatible evidence")
            calls.add(record["call"])
            trace.append(canonical_hash(record))
            return record["text"]

        judge = fragments.assess if identity.contract == "fragments" else relations.review
        results = judge(claims, citations, playback, seed=lock["seed"])
        if len(trace) != 2:
            raise ValueError("Incomplete replay")
        report = dict(input=lock["input"], results=results, trace=trace)
        labels, locations = panel["labels"], panel["locations"]
        if (labels.count("contradicted") != 6 or labels.count("insufficient") != 6
                or (summaries and not all(len(fragments.witnesses({k: v})) > 1 for k, v in citations.items()))):
            raise ValueError("Missing contrast or selection controls")
        summaries.append(score_fragments(inputs, report, panel["seal"], labels, lock["key"],
                                         locations, lock["locations"]))
    return all(s["passed"] for s in summaries)


def _reader(identity, cohort):
    results = cohort["results"]
    if len(results) != 12 or any(row["qualification_key"] != identity.key for row in results.values()):
        raise ValueError("Reader evidence requires a complete bound cohort")
    decision = strategy_gate(cohort["schedule"], results, cohort["assessments"], cohort["freeze"],
                             pilot_record=cohort["pilot_record"], engine=cohort["engine"],
                             retired_works=cohort["retired_works"], retired_pdfs=cohort["retired_pdfs"],
                             prior_failures=cohort["prior_failures"])
    return decision["decision"] == "advance"


def evaluate(runtime, identity, evidence, pin):
    """The pin must be supplied separately by the trusted evaluator, never by model output."""
    if canonical_hash(evidence) != pin or evidence["profile"] != identity.key:
        raise ValueError("Unbound evaluation")
    if identity.role == "reader":
        return _reader(identity, evidence["cohort"])
    return _verifier(runtime, identity, evidence["panels"])


def _location(identity):
    from backend.config.data_dir import resolve_data_dir
    return Path(resolve_data_dir()) / "reading-qualification" / (identity.key + ".json")


def qualification(runtime, contract=None):
    """Local only. Never trigger a model call or fall back to another profile."""
    try:
        identity = profile(runtime, contract)
        if not identity.provider or not identity.model or identity.context < 4000 or not identity.pricing:
            return dict(status="incompatible", role=identity.role)
        path = _location(identity)
        status = "pending"
        if path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
            passed = evaluate(runtime, identity, record["evidence"], record["pin"])
            status = "qualified" if passed else "failed"
        return dict(role=identity.role, status=status, key=identity.key, contract=identity.contract)
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, OSError, RuntimeError):
        return dict(status="unverified")


def register(runtime, evidence: dict[str, Any], pin: str, *, contract=None):
    """Install a sealed local evaluation. No provider credentials or model calls."""
    import os
    import tempfile

    identity = profile(runtime, contract)
    if not identity.pricing or identity.context < 4000:
        raise ValueError("Missing prices or input capacity")
    evaluate(runtime, identity, evidence, pin)
    path = _location(identity)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    data = json.dumps(dict(evidence=evidence, pin=pin), ensure_ascii=False, allow_nan=False)
    file = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8")
    try:
        with file:
            file.write(data)
        os.replace(file.name, path)
    finally:
        Path(file.name).unlink(missing_ok=True)
    return qualification(runtime, contract)

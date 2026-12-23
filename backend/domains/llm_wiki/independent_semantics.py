"""Blind, offline evidence checks. Diagnostics never grant publication authority."""
from __future__ import annotations

from hashlib import file_digest
import math
from pathlib import Path
import re
from typing import Any

from .claim_alignment import incompatible, terms
from .editorial_evidence import inventory
from .synthesis_grounding import _pieces, links
from .editorial_inventory import structural_match
from .reading_identity import canonical_hash

# MoritzLaurer/mDeBERTa-v3-base-mnli-xnli, revision 8adb042d524ecd5c26d3e3ba0e3fbcf7e2d0864c.
# The pinned export uses entailment, neutral, contradiction, in that order.
MODEL = "27c39e884c14b03cf46cfc5485971b6db70ff330220d93dfe729c63fde43af0e"
TOKENIZER = "3aca3ce69a0a35aeb144a52c4f1d41c4246b8785f8f398315cc8fb6b24057810"
Row = dict[str, Any]


def _verified(path: Path, expected: str) -> Path:
    with path.open("rb") as stream:
        if file_digest(stream, "sha256").hexdigest() != expected:
            raise ValueError("Unexpected local NLI artifact")
    return path


class LocalNLI:
    """Optional CPU runtime. No downloader, remote fallback or truncation."""

    def __init__(self, folder: Path):
        import onnxruntime as ort  # type: ignore[import-untyped]
        from tokenizers import Tokenizer

        self.tokenizer = Tokenizer.from_file(str(_verified(folder / "tokenizer.json", TOKENIZER)))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 3
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(_verified(folder / "model_quantized.onnx", MODEL)),
                                            options, providers=["CPUExecutionProvider"])
        self.cache: dict[str, tuple[float, ...]] = {}

    def score(self, evidence: str, claim: str) -> tuple[float, ...] | None:
        import numpy as np

        key = canonical_hash([evidence, claim])
        if key not in self.cache:
            pair = self.tokenizer.encode(evidence, claim)
            if len(pair.ids) > 512:
                return None
            values = dict(input_ids=pair.ids, attention_mask=pair.attention_mask, token_type_ids=pair.type_ids)
            inputs = {x.name: np.array([values[x.name]], dtype=np.int64) for x in self.session.get_inputs()}
            logits = self.session.run(None, inputs)[0][0]
            probs = np.exp(logits - logits.max())
            self.cache[key] = tuple(float(x) for x in probs / probs.sum())
        return self.cache[key]


_POSSIBLE = re.compile(r"\b(?:podria|podrien|pot|poden|podría|podrían|puede|pueden|may|might|could|possibly)\b", re.I)
_ABSOLUTE = re.compile(r"\b(?:sempre|mai|siempre|nunca|always|never|necessarily|inevitably|inevitablement)\b", re.I)


def _risk(claim: str, evidence: str) -> bool:
    # Entailment is directional. A stronger note can imply a weaker target
    # while making an unwarranted guarantee. Veto either direction.
    if ((_POSSIBLE.search(claim) and _ABSOLUTE.search(evidence))
            or (_POSSIBLE.search(evidence) and _ABSOLUTE.search(claim))):
        return True
    return not structural_match(claim, evidence) or incompatible(claim, [evidence])


def check(model: LocalNLI, evidence: list[str], claim: str) -> Row:
    """Rank possible witnesses without seeing any earlier choice or outcome."""
    words = terms(claim)

    def relevance(i: int) -> float:
        other = terms(evidence[i])
        return 2 * len(words & other) / max(1, len(words) + len(other))

    if not words or not claim.strip():
        return dict(status="review", reason="fragment", witnesses=[])
    ranked = sorted((i for i, s in enumerate(evidence) if s.strip()), key=relevance, reverse=True)
    windows: list[tuple[int, ...]] = [(i,) for i in ranked[:2]]
    if len(ranked) >= 2:
        windows.append(tuple(sorted(ranked[:2])))
    witnesses: list[Row] = []
    for window in windows:
        premise = " ".join(evidence[i] for i in window)
        scores = model.score(premise, claim)
        if scores is None:
            return dict(status="review", reason="context_limit", witnesses=witnesses)
        if (len(scores) != 3 or not all(math.isfinite(x) and 0 <= x <= 1 for x in scores)
                or abs(sum(scores) - 1) > 1e-5):
            raise ValueError("Invalid NLI output")
        witnesses.append(dict(indices=list(window), scores=scores, evidence=canonical_hash(premise),
                              risk=_risk(claim, premise)))
    if not witnesses:
        return dict(status="review", reason="no_evidence", witnesses=[])
    best = max(witnesses, key=lambda w: w["scores"][0])
    if any(w["scores"][2] >= .80 for w in witnesses):
        status, reason = "review", "possible_conflict"
    elif best["risk"]:
        status, reason = "review", "structural_risk"
    elif best["scores"][0] >= .90:
        status, reason = "supported", "entailment"
    else:
        status, reason = "review", "insufficient_support"
    return dict(status=status, reason=reason, witnesses=witnesses)


def verify(model: LocalNLI, quotes: list[str], claim: str, note: list[str]) -> Row:
    source = check(model, quotes, claim)
    coverage = check(model, note, claim)
    return dict(source=source, coverage=coverage, claim=canonical_hash(claim),
                supported=source["status"] == coverage["status"] == "supported")


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text.strip()) if s.strip()]


def _quotes(note: Row, segments: dict[str, Row]) -> list[str]:
    evidence = []
    for c in note["citations"]:
        s = segments[c["segment_id"]]
        if (not c["quote"].strip() or c["quote"] not in s["text"]
                or c.get("locator", s["locator"]) != s["locator"]):
            raise ValueError("Unbound quote")
        evidence.append(c["quote"])
    return evidence


def audit_edition(model: LocalNLI, origin: Row, drafts: list[Row], notes: list[Row],
                  answer: Row, findings: list[Row]) -> Row:
    """Independent diagnostic pass. Do not pass decisions, suggested edits or prior labels."""
    segments = {s["id"]: s for s in origin["segments"]}
    if not segments or len(segments) != len(origin["segments"]) or not drafts or not notes:
        raise ValueError("Missing or repeated source")
    primary = [_quotes(n, segments) for n in drafts]
    cited = [_quotes(n, segments) for n in notes]
    bodies = [sentences(n["body_md"]) for n in notes]
    forward, reverse, synthesis = [], [], []
    for idea in inventory(drafts, notes):
        destinations = idea["candidates"]
        available = [s for i in destinations for s in bodies[i]]
        result = verify(model, primary[idea["draft"]], idea["text"], available)
        forward.append(dict(idea=idea["id"], notes=destinations, **result))
    for pos, parts in enumerate(bodies):
        if not parts or not cited[pos]:
            raise ValueError("Missing final evidence")
        for j, text in enumerate(parts):
            reverse.append(dict(note=pos, sentence=j, claim=canonical_hash(text), **check(model, cited[pos], text)))
    pages = {s["locator"]["page"]: s["text"] for s in segments.values()}
    if len(pages) != len(segments):
        raise ValueError("Ambiguous page")
    for f in findings:
        if not f["quote"].strip() or f["quote"] not in pages[f["page"]]:
            raise ValueError("Unbound summary evidence")
    parts, indices = _pieces(answer["summary"])
    refs = links(answer, len(findings))
    for number, index in enumerate(indices, 1):
        ids = refs.get(number, [])
        result = check(model, [findings[i]["quote"] for i in ids], parts[index])
        synthesis.append(dict(sentence=number, findings=ids, claim=canonical_hash(parts[index]), **result))
    if not forward or not reverse or not synthesis:
        raise ValueError("Incomplete independent audit")
    return dict(forward=forward, reverse=reverse, synthesis=synthesis, automatic_approval=False)

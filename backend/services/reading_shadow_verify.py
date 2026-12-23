"""Independent, fail-closed shadow comparison. No result here is publication authority."""
from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json
import re

from backend.domains.llm_wiki.claim_alignment import clauses, incompatible, terms
from backend.domains.llm_wiki.claim_predicates import _NEG
from backend.domains.llm_wiki.claim_roles import _CAUSE
from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_local_trial import Ask
from backend.services.reading_shadow_context import Row, Window, locations, statements
from backend.services.reading_shadow_plan import KINDS, LEVELS, RULE, answer, apply_one, choices, packet, subset
from backend.services.reading_source_trial import _check

REASSESS = RULE + "\n" + LEVELS + """
Examine the entire original draft. Identify the main proposition supported by focus.
If the spans are unrelated or more than one idea is involved, set same to false.
Proof contains only relevant source IDs including every focus ID. Name the body sentence
that carries or should carry the idea, even if different from the suggested location.
Return an object with exactly four keys: "kind", "proof", "target", "same".
"same" must be a boolean. Return false if the focus contains different propositions."""
VERIFY = RULE + """
Review every numbered claim of the candidate, including the title and thesis. Split conjunctions
mentally. List the IDs of sufficient cited evidence for each claim, or [] if ANY part is unproven.
Check that the candidate preserves every supported idea of the original and has no distortion,
unnecessary addition or lost qualification. Verify that every essential idea in the cited spans
is present. All statements need proof, including unchanged ones. Use [] for unsupported inferences.
Return one object with exactly three keys: "proof", "retained", "faithful".
"retained" is true only if all supported claims were preserved. "faithful" is true only
if all claims are accurate and all essential points present. Both must be booleans.
"proof" is a JSON object, one entry per candidate key. Never skip a key, even the title."""
FAILURES = (ValueError, KeyError, TypeError, RuntimeError)


def _review(window: Window, group: Row, ask: Ask) -> Row:
    # No proposed category, rationale, or proposed wording in the second judgment.
    data = packet(window, group["sentence"], group["focus"])
    try:
        vote = answer(ask, REASSESS + choices(data), data, {"kind", "proof", "target", "same"})
        if (vote["kind"] not in KINDS or type(vote["same"]) is not bool
                or not subset(vote["proof"], data["source"]) or not set(group["focus"]) <= set(vote["proof"])
                or vote["target"] not in locations(window.draft)):
            raise ValueError("Invalid source judgment")
        agrees = (vote["same"] and vote["kind"] == group["kind"] != "open"
                  and group["target"] == vote["target"])
        if agrees and group["kind"] == "covered":
            pos = locations(window.draft)[vote["target"]][0]
            agrees = set(vote["proof"]) <= set(window.citations(window.draft[pos - 1]))
        return dict(flags=group["flags"], agrees=agrees, vote=vote)
    except FAILURES as exc:
        return dict(flags=group["flags"], agrees=False, issue=type(exc).__name__)


def _causes(text: str):
    """Only compare explicit, single causal links with identifiable endpoints."""
    for part in clauses(text):
        links = list(_CAUSE.finditer(part))
        if len(links) != 1:
            continue
        verb = links[0]
        left, right = part[:verb.start()], part[verb.end():]
        if re.match(r"\s+(?:by|per|por|par)\b", right, re.I):
            left, right = right, left
        yield terms(left), terms(right)


def _conflict(text: str, quotes: list[str]) -> bool:
    if incompatible(text, quotes):
        return True
    for cause, effect in _causes(text):
        for quote in quotes:
            for first, last in _causes(quote):
                if cause & (last - first) and effect & (first - last) and not (cause & first and effect & last):
                    return True
    # Short claims can share too few terms to trigger the normal role check.
    polarities = {bool(_NEG.search(part)) for q in quotes for part in clauses(q)}
    return bool(_NEG.search(text)) not in polarities


def _verify_note(window: Window, pos: int, note: Row, ask: Ask) -> Row:
    evidence = window.evidence(window.citations(note))
    return assess_note(window.draft[pos], note, evidence, ask, number=pos + 1)


def assess_note(original: Row, note: Row, evidence: Row, ask: Ask, *, number: int = 1) -> Row:
    """Audit one note against already bound citations. No editor or publication decision."""
    claims = statements(note)
    original_claims = statements(original)
    data = dict(original=original_claims, candidate=claims, source=evidence)
    try:
        task = (VERIFY + f'\nRequired keys inside "proof": {json.dumps(list(claims))}.'
                f'\nEach value must be [] or an array of IDs from {json.dumps(list(evidence))}.')
        vote = answer(ask, task, data, {"proof", "retained", "faithful"})
        proof = vote["proof"]
        if not isinstance(proof, dict) or set(proof) != set(claims):
            raise ValueError("Incomplete statement audit")
        blocked, pages = [], set()
        for key, text in claims.items():
            refs = proof[key]
            if not subset(refs, evidence) or _conflict(text, [evidence[k]["quote"] for k in refs]):
                blocked.append(key)
            else:
                pages.update(evidence[k]["page"] for k in refs)
        ok = not blocked and vote["faithful"] is True and vote["retained"] is True
        return dict(note=number, passed=ok, blocked=blocked, pages=sorted(pages), vote=vote)
    except FAILURES as exc:
        return dict(note=number, passed=False, blocked=list(claims), pages=[], issue=type(exc).__name__)


def _grounded(window: Window, group: Row, candidate: list[Row], notes: list[Row]) -> bool:
    """A positive vote elsewhere must not clear an unsupported repair."""
    pos, previous = locations(window.draft)[group["target"]]
    audit = notes[pos - 1]
    text = group["edit"].strip() or previous
    claims = statements(candidate[pos - 1])
    parts = set(clauses(text))
    bound = [k for k, s in claims.items() if k.startswith("body.") and s in parts]
    if {claims[k] for k in bound} != parts:
        return False
    if not bound or set(bound).intersection(audit["blocked"]):
        return False
    proof = audit["vote"]["proof"]
    return set(group["focus"]) <= {ref for key in bound for ref in proof[key]}


def compare(window: Window, plan: list[Row], ask: Ask) -> Row:
    """One edit pass, then independent checks of each finding and the whole candidate."""
    if sha256(window.pdf.read_bytes()).hexdigest() != window.digest:
        raise ValueError("Changed PDF")
    flags = {r["id"]: r for r in window.flags}
    if sorted(i for g in plan for i in g["flags"]) != sorted(flags):
        raise ValueError("Incomplete or repeated review")
    draft_hash = canonical_hash(window.draft)
    candidate = deepcopy(window.draft)
    issues, votes, changed = [], [], set()
    applied = []
    for g in plan:
        if (not g["flags"] or {flags[i]["source"] for i in g["flags"]} != set(g["focus"])
                or any(flags[i]["sentence"] != g["sentence"] for i in g["flags"])):
            raise ValueError("Detached finding")
        review = _review(window, g, ask)
        votes.append(review)
        if not review["agrees"]:
            issues.append("unresolved_finding")
        if g["kind"] in {"core", "excess"}:
            try:
                if g["target"] in changed:
                    raise ValueError("Multiple edits for one sentence")
                candidate = apply_one(window, candidate, g)
                changed.add(g["target"])
                applied.append(g)
            except FAILURES:
                issues.append("invalid_edit")
        elif g["kind"] == "covered" and review["agrees"]:
            applied.append(g)
    notes = [_verify_note(window, i, note, ask) for i, note in enumerate(candidate)]
    if any(not _grounded(window, g, candidate, notes) for g in applied):
        issues.append("unverified_change")
    if not all(n["passed"] for n in notes):
        issues.append("note_verification")
    if {p for n in notes for p in n["pages"]} != set(window.pages):
        issues.append("unverified_page")
    try:
        _check(window.pdf, window.origin, window.digest, window.language, window.draft, candidate)
    except FAILURES as exc:
        issues.append(str(exc)[:160])
    if sha256(window.pdf.read_bytes()).hexdigest() != window.digest or draft_hash != canonical_hash(window.draft):
        raise ValueError("Input changed during verification")
    return dict(automatic_approval=False, shadow=True, findings=votes, notes=notes, issues=issues,
                proposed=sorted(changed), before=draft_hash, candidate=canonical_hash(candidate),
                rolled_back=bool(changed and issues), after=draft_hash if issues else canonical_hash(candidate))

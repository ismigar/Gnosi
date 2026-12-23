"""Score a sealed cohort only after generation. No reader or model dependency."""

from backend.domains.llm_wiki.reading_identity import canonical_hash


def assess(schedule, results, assessments, freeze, *, pilot_record=None):
    """Use one sealed reference inventory and one independent assessment per assigned work."""
    n = len(schedule)
    if (canonical_hash(schedule) != freeze or n not in (4, 12) or schedule.keys() != results.keys()
            or schedule.keys() != assessments.keys() or len({v["pdf"] for v in schedule.values()}) != n
            or len({v["work"] for v in schedule.values()}) != n):
        raise ValueError("Changed or incomplete cohort")
    subset = {k: v for k, v in schedule.items() if v["pilot"] is True}
    pilot_freeze = canonical_hash(subset)
    if n == 12:
        pilot_results = {k: results[k] for k in subset}
        pilot_rows = {k: assessments[k] for k in subset}
        if (len(subset) != 4 or pilot_record != canonical_hash([freeze, pilot_freeze, pilot_results, pilot_rows])
                or not assess(subset, pilot_results, pilot_rows, pilot_freeze)["eligible"]):
            raise ValueError("Changed or failed pilot")
    if n == 12 and (len({value.get("engine") for value in results.values()}) != 1
                    or any(not value.get("engine") for value in results.values())):
        raise ValueError("Mixed or missing engines")
    passed, essential, covered, citations, wrong, contradictions, supported, rejected = [], 0, 0, 0, 0, 0, 0, 0
    pilot = []
    for key, spec in schedule.items():
        ref = spec["ideas"]
        if spec["pilot"] is True:
            pilot.append(key)
        result = dict(results[key])
        row = assessments[key]
        seal = result.pop("seal")
        if (seal != canonical_hash(result) or seal != row["seal"] or row["freeze"] != (pilot_freeze if key in subset else freeze)
                or result["pdf_sha256"] != spec["pdf"] or result["first"] != spec["first"]
                or result["last"] != spec["first"] + 3 or result["automatic_approval"] is not False
                or result["status"] not in {"abstained", "candidate"} or not ref
                or set(ref) != row["coverage"].keys() or row["reviewed"] is not True):
            raise ValueError("Unbound or incomplete assessment")
        candidate = result["status"] == "candidate"
        edition = result.get("edition")
        if candidate != bool(edition) or (candidate and (
                result["edition_hash"] != canonical_hash(edition) or result["trace"][-1]["role"] != "verify")):
            raise ValueError("Unsealed edition")
        notes = edition["edits"] if candidate else []
        count = sum(len(note["citations"]) for note in notes)
        if candidate and (not count or any(not note["citations"] for note in notes)):
            raise ValueError("Uncited candidate")
        positions = list(row["coverage"].values())
        if (any(type(i) is not int or not 0 <= i <= len(notes) for i in positions)
                or any(type(row[k]) is not int or row[k] < 0 for k in (
                    "checked", "wrong", "contradictions", "supported", "rejected"))
                or row["checked"] != count or row["wrong"] > count or row["rejected"] > row["supported"]
                or type(row["integrity"]) is not bool):
            raise ValueError("Invalid editorial evidence")
        if (row["supported"] and not result.get("draft")) or (
                not candidate and row["supported"] != row["rejected"]):
            raise ValueError("An abstention cannot retain supported claims")
        found = sum(bool(i) for i in positions)
        if (candidate and row["integrity"] and not row["wrong"] and not row["contradictions"]
                and 100 * found >= 95 * len(ref)):
            passed.append(key)
        covered += found
        essential += len(ref)
        citations += count
        wrong += row["wrong"]
        contradictions += row["contradictions"]
        supported += row["supported"]
        rejected += row["rejected"]
    if len(pilot) != 4:
        raise ValueError("Pilot membership changed")
    critical = bool(wrong or contradictions)
    ok = not critical and len(set(pilot).intersection(passed)) >= 3
    if n == 12:
        ok = (ok and len(passed) >= 11 and 100 * covered >= 95 * essential
              and supported > 0 and 100 * rejected <= 5 * supported)
    return dict(passed=passed, assigned=n, eligible=ok, essential=essential, covered=covered, citations=citations,
                incorrect=wrong, contradictions=contradictions, supported=supported, rejected=rejected)


def check_holdout(schedule, retired_works, retired_pdfs):
    for entry in schedule.values():
        for key, retired in (("work", retired_works), ("pdf", retired_pdfs)):
            value = entry.get(key)
            if not isinstance(value, str) or not value or value.strip() != value or value in retired:
                raise ValueError("Reused or unidentified work")


def _complete_trace(roles, repairs):
    if type(repairs) is not int or not 0 <= repairs <= 2 or roles[:3] != ["inventory", "read", "review"]:
        return False
    remaining = roles[3:]
    for _ in range(repairs):
        # A veto may come from the reviewer, local validation or the final verifier.
        if remaining[:1] == ["verify"]:
            remaining = remaining[1:]
        if remaining[:2] != ["edit", "review"]:
            return False
        remaining = remaining[2:]
    return remaining == ["verify"]


def strategy_gate(schedule, results, assessments, freeze, *, engine, retired_works, retired_pdfs,
                  prior_failures, pilot_record=None):
    """Evaluator only. Never include these inputs in any model request or authorize spending."""
    if type(prior_failures) is not int or prior_failures < 0:
        raise ValueError("Missing attempt history")
    if prior_failures >= 2:
        return {"decision": "design_review"}
    if not engine:
        raise ValueError("Missing engine")
    check_holdout(schedule, retired_works, retired_pdfs)
    for field in ("qualification_key", "verifier_key"):
        if len({r.get(field) for r in results.values()}) != 1:
            raise ValueError("Mixed model profiles")
    for result in results.values():
        if (result.get("engine") != engine or result.get("shared_model") is not False
                or not result.get("verifier_key") or not result.get("qualification_key")
                or result.get("mode") != "metered"):
            raise ValueError("Missing independent live evidence")
        if result["status"] == "candidate":
            trace = result["trace"]
            roles = [event["role"] for event in trace]
            if (not result.get("inventory") or not result.get("anchors") or "quarantine" in result
                    or not _complete_trace(roles, result.get("repairs"))
                    or any(not event.get("response") for event in trace)):
                raise ValueError("Incomplete autonomous path")
    score = assess(schedule, results, assessments, freeze, pilot_record=pilot_record)
    decision = "advance" if score["eligible"] else "design_review" if prior_failures else "stop"
    return dict(decision=decision, score=score)

"""Score a sealed cohort only after generation. No reader or model dependency."""
from decimal import Decimal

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


def project(*, spent_usd: Decimal, completed_pages: int, pages: int, eur_per_usd: Decimal):
    """Planning scenario. Charge all attempts against completed pages. Never grant funds."""
    if (not spent_usd.is_finite() or spent_usd <= 0 or not eur_per_usd.is_finite() or eur_per_usd <= 0
            or any(type(i) is not int or i <= 0 for i in (completed_pages, pages))):
        raise ValueError("No complete cost sample")
    estimate = spent_usd * pages * eur_per_usd / completed_pages
    return dict(estimate_eur=estimate, within_target=estimate <= 3, exceeds_ceiling=estimate > 5)


def release_extension(schedule, results, assessments, *, freeze, pilot_freeze, engine, pilot_engine):
    """Evaluator-side only. Export eight PDF selectors without answer keys after a verified pilot."""
    if (canonical_hash(schedule) != freeze or len(schedule) != 12 or not engine or engine != pilot_engine
            or len({v["work"] for v in schedule.values()}) != 12
            or len({v["pdf"] for v in schedule.values()}) != 12
            or any(not v["ideas"] or type(v["pilot"]) is not bool for v in schedule.values())):
        raise ValueError("Invalid or changed holdout")
    pilot = {k: v for k, v in schedule.items() if v["pilot"]}
    if any(result.get("engine") != engine for result in results.values()):
        raise ValueError("Pilot used another engine")
    if len(pilot) != 4 or not assess(pilot, results, assessments, pilot_freeze)["eligible"]:
        raise ValueError("Pilot failed")
    release = dict(engine=engine, samples=[dict(pdf=v["pdf"], first=v["first"])
                                       for v in schedule.values() if not v["pilot"]])
    return release, canonical_hash([freeze, pilot_freeze, results, assessments])


def book_envelope(pages: int, eur_per_usd: Decimal, *, reserve: Decimal = Decimal("0.20")):
    """Budget backwards from a whole book including final checks. Does not grant API use."""
    from decimal import ROUND_FLOOR

    if (type(pages) is not int or pages <= 0 or not eur_per_usd.is_finite() or eur_per_usd <= 0
            or not reserve.is_finite() or not 0 <= reserve < 1):
        raise ValueError("Invalid book cost assumptions")
    unit = Decimal("0.00000001")
    result = {}
    for euros in (1, 3, 5):
        cap = (Decimal(euros) / eur_per_usd).quantize(unit, rounding=ROUND_FLOOR)
        per_page = (cap * (1 - reserve) / pages).quantize(unit, rounding=ROUND_FLOOR)
        result[euros] = dict(total_usd=cap, page_usd=per_page, final_usd=cap - per_page * pages)
    return result

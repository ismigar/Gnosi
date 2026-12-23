"""Score a sealed cohort only after generation. No reader or model dependency."""
from decimal import Decimal

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_cohort_score import assess, check_holdout, strategy_gate


def project(*, spent_usd: Decimal, completed_pages: int, pages: int, eur_per_usd: Decimal):
    """Planning scenario. Charge all attempts against completed pages. Never grant funds."""
    if (not spent_usd.is_finite() or spent_usd <= 0 or not eur_per_usd.is_finite() or eur_per_usd <= 0
            or any(type(i) is not int or i <= 0 for i in (completed_pages, pages))):
        raise ValueError("No complete cost sample")
    estimate = spent_usd * pages * eur_per_usd / completed_pages
    return dict(estimate_eur=estimate, within_target=estimate <= 3, exceeds_ceiling=estimate > 5)


def release_extension(schedule, results, assessments, *, freeze, pilot_freeze, engine, pilot_engine,
                      retired_works, retired_pdfs, prior_failures):
    """Evaluator-side only. Export eight PDF selectors without answer keys after a verified pilot."""
    if (canonical_hash(schedule) != freeze or len(schedule) != 12 or not engine or engine != pilot_engine
            or len({v["work"] for v in schedule.values()}) != 12
            or len({v["pdf"] for v in schedule.values()}) != 12
            or any(not v["ideas"] or type(v["pilot"]) is not bool for v in schedule.values())):
        raise ValueError("Invalid or changed holdout")
    pilot = {k: v for k, v in schedule.items() if v["pilot"]}
    if any(result.get("engine") != engine for result in results.values()):
        raise ValueError("Pilot used another engine")
    check_holdout(schedule, retired_works, retired_pdfs)
    decision = strategy_gate(pilot, results, assessments, pilot_freeze, engine=engine,
                             retired_works=retired_works, retired_pdfs=retired_pdfs,
                             prior_failures=prior_failures)
    if len(pilot) != 4 or decision["decision"] != "advance":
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

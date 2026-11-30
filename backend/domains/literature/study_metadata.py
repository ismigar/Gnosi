"""Provider-reported scholarly metadata and matching for literature searches."""

from __future__ import annotations

from typing import Any

_STUDY_DESIGNS = frozenset({
    "randomized-controlled-trial",
    "clinical-trial",
    "observational-study",
    "case-report",
    "systematic-review",
    "meta-analysis",
    "study-protocol",
})
_DESIGN_ALIASES = {
    "randomised-controlled-trial": "randomized-controlled-trial",
    "randomized-controlled-trials": "randomized-controlled-trial",
    "controlled-clinical-trial": "clinical-trial",
    "clinical-trial-protocol": "study-protocol",
    "case-reports": "case-report",
    "cohort-study": "observational-study",
    "case-control-study": "observational-study",
    "cross-sectional-study": "observational-study",
}
_RETRACTION_TYPES = {"retracted-publication", "retractedin"}
_PREPRINT_TYPES = {"preprint", "posted-content"}
SCHOLARLY_FILTER_KEYS = frozenset({
    "study_design", "study_population", "journal", "publisher", "exclude_retracted",
    "min_sample_size", "max_study_duration_days", "study_country", "journal_quartile",
    "exclude_preprints",
})


def _slug(value: str) -> str:
    return "-".join(value.strip().lower().replace("-", " ").split())


def string_values(values: Any) -> list[str]:
    if isinstance(values, str):
        values = values.split(";")
    if not isinstance(values, (tuple, list)):
        return []
    return list(dict.fromkeys(item.strip() for item in values if isinstance(item, str) and item.strip()))


def study_designs(values: Any) -> list[str]:
    labels = [
        item.get("display_name") or str(item.get("id") or "").rsplit("/", 1)[-1]
        if isinstance(item, dict) else item
        for item in values
    ] if isinstance(values, (list, tuple)) else values
    slugs = (_slug(label) for label in string_values(labels))
    known = (_DESIGN_ALIASES.get(slug, slug) for slug in slugs)
    return list(dict.fromkeys(slug for slug in known if slug in _STUDY_DESIGNS))


def study_populations(values: Any) -> list[str]:
    population = {"human": "humans", "humans": "humans", "animal": "animals", "animals": "animals"}
    return list(dict.fromkeys(population[label.lower()] for label in string_values(values) if label.lower() in population))


def publication_is_retracted(values: Any) -> bool | None:
    """A PubMed retraction notice is distinct from the affected publication."""
    return True if any(_slug(label) in _RETRACTION_TYPES for label in string_values(values)) else None


def is_retracted(work: dict[str, Any]) -> bool:
    """Identify known retractions, including older provider-tagged snapshots."""
    return work.get("is_retracted") is True or publication_is_retracted(work.get("type")) is True


def _normalized_names(values: Any) -> set[str]:
    return {name.casefold() for name in string_values(values)}


def _text_matches(value: Any, desired: Any) -> bool:
    return not isinstance(desired, str) or not desired.strip() or (
        isinstance(value, str) and desired.strip().casefold() in value.casefold()
    )


def matches_scholarly_filters(work: dict[str, Any], filters: dict[str, Any]) -> bool:
    design = filters.get("study_design")
    population = filters.get("study_population")
    country = filters.get("study_country")
    if design and design not in study_designs(work.get("study_designs")):
        return False
    if population and population not in study_populations(work.get("study_populations")):
        return False
    if isinstance(country, str) and country.strip() and country.strip().casefold() not in _normalized_names(work.get("study_countries")):
        return False
    publication = work.get("publication") or {}
    if not isinstance(publication, dict):
        publication = {}
    if not _text_matches(publication.get("container_title"), filters.get("journal")):
        return False
    if not _text_matches(publication.get("publisher"), filters.get("publisher")):
        return False
    minimum = filters.get("min_sample_size")
    sample = work.get("sample_size")
    if type(minimum) is int and minimum > 0 and (type(sample) is not int or sample < minimum):
        return False
    maximum = filters.get("max_study_duration_days")
    duration = work.get("study_duration_days")
    if type(maximum) is int and maximum >= 0 and (type(duration) is not int or not 0 <= duration <= maximum):
        return False
    quartile = filters.get("journal_quartile")
    actual_quartile = work.get("journal_quartile")
    if type(quartile) is int and 1 <= quartile <= 4 and (type(actual_quartile) is not int or quartile != actual_quartile):
        return False
    if filters.get("exclude_retracted") is True and is_retracted(work):
        return False
    work_type = str(work.get("type") or "").strip().casefold()
    return filters.get("exclude_preprints") is not True or (
        work.get("is_preprint") is not True
        and ("preprint" != work_type)
        and (work.get("is_preprint") is False or work_type not in _PREPRINT_TYPES)
    )

"""Score a blinded human assessment per book. Multiple ideas may share one note."""
from __future__ import annotations

import math


def score(*, approved: set[str], recovered: dict[str, set[str]], published: set[str],
          redundant: set[str], citations: int, verified: int, serious: int,
          annotations: int, preserved: int, complete_usd: float | None) -> dict[str, float | int | None]:
    """Use a fixed reference denominator. Repeated evidence never earns extra credit."""
    if not approved or not set(recovered) <= approved or not redundant <= published:
        raise ValueError("Invalid reference or publication inventory")
    if any(not ids or not ids <= published for ids in recovered.values()):
        raise ValueError("Every recovered idea needs a published note")
    if any(type(n) is not int or n < 0 for n in (citations, verified, serious, annotations, preserved)):
        raise ValueError("Counts must be non-negative integers")
    if verified > citations or preserved > annotations:
        raise ValueError("Invalid review counts")
    if complete_usd is not None and (not math.isfinite(complete_usd) or complete_usd < 0):
        raise ValueError("Invalid cost")
    return dict(coverage=len(recovered) / len(approved), ideas=len(recovered), notes=len(published),
                citation_accuracy=verified / citations if citations else None, serious=serious,
                retention=preserved / annotations if annotations else None,
                redundant_notes=len(redundant),
                notes_per_idea=len(published) / len(recovered) if recovered else None,
                usd_per_idea=complete_usd / len(recovered) if recovered and complete_usd is not None else None)

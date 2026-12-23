"""Reconcile final note fields with their cited evidence after editorial changes."""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any
from hashlib import sha256

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.claim_alignment import incompatible
from backend.domains.llm_wiki.editorial_pending import flag
from backend.domains.llm_wiki.quantity_checks import discrepancies
from backend.domains.llm_wiki.writing_pending_messages import _pending_language, editorial_warnings


def _issues(text: str, quotes: list[str]) -> list[str]:
    if not text or any(text.rstrip(".!?") == q.rstrip(".!?") for q in quotes):
        return []
    if incompatible(text, quotes):
        return ["claim_alignment"]
    # Numeric cautions must still be resolved for the final field. Joining the
    # title to the body can hide conflicts or count the same quantity twice.
    if not any(c.isnumeric() for c in text):
        return []
    return discrepancies({"body_md": text, "citations": [{"quote": q} for q in quotes]})


def _fingerprint(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def check_final_notes(notes: list[dict[str, object]], warnings: list[str], language: str = "en", *,
                      origins: Sequence[dict[str, Any]] = ()) -> None:
    """Keep contrast recognition local to Catalan review, including resumed plans."""
    from backend.domains.llm_wiki.note_language import _code
    from backend.domains.llm_wiki.parallel_contrast import bilingual_trial, trial_active

    if _code(language) == "ca" and not trial_active():
        with bilingual_trial():
            _check_notes(notes, warnings, language, origins if _code(language) == "ca" else ())
    else:
        _check_notes(notes, warnings, language, origins if _code(language) == "ca" else ())


def _check_notes(notes: list[dict[str, object]], warnings: list[str], language: str,
                 origins: Sequence[dict[str, Any]]) -> None:
    for note in notes:
        if note.get("review_status") == "pending":
            continue
        quotes = [str(c["quote"]) for c in records(note.get("citations")) if c.get("quote")]
        if not quotes:
            continue
        checks = {field: issues for field in ("title", "body_md")
                  if (issues := _issues(str(note.get(field, "")).strip(), quotes))}
        if origins and checks.get("body_md") == ["claim_alignment"]:
            from .running_head import verified_heading
            from .parallel_contrast import bilingual_trial
            if heading := verified_heading(note, origins):
                with bilingual_trial([heading]):
                    if remaining := _issues(str(note["body_md"]).strip(), quotes):
                        checks["body_md"] = remaining
                    else:
                        del checks["body_md"]
        if checks:
            note.update(flag(note, "title" if "title" in checks else "context"))
            note["claim_findings"] = {
                field: {"issues": issues, "claim": _fingerprint(str(note[field])),
                        "quotes": [_fingerprint(q) for q in quotes]}
                for field, issues in checks.items()
            }
            note["review_language"] = language
            locale = _pending_language(note)
            fields = {
                "ca": ("el títol", "el text de la nota", "el títol i el text de la nota"),
                "es": ("el título", "el texto de la nota", "el título y el texto de la nota"),
                "fr": ("le titre", "le texte de la note", "le titre et le texte de la note"),
                "en": ("the title", "the note body", "the title and note body"),
            }[locale]
            target = fields[2 if len(checks) == 2 else 0 if "title" in checks else 1]
            note["review_reason"] = {
                "ca": f"Contrasta {target} amb les cites originals. Comprova el sentit i les xifres.",
                "es": f"Contrasta {target} con las citas originales. Comprueba el sentido y las cifras.",
                "fr": f"Comparez {target} aux citations originales. Vérifiez le sens et les chiffres.",
                "en": f"Compare {target} with the original quotations. Check the meaning and figures.",
            }[locale]
            warnings.extend(w for w in editorial_warnings([note], language) if w not in warnings)

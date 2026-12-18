"""Localized prose for unresolved reading-note reviews."""

from __future__ import annotations

import re


_PENDING_REVIEW_TEXT = {
    "ca": ("Pendent de revisió", "La revisió conjunta no s’ha completat per a aquesta nota.",
           "S’han retirat les cites que no s’han pogut verificar."),
    "es": ("Pendiente de revisión", "La revisión conjunta no se ha completado para esta nota.",
           "Se han retirado las citas que no se han podido verificar."),
    "fr": ("En attente de révision", "La révision d’ensemble de cette note n’est pas terminée.",
           "Les citations non vérifiables ont été retirées."),
    "en": ("Review pending", "The joint review of this note is not complete.",
           "Citations that could not be verified have been removed."),
}


def _pending_language(note: dict[str, object]) -> str:
    language = str(note.get("review_language") or "").casefold().strip()
    lang = {"català": "ca", "catalan": "ca", "español": "es", "castellano": "es", "spanish": "es",
            "français": "fr", "french": "fr", "english": "en"}.get(language, language.split("-", 1)[0])
    return lang if lang in _PENDING_REVIEW_TEXT else "en"


def _pending_review_labels(note: dict[str, object]) -> tuple[str, str, str]:
    return _PENDING_REVIEW_TEXT[_pending_language(note)]


def _pending_excerpt_text(note: dict[str, object]) -> tuple[str, str]:
    return {
        "ca": ("Fragment de la font", "L’esborrany necessita correccions. Consulta el fragment original verificat."),
        "es": ("Fragmento de la fuente", "El borrador necesita correcciones. Consulta el fragmento original verificado."),
        "fr": ("Extrait de la source", "Le brouillon doit être corrigé. Consultez l’extrait original vérifié."),
        "en": ("Source excerpt", "The draft needs corrections. See the verified original excerpt."),
    }[_pending_language(note)]


def _pending_review_reason(note: dict[str, object]) -> str:
    _, generic, removed = _pending_review_labels(note)
    if note.get("review_stage") == "editorial":
        from backend.domains.llm_wiki.editorial_pending import reason
        generic = reason(note, _pending_language(note))
    if note.get("review_stage") == "independent":
        generic = {
            _PENDING_REVIEW_TEXT["ca"][1]: "La revisió independent no s’ha completat per a aquesta nota.",
            _PENDING_REVIEW_TEXT["es"][1]: "La revisión independiente no se ha completado para esta nota.",
            _PENDING_REVIEW_TEXT["fr"][1]: "La révision indépendante de cette note n’est pas terminée.",
            _PENDING_REVIEW_TEXT["en"][1]: "The independent review of this note is not complete.",
        }[generic]
    detail = re.sub(r"^(?:note|nota)[_ ]\d+\s*:\s*", "", " ".join(str(note.get("review_reason") or "").split()),
                    flags=re.IGNORECASE)[:400]
    withheld = _pending_excerpt_text(note)[1] if note.get("review_placeholder") else ""
    return " ".join(text for text in (generic, detail, removed if note.get("review_citations_removed") else "", withheld) if text)


def _pending_review_notice(note: dict[str, object]) -> str:
    if note.get("review_status") != "pending":
        return ""
    label, _, _ = _pending_review_labels(note)
    reason = re.sub(r"([\\`*_{}\[\]<>|~])", r"\\\1", _pending_review_reason({**note, "review_placeholder": False}))
    return f"> **{label}.** {reason}\n\n"


def editorial_warnings(notes: list[dict[str, object]], language: str) -> list[str]:
    """Keep the original title searchable even when a previous verified page is protected."""
    from backend.domains.llm_wiki.editorial_pending import pending
    result = []
    for note in notes:
        if pending(note):
            note.setdefault("review_language", language)
            result.append(f"{_pending_review_labels(note)[0]} · {note['title']} — {_pending_review_reason(note)}")
    return result

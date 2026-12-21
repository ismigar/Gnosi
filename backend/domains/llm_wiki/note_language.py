"""Keep generated note prose in the source language, without translating evidence."""
from __future__ import annotations

from collections import Counter
import re
from typing import TYPE_CHECKING

from backend.domains.llm_wiki.chunking import records
from backend.domains.llm_wiki.reading_language import _WORDS, reading_language

if TYPE_CHECKING:
    from backend.domains.llm_wiki.contextual_reading import ContextualReader


_LANGUAGE = {
    "ca": ("Catalan", "català", "catalán", "cat"),
    "es": ("Spanish", "español", "castellano", "castellà", "spa"),
    "en": ("English", "anglès", "inglés", "eng"),
    "fr": ("French", "français", "francès", "francés", "fra", "fre"),
}
_CODES = {alias.casefold(): code for code, aliases in _LANGUAGE.items() for alias in (code, *aliases)}
_WORD = re.compile(r"[^\W\d_]+")
# Markdown and literal evidence are not language votes. Preserve these spans
# (including multiplicity) when the model translates the surrounding prose.
_LITERAL = re.compile(
    r'\x60{3}[\s\S]*?\x60{3}|\x60[^\x60\n]+\x60|\[\[[^\]\n]+\]\]|\[[^\]\n]+\]\([^)\n]+\)|'
    r'https?://[^\s<]+|«[^»\n]+»|“[^”\n]+”|„[^“\n]+“|(?<!\w)"[^"\n]+"|(?<!\w)\d+(?:[.,]\d+)*%?'
)
# Characteristic prose forms, useful in short titles. Shared words are never votes.
_PROSE = {
    "ca": "visió índexs índex navegació orientació trobem ofereixen mostra ajuda serveix"
          " potser aquestes afegeix assegura suggereix sinó mitjançant aleshores així mateix llavors gairebé sovint gaire prou cadascú són segueix segueixen permeten haurien haurà estarien siguin sigui segons ésser ofereix eina eines escollir triar escau endavant enrere establir darrer tanmateix doncs",
    "es": "y índice índices navegación orientación visión orienta encontramos ofrecen muestra brinda"
          " sirve quizá añade subyacente sugiere fichas ficha caja además asimismo cuando permite antes primero necesarias otras",
    "en": "index indexes indexing navigation orientation structure underlying provides helps enables",
    "fr": "indices navigation repérage orientation sous-jacente fournit aide aperçu montrer fiches"
          " peuvent facilitent faciliter davantage",
}
_ALL = {code: words | set(_WORD.findall(_PROSE[code])) for code, words in _WORDS.items()}
_MARKERS = {code: words.difference(*(v for k, v in _ALL.items() if k != code)) for code, words in _ALL.items()}


def _code(language: str) -> str:
    """Accept labels and BCP 47 variants; don't invent a target for unknown labels."""
    key = language.strip().casefold().replace("_", "-")
    return _CODES.get(key) or _CODES.get(key.split("-")[0], "")


def draft_language_instruction(language: str) -> str:
    """Resolve common source metadata (for example ES) to an explicit prose instruction."""
    code = _code(language)
    if not code:
        return ""
    target = _LANGUAGE[code][0]
    return (f" Write every note title and body, as well as coverage explanations, in {target} ({code})."
            " Do not infer the output language from the app locale, reference drafts or a neighbouring quotation."
            " Keep all literal quotations in their original wording and language.")


def _votes(prose: str) -> dict[str, int]:
    tokens = Counter(_WORD.findall(_LITERAL.sub(" ", prose).casefold()))
    return {code: len(words.intersection(tokens)) for code, words in _MARKERS.items()}


def _foreign(prose: str, expected: str) -> bool:
    scores = _votes(prose)
    # A single word, a name or an internationally shared term cannot decide.
    return any(score >= max(2, 2 * scores[expected] + 1)
               for code, score in scores.items() if code != expected)


def _confident(prose: str, expected: str) -> bool:
    scores = _votes(prose)
    return scores[expected] >= 2 and scores[expected] > max(v for k, v in scores.items() if k != expected)


def mismatched_fields(note: dict[str, object], language: str) -> tuple[str, ...]:
    expected = _code(language)
    if not expected:
        return ()
    title = str(note.get("title", ""))
    body = str(note.get("body_md", ""))
    foreign_body = _foreign(body, expected) or any(
        _foreign(part, expected) and max(_votes(part).values()) >= 3 for part in body.split("\n\n")
    )
    # A short title with too few words to classify often follows the language
    # of its body. Repair it with the body unless it is clearly in the target.
    foreign_title = _foreign(title, expected) or (foreign_body and not _confident(title, expected))
    return (("title",) if foreign_title else ()) + (("body_md",) if foreign_body else ())


_EXCERPTS = {
    "ca": ("Fragment de la font", "Consulta el fragment original verificat."),
    "es": ("Fragmento de la fuente", "Consulta el fragmento original verificado."),
    "en": ("Source excerpt", "See the verified original excerpt."),
    "fr": ("Extrait de la source", "Consultez l’extrait original vérifié."),
}


def reviewed_note_language(note: dict[str, object], prior: dict[str, object] | None, language: str,
                           *, required_correction: bool = False) -> dict[str, object]:
    """Decline wrong-language prose without changing already-bound quotation evidence.

    Keep an eligible same-scope draft only as pending. When a reviewed correction changed
    the title or was required, showing the prior claim could undo a substantive correction.
    Instead keep the bound source as a clearly labelled, non-substantive excerpt.
    """
    from backend.domains.llm_wiki.editorial_pending import flag

    code = _code(language)
    if not code or "_review_omission" in note or not mismatched_fields(note, code):
        return note
    if (prior is not None and not required_correction and prior.get("title") == note.get("title")
            and prior.get("source_segment_id") == note.get("source_segment_id")
            and not prior.get("source_limitations") and not note.get("source_limitations")
            and prior.get("citations") == note.get("citations") and not mismatched_fields(prior, code)):
        return {**flag(prior, "language"), "review_language": code}
    title, body = _EXCERPTS[code]
    # Citations have already been bound and validated by the review/replay.
    # Preserve the excerpt rather than letting a language error bypass those gates.
    return {**flag(note, "language"), "title": title, "body_md": body, "review_language": code,
            "review_reason": "", "review_placeholder": True}


def enforce_note_language(notes: list[dict[str, object]], reader: ContextualReader, *,
                          offline: bool = False) -> list[dict[str, object]]:
    """Repair only confidently foreign fields. Never resend the source or edit citations."""
    from backend.domains.llm_wiki.contextual_reading import fingerprint
    from backend.domains.llm_wiki.reading_quality import prose_issues
    from backend.domains.llm_wiki.semantic_contracts import TEXT, obj, validate_schema

    language = reading_language(reader.language, reader.chunks, {})
    expected = _code(language)
    if not expected:
        return notes
    localized: list[dict[str, object]] = []
    for note in notes:
        fields = mismatched_fields(note, expected)
        if not fields:
            localized.append(note)
            continue
        if offline:
            raise RuntimeError("The saved review contains notes in another language. Resume processing to correct them before publishing.")
        prose = {field: str(note[field]) for field in fields}
        schema = obj({field: TEXT for field in fields})
        evidence = [{"text": c.get("quote", "")} for c in records(note.get("citations"))]
        title = _LANGUAGE[expected][0]
        request: dict[str, object] = {
            "reading_engine": "semantic",
            "output_schema": schema,
            "instruction": f"Translate only the supplied reading-note fields into {title} ({expected}). "
            "Preserve meaning, attribution, negation, qualifications, numbers, Markdown links, "
            "code and all verbatim quotations. Do not add, omit or reinterpret claims. "
            "Do not translate any literal quotation. Return only the requested fields.",
            "prose": prose,
        }

        from backend.domains.llm_wiki.claim_predicates import translation_changed

        def validate(answer: dict[str, object]) -> None:
            validate_schema(answer, schema)
            for field, raw in prose.items():
                changed = str(answer[field]).strip()
                if not changed:
                    raise ValueError(f"{field} must be written in {title}")
                if Counter(_LITERAL.findall(raw)) != Counter(_LITERAL.findall(changed)):
                    raise ValueError(f"{field} must preserve its quotations, links, code and numbers verbatim")
                if translation_changed(raw, changed):
                    raise ValueError(f"{field} must preserve the direction, negation, scope and measurements of the original")
            if mismatched_fields({**note, **answer}, expected):
                raise ValueError(f"Reading note prose must be written in {title}")
            if issues := prose_issues({**note, **answer}, evidence, expected):
                raise ValueError(" ".join(issues))

        key = "source-language-" + fingerprint([expected, prose])[:24]
        replacement = reader.ask(key, "source-language", request, validate, schema)
        localized.append({**note, **{field: str(replacement[field]).strip() for field in fields}})
    return localized

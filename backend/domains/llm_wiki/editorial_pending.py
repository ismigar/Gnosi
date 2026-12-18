"""Preserve grounded notes when an optional editorial change is inconclusive."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from backend.domains.llm_wiki.chunking import record, records
from backend.domains.llm_wiki.semantic_context import terms

if TYPE_CHECKING:
    from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch


_REASONS = {
    "language": {
        "ca": "La revisió ha barrejat idiomes. Revisa la redacció abans de donar la fitxa per bona.",
        "es": "La revisión mezcló idiomas. Revisa la redacción antes de aprobar la ficha.",
        "fr": "La révision a mélangé des langues. Vérifiez le texte avant de valider la fiche.",
        "en": "The review mixed languages. Check the wording before approving the note.",
    },
    "title": {
        "ca": "Revisa si el títol expressa la idea que justifiquen les cites.",
        "es": "Revisa si el título expresa la idea que justifican las citas.",
        "fr": "Vérifiez si le titre exprime l’idée étayée par les citations.",
        "en": "Check whether the title expresses the idea supported by the citations.",
    },
    "context": {
        "ca": "Comprova si la nota s’entén sense consultar cap altre passatge.",
        "es": "Comprueba si la nota se entiende sin consultar otro pasaje.",
        "fr": "Vérifiez si la note se comprend sans consulter un autre passage.",
        "en": "Check whether the note makes sense without looking up another passage.",
    },
    "labels": {
        "ca": "Revisa les etiquetes. La proposta n’afegia alguna sense una justificació clara.",
        "es": "Revisa las etiquetas. La propuesta añadía alguna sin una justificación clara.",
        "fr": "Vérifiez les étiquettes. La proposition en ajoutait sans justification claire.",
        "en": "Check the tags. The proposed change added a tag without clear support.",
    },
    "sample": {
        "ca": "La font presenta aquest material com a exemple. Revisa a quina idea dona suport abans de validar-lo.",
        "es": "La fuente presenta este material como ejemplo. Revisa qué idea respalda antes de validarlo.",
        "fr": "La source présente ce passage comme un exemple. Vérifiez quelle idée il étaye avant de le valider.",
        "en": "The source presents this material as an example. Check which idea it supports before approving it.",
    },
    "pair": {
        "ca": "S’han conservat les dues notes. Revisa si expliquen la mateixa idea i si cal agrupar-les.",
        "es": "Se han conservado las dos notas. Revisa si explican la misma idea y si deben agruparse.",
        "fr": "Les deux notes sont conservées. Vérifiez si elles expriment la même idée et doivent être réunies.",
        "en": "Both notes were kept. Check whether they explain the same idea and should be combined.",
    },
}


def flag(note: dict[str, Any], issue: str) -> dict[str, Any]:
    return {**note, "review_status": "pending", "review_stage": "editorial", "editorial_issue": issue}


def pending(note: dict[str, object]) -> bool:
    return note.get("review_status") == "pending" and note.get("review_stage") == "editorial"


def reason(note: dict[str, object], language: str) -> str:
    return _REASONS.get(str(note.get("editorial_issue")), _REASONS["context"])[language]


def _unexplained_label(original: dict[str, object], note: dict[str, object],
                       dimensions: list[dict[str, object]]) -> bool:
    """Only question additions to an existing tag set, never infer or remove a classification."""
    for spec in dimensions:
        if spec.get("type") != "multi_select":
            continue
        key = str(spec["field_id"])
        before, after = (record(n.get("dimensions")).get(key) for n in (original, note))
        if not isinstance(before, list) or not before or not isinstance(after, list) or not set(before) < set(after):
            continue
        evidence = " ".join([str(note.get(k, "")) for k in ("title", "body_md", "classification_reason")]
                            + [str(c["quote"]) for c in records(note.get("citations"))])
        words = terms(evidence)
        for label in set(after) - set(before):
            if not terms(label) & words and not re.search(rf"(?<!\w){re.escape(label)}(?!\w)", evidence, re.I):
                return True
    return False


def _required_positions(batch: ReviewBatch, answer: dict[str, object], resolved: object) -> set[int]:
    protected = {int(str(d["note"])) - 1 for d in records(answer.get("source_limitations"))}
    protected.update(i for i, entry in enumerate(batch.entries) if entry.get("validation_issues"))
    # Saved receipts and live corrections both refer to one-based note positions.
    for source in (record(resolved).get("findings"), batch.payload.get("prior_findings"),
                   batch.payload.get("disputed_claims")):
        for finding in record(source).values():
            positions = record(finding).get("notes")
            if isinstance(positions, list):
                protected.update(i - 1 for i in positions if type(i) is int)
    return protected


def retain_originals(batch: ReviewBatch, answer: dict[str, object], notes: list[dict[str, object]],
                     dimensions: list[dict[str, object]], *, resolved: object = None) -> None:
    """Run after validating the proposed changes. Never undo a required source correction."""
    if not batch.payload.get("standalone_review"):
        return
    protected = _required_positions(batch, answer, resolved)
    # check_units already verified one-based JOINs. A merge and its dependent
    # omission are one edit. Retain both sources or the required correction.
    joins = {int(reason.split()[1]) - 1: i for i, note in enumerate(notes)
             if (reason := str(note.get("_review_omission", "")).strip()).startswith("JOIN ")}
    for i, note in enumerate(notes):
        if "_review_omission" in note or i in joins.values():
            continue
        original = batch.targets[i][2]
        if not pending(note) and _unexplained_label(original, note, dimensions):
            notes[i] = note = flag(note, "labels")
        if not pending(note) or i in protected or joins.get(i) in protected:
            continue
        if i in joins:
            notes[joins[i]] = flag(batch.targets[joins[i]][2], "pair")
        notes[i] = flag(original, "pair" if i in joins else str(note["editorial_issue"]))

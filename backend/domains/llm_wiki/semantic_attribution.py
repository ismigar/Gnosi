"""Verifiable dispositions for claims reported by a source, not independent fact checks."""
from __future__ import annotations

import re
from typing import Any
import unicodedata

from backend.domains.llm_wiki.chunking import record, records


_SOURCE_REPORT_LABELS = (
    "Claim reported by the source", "Afirmació atribuïda a la font",
    "Afirmación atribuida a la fuente", "Affirmation rapportée par la source",
)
_REPORT_PREFIXES = (
    "The source reports:", "La font afirma:", "La fuente afirma:", "La source rapporte :",
)
_CAVEAT_PREFIXES = (
    "The passage does not specify ", "El passatge no especifica ",
    "El pasaje no especifica ", "Le passage ne précise pas ",
)
_CAVEAT_DETAIL = {
    "reference": ("the bibliographic reference", "la referència bibliogràfica",
                  "la referencia bibliográfica", "la référence bibliographique"),
    "method": ("the study design", "el disseny de l’estudi", "el diseño del estudio", "le protocole de l’étude"),
    "population": ("the study population", "la població estudiada", "la población estudiada", "la population étudiée"),
    "measurement": ("the measurement method", "el mètode de mesura",
                    "el método de medición", "la méthode de mesure"),
    "scope": ("the conditions or scope", "les condicions o l’abast",
              "las condiciones o el alcance", "les conditions ou la portée"),
    "causality": ("how causality was established", "com es va establir la causalitat",
                  "cómo se estableció la causalidad", "comment la causalité a été établie"),
}
def source_report_decision_schema(note_count: int | None = None) -> dict[str, Any]:
    from backend.domains.llm_wiki.semantic_contracts import TEXT, obj

    note = {"type": "integer", "minimum": 1, **({"maximum": note_count} if note_count is not None else {})}
    return obj({"note": note, "evidence_quote": TEXT, "reason": TEXT, "source_report": obj({
        "attributed_statement": TEXT, "limitation": TEXT,
        "kind": {"type": "string", "enum": list(_CAVEAT_DETAIL)},
        "previous_statement": {"anyOf": [TEXT, {"type": "null"}]},
    })})


def source_report_instructions(*, informational: bool = False) -> str:
    if informational:
        return (
            " source_limitations is optional for literal, visibly attributed claims with a specific caveat."
            " Use an attributed quote and neutral source-report title as described below, or leave this field empty"
            " and use ordinary review for a careful paraphrase. Never use it to waive unrelated issues."
        ) + source_report_instructions()
    return (
        " For a source's missing reference, method, population, measurement, scope or causal evidence, do not"
        " call the omission a defective reading if the note already states what the source reports and its precise"
        " limitation. A structured source_report decision is available when you need to prove that distinction."
        " Use this automatic proof only if the cited passage explicitly states the same limitation; silence is not proof."
        " Use a neutral source-report title (Claim reported by the source / Afirmació atribuïda a la font /"
        " Afirmación atribuida a la fuente / Affirmation rapportée par la source; a colon and the exact"
        " evidence quote may follow). In the body put one line The source reports: “<literal sentence>”"
        " (or La font afirma: / La fuente afirma: / La source rapporte :) and the next line The passage does not"
        " specify <specific missing detail>. (or El passatge no especifica / El pasaje no especifica /"
        " Le passage ne précise pas). In source_report copy those whole lines exactly. Choose kind for the missing"
        " detail. Use previous_statement=null for an already qualified or first-pass note; if revising an existing"
        " note, previous_statement is the one complete previous claim or paragraph replaced by those two lines."
        " Keep unrelated prose and evidence unchanged. evidence_quote must be the full original text from the"
        " note's own cited primary passage; preserve any attribution inside the quotation. This option is not for"
        " missing source text, dropped qualifications, fabricated citations or wrong attribution."
        " Use the following exact caveat endings, by kind (EN / CA / ES / FR): "
        + "; ".join(f"{kind}: " + " / ".join(details) for kind, details in _CAVEAT_DETAIL.items()) + "."
    )


def _normalize(value: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKD", value.casefold()) if not unicodedata.combining(char))


def _qualifies(limitation: str, kind: str) -> bool:
    return limitation in {
        f"{prefix}{detail}." for prefix, detail in zip(_CAVEAT_PREFIXES, _CAVEAT_DETAIL[kind], strict=True)
    }


def _bound_complete_quote(note: dict[str, object], primary: dict[str, object],
                          sources: list[dict[str, object]], quote: str) -> bool:
    from backend.domains.llm_wiki.semantic_repairs import original_spans

    old_text = str(primary.get("text", "")).strip()
    if not quote or quote[-1] not in ".!?…" or quote != old_text:
        return False
    if not any(s.get("id") == primary.get("id") and quote == str(s.get("text", "")).strip() for s in sources):
        return False
    citations = {str(c.get("quote", "")).strip() for c in records(note.get("citations"))
                 if c.get("segment_id") == primary.get("id")}
    parts = [span.strip() for span in original_spans(old_text)]
    # Selected quotes may be stored as several ordered exact pieces. Never
    # retain only the lead sentence while losing its in-passage qualifications.
    return quote in citations or (len(parts) == len(set(parts)) and set(parts) <= citations)


def _source_explicitly_states_limitation(text: str, kind: str) -> bool:
    # Only a disclosed limitation is machine-certifiable. Absence of words
    # never proves absence of evidence; leave that to ordinary review.
    normalized = _normalize(text)
    prefixes = (_normalize(prefix) for prefix in _CAVEAT_PREFIXES)
    return any(re.search(r"(?:^|[.!?]\s+)" + re.escape(prefix + _normalize(detail)) + r"\.", normalized)
               for prefix in prefixes for detail in _CAVEAT_DETAIL[kind])


def _single_limit_finding(issue: str, kind: str, disputed: object) -> bool:
    """Never use one source caveat to clear a different part of a finding."""
    core = re.sub(r"^(?:note|nota)[_ ]+[1-9]\d*\s*:\s*", "", _normalize(issue).strip())
    if isinstance(disputed, str) and disputed:
        for left, right in (("«", "»"), ("“", "”"), ('"', '"')):
            for label in ("disputed assertion: ", "afirmacio discutida: ", "afirmacion discutida: "):
                suffix = label + left + _normalize(disputed) + right
                if core.endswith(suffix):
                    core = core[:-len(suffix)].rstrip()
    core = core.removesuffix(".").strip()
    allowed_prefixes = (
        *_CAVEAT_PREFIXES, "The source does not identify ", "The source does not specify ",
        "El passatge no identifica ", "La font no identifica ", "La font no especifica ",
        "El pasaje no identifica ", "La fuente no identifica ", "La fuente no especifica ",
        "La source ne précise pas ",
    )
    accepted = {_normalize(prefix + detail) for prefix in allowed_prefixes for detail in _CAVEAT_DETAIL[kind]}
    if kind == "method":
        accepted.add("the source does not identify the study design used for this report")
    return core in accepted


def valid_source_report(decision: dict[str, object], note: dict[str, object], primary: dict[str, object],
                        sources: list[dict[str, object]], *, issue: str | None = None,
                        previous: dict[str, object] | None = None) -> bool:
    """A missing detail can be acknowledged, but cannot justify unbound or upgraded wording."""
    proof = record(decision.get("source_report"))
    if set(proof) != {"attributed_statement", "limitation", "kind", "previous_statement"}:
        return False
    kind, reason = proof.get("kind"), decision.get("reason")
    if (not isinstance(kind, str) or kind not in _CAVEAT_DETAIL or not isinstance(reason, str) or not reason.strip()
            or note.get("source_segment_id") != primary.get("id") or "_review_omission" in note):
        return False
    if issue is not None and not _single_limit_finding(issue, kind, proof["previous_statement"]):
        return False
    quote = str(decision.get("evidence_quote", "")).strip()
    if not _source_explicitly_states_limitation(quote, kind):
        return False
    statement, limitation = str(proof["attributed_statement"]), str(proof["limitation"])
    if not _bound_complete_quote(note, primary, sources, quote) or not _qualifies(limitation, kind):
        return False
    if statement not in {f"{prefix} {left}{quote}{right}" for prefix in _REPORT_PREFIXES
                         for left, right in (("“", "”"), ("«", "»"), ('"', '"'))}:
        return False
    title, body = str(note.get("title", "")).strip(), str(note.get("body_md", ""))
    if title not in {formatted for label in _SOURCE_REPORT_LABELS
                     for formatted in (label, f"{label}: «{quote}»", f"{label}: “{quote}”")}:
        return False
    block = f"{statement}\n{limitation}"
    if re.search(r"(?m)^" + re.escape(block) + r"$", body) is None:
        return False
    target = proof["previous_statement"]
    if previous is None:
        return target is None and body.strip() == block
    if previous.get("source_segment_id") != primary.get("id"):
        return False
    old_body = str(previous.get("body_md", ""))
    if target is None:
        return old_body == body and body.strip() == block and previous.get("title") == note.get("title")
    if not isinstance(target, str) or not target.strip() or target.count("\n") or old_body.count(target) != 1:
        return False
    if not re.search(r"(?m)^" + re.escape(target) + r"$", old_body):
        return False
    if issue is not None and old_body.strip() != target and target not in issue:
        # Without a literal finding target, a multi-paragraph rewrite might
        # change the wrong statement while leaving the defect untouched.
        return False
    # The sole edited line is replaced by the cited claim and its source
    # limitation. Unrelated text and citation objects must survive unchanged.
    old_citations = records(previous.get("citations"))
    citations = records(note.get("citations"))
    return (old_body.replace(target, block, 1) == body
            and all(citation in citations for citation in old_citations))

def legacy_verify_request(request: dict[str, object]) -> dict[str, object]:
    """Recover a paid literal response with its former contract, then revalidate it."""
    from copy import deepcopy

    legacy = deepcopy(request)
    legacy.pop("source_continuity_pairs", None)
    if isinstance(instruction := legacy.get("instruction"), str):
        legacy["instruction"] = instruction.replace(source_report_instructions(), "")
    for name in ("output_schema", "output_contract"):
        schema = legacy.get(name)
        if not isinstance(schema, dict) or not isinstance(properties := schema.get("properties"), dict):
            continue
        properties.pop("source_limitations", None)
        def remove_report(value: object) -> None:
            if isinstance(value, dict):
                alternatives = value.get("anyOf")
                if isinstance(alternatives, list) and len(alternatives) == 2:
                    first, second = alternatives
                    if "source_report" in record(record(second).get("properties")):
                        value.clear()
                        value.update(record(first))
                for child in list(value.values()):
                    remove_report(child)
            elif isinstance(value, list):
                for child in value:
                    remove_report(child)
        remove_report(properties.get("resolution_proofs"))
    return legacy

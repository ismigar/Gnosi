"""Tests for the 3-phase concept-centered reading engine and estimator."""
from __future__ import annotations

import json
import logging
from types import SimpleNamespace
from typing import Any

from backend.domains.llm_wiki.concept_reading import (
    bind_span_quote,
    build_chapter_windows,
    choose_anchor_and_section_path,
    format_window_passages,
    run_concept,
)
from backend.domains.llm_wiki.contextual_reading import ContextualReader
from backend.domains.llm_wiki.ingestion import IngestionDependencies, IngestionPhases
from backend.domains.llm_wiki.planning import validate_ai_dimensions, validate_and_reduce_plans
from backend.domains.llm_wiki.pre_review_consolidation import MAX_MERGED_BODY_CHARS, protect_consolidation
from backend.services.reading_concept_estimate import concept_phase_estimate


def _make_origins() -> list[dict[str, object]]:
    return [
        {
            "origin_id": "orig-1",
            "input_order": 1,
            "kind": "pdf",
            "label": "Assaig sobre lectura",
            "content_hash": "hash-1",
            "segments": [
                {
                    "id": "seg-1",
                    "order": 1,
                    "text": (
                        "La comprensió profunda exigeix sintetitzar les idees en paraules pròpies "
                        "en lloc de copiar fragments aïllats sense context."
                    ),
                    "locator": {
                        "page": 12,
                        "section": "1.1 Principis",
                        "section_path": [
                            {"key": "ch1", "title": "Capítol 1 · Lectura activa"},
                            {"key": "s11", "title": "1.1 Principis"},
                        ],
                    },
                },
                {
                    "id": "seg-2",
                    "order": 2,
                    "text": (
                        "Per exemple, un estudiant que subratlla cada frase sovint recorda menys "
                        "que qui formula tres tesis pròpies al final del capítol."
                    ),
                    "locator": {
                        "page": 13,
                        "section": "1.2 Exemples",
                        "section_path": [
                            {"key": "ch1", "title": "Capítol 1 · Lectura activa"},
                            {"key": "s12", "title": "1.2 Exemples"},
                        ],
                    },
                },
                {
                    "id": "seg-3",
                    "order": 3,
                    "text": (
                        "En conclusió, en aquest capítol hem vist com llegir activament; "
                        "al següent aprofundirem en la memòria a llarg termini."
                    ),
                    "locator": {
                        "page": 14,
                        "section": "1.3 Resum",
                        "section_path": [
                            {"key": "ch1", "title": "Capítol 1 · Lectura activa"},
                            {"key": "s13", "title": "1.3 Resum"},
                        ],
                    },
                },
                {
                    "id": "seg-4",
                    "order": 4,
                    "text": (
                        "Quan tornem a la mateixa tesi setmanes després, agrupar les cites "
                        "que il·lustren el mateix principi evita la fragmentació del coneixement."
                    ),
                    "locator": {
                        "page": 45,
                        "section": "2.1 Consolidació",
                        "section_path": [
                            {"key": "ch2", "title": "Capítol 2 · Memòria i connexions"},
                            {"key": "s21", "title": "2.1 Consolidació"},
                        ],
                    },
                },
                {
                    "id": "seg-5",
                    "order": 5,
                    "text": (
                        "Tanmateix, la síntesi només funciona si es preserven les condicions "
                        "i l'atribució exacta de qui defensa cada afirmació."
                    ),
                    "locator": {
                        "page": 46,
                        "section": "2.2 Límits",
                        "section_path": [
                            {"key": "ch2", "title": "Capítol 2 · Memòria i connexions"},
                            {"key": "s22", "title": "2.2 Límits"},
                        ],
                    },
                },
            ],
        }
    ]


def test_build_chapter_windows_keeps_nested_subsections_together() -> None:
    origins = _make_origins()
    windows, spans_by_id = build_chapter_windows(origins, input_budget=64_000)
    # Short resource fits into one cohesive window instead of splitting on every H2/H3.
    assert len(windows) == 1
    assert len(spans_by_id) == 5
    formatted = format_window_passages(windows[0].spans)
    assert "[S1 | p. 12 | Capítol 1 · Lectura activa > 1.1 Principis]" in formatted
    assert "[S5 | p. 46 | Capítol 2 · Memòria i connexions > 2.2 Límits]" in formatted


def test_bind_span_quote_handles_exact_ocr_soft_hyphen_and_neighbour() -> None:
    origins = _make_origins()
    segments = origins[0]["segments"]
    assert isinstance(segments, list) and isinstance(segments[0], dict)
    segments[0]["text"] = "La comprensió pro\u00adfundíssima exigeix   sintetitzar les idees."
    windows, spans_by_id = build_chapter_windows(origins, input_budget=64_000)
    valid = [s.span_id for s in windows[0].spans]

    # OCR soft-hyphen & whitespace normalization recovers exact raw slice.
    matched = bind_span_quote("S1", "comprensió profundíssima exigeix sintetitzar", spans_by_id, valid)
    assert matched is not None
    span_obj, exact = matched
    assert span_obj.span_id == "S1"
    assert exact == "comprensió pro\u00adfundíssima exigeix   sintetitzar"

    # Neighbour fallback when span_id is off by 1.
    neighbour = bind_span_quote("S1", "subratlla cada frase sovint recorda menys", spans_by_id, valid)
    assert neighbour is not None
    assert neighbour[0].span_id == "S2"

    # Fabricated quote is rejected.
    assert bind_span_quote("S1", "aquesta frase no existeix enlloc del text", spans_by_id, valid) is None


def _make_reader(
    origins: list[dict[str, object]],
    handler: Any,
    *,
    with_reviewer: bool = True,
    checkpoints: dict[tuple[str, str], dict[str, object]] | None = None,
) -> ContextualReader:
    store = checkpoints if checkpoints is not None else {}

    def save_cp(job_id: str, key: str, value: dict[str, object]) -> None:
        store[(job_id, key)] = value

    def load_cp(job_id: str, key: str) -> object:
        return store.get((job_id, key))

    def generate_structured(prompt: str, validate: Any, timeout: int) -> tuple[str, str]:
        data = json.loads(prompt)
        answer = handler(data)
        validate(answer)
        return json.dumps(answer, ensure_ascii=False), "test-model"

    reviewer = (
        SimpleNamespace(
            identity="reviewer-v1",
            input_budget=64_000,
            count_tokens=lambda text: len(text.encode("utf-8")),
            generate_structured=generate_structured,
        )
        if with_reviewer
        else None
    )

    chunks = [
        {
            "id": "chunk-1",
            "origin_id": "orig-1",
            "origin_label": "Assaig sobre lectura",
            "kind": "pdf",
            "segments": origins[0]["segments"],
        }
    ]
    deps = IngestionDependencies(
        load_config=lambda: {},
        source_config=lambda _t: {},
        table_by_id=lambda _t: {},
        update_job=lambda *_a, **_kw: None,
        extract_sources=lambda *_a, **_kw: (origins, []),
        save_snapshot=lambda *_a, **_kw: {"snapshot_id": "snap-1"},
        chunk_origins=lambda _o: chunks,
        load_brain_index=lambda *_a: [],
        dimension_context=lambda *_a: ({}, []),
        build_prompt=lambda *_a: "",
        generate_text=lambda _prompt, *, user_message="", timeout=60: ("", "test-model"),
        generate_structured=generate_structured,
        parse_plan=lambda _t: {},
        save_checkpoint=save_cp,
        load_checkpoint=load_cp,
        reduce_plans=lambda plans, origs, dims: validate_and_reduce_plans(
            plans,
            origs,
            dims,
            normalized_text=lambda s: " ".join(str(s).split()).casefold(),
            validate_dimensions=validate_ai_dimensions,
        ),
        apply_plan=lambda *_a, **_kw: {"created": [], "updated": []},  # type: ignore[arg-type]
        sync_annotations=lambda *_a, **_kw: {},
        load_manifest=lambda *_a: {},
        save_manifest=lambda *_a: None,
        clock=lambda: 0.0,
        logger=logging.getLogger("test_concept_reading"),
        phases=IngestionPhases(reading="reading", planning="planning", writing="writing"),
        reviewer=reviewer,  # type: ignore[arg-type]
        semantic_reading=True,
        concept_reading=True,
        granularity="balanced",
        input_budget=64_000,
    )
    return ContextualReader(
        deps,
        chunks,
        origins,
        "Assaig sobre lectura",
        "Català",
        [],
        [],
        job_id="job-1",
        resume_job_id="job-1",
        granularity="balanced",
    )


def test_concept_reading_merges_n_to_1_groups_citations_and_drops_recaps() -> None:
    origins = _make_origins()
    calls: list[str] = []

    def handler(req: dict[str, Any]) -> dict[str, Any]:
        phase = req["phase"]
        calls.append(phase)
        if phase == "concept-extract":
            return {
                "chapter_thesis": "La lectura activa exigeix síntesi pròpia i agrupació de cites preservant condicions.",
                "candidate_ideas": [
                    {
                        "title": "Sintetitzar en paraules pròpies supera copiar fragments",
                        "claim": "La comprensió profunda requereix reformular idees amb context i exemples.",
                        "context_needed": "Context de lectura activa per a notes permanents.",
                        "spans": [
                            {
                                "span_id": "S1",
                                "role": "thesis",
                                "quote": "La comprensió profunda exigeix sintetitzar les idees en paraules pròpies",
                            },
                            {
                                "span_id": "S2",
                                "role": "example",
                                "quote": "un estudiant que subratlla cada frase sovint recorda menys",
                            },
                        ],
                    },
                    {
                        "title": "Transició del capítol 1",
                        "claim": "Anunci del capítol següent sobre memòria.",
                        "context_needed": "Cap.",
                        "spans": [
                            {
                                "span_id": "S3",
                                "role": "argument",
                                "quote": "al següent aprofundirem en la memòria a llarg termini",
                            }
                        ],
                    },
                    {
                        "title": "Agrupar cites evita la fragmentació",
                        "claim": "Reunir cites d'una mateixa tesi al llarg del llibre millora la comprensió.",
                        "context_needed": "Relació amb la lectura activa.",
                        "spans": [
                            {
                                "span_id": "S4",
                                "role": "argument",
                                "quote": "agrupar les cites que il·lustren el mateix principi evita la fragmentació",
                            }
                        ],
                    },
                    {
                        "title": "Límits de la síntesi: condicions i atribució",
                        "claim": "Sintetitzar només és vàlid si manté condicions i atribució exacta.",
                        "context_needed": "Rigor en notes de lectura.",
                        "spans": [
                            {
                                "span_id": "S5",
                                "role": "qualification",
                                "quote": "la síntesi només funciona si es preserven les condicions i l'atribució exacta",
                            }
                        ],
                    },
                ],
            }
        if phase == "concept-plan":
            return {
                "global_summary": "L'assaig defensa notes autònomes amb cites agrupades i fidelitat d'atribució.",
                "note_plans": [
                    {
                        "plan_id": "N1",
                        "title": "Sintetitzar en paraules pròpies i agrupar cites evita la fragmentació",
                        "candidate_ids": ["C1", "C3"],
                        "editorial_focus": "Integrar principi, exemple de l'estudiant i agrupació transversal de cites.",
                        "absorbed_examples": "Exemple de l'estudiant que subratlla cada frase.",
                        "related_plan_ids": ["N2"],
                    },
                    {
                        "plan_id": "N2",
                        "title": "La síntesi només és fidel si preserva condicions i atribució",
                        "candidate_ids": ["C4"],
                        "editorial_focus": "Explicar el límit metodològic de qualsevol síntesi.",
                        "absorbed_examples": "",
                        "related_plan_ids": ["N1"],
                    },
                ],
                "dropped_candidates": [
                    {"candidate_id": "C2", "reason": "Transició pura entre capítols sense contingut substantiu."},
                ],
            }
        if phase == "concept-draft":
            return {
                "notes": [
                    {
                        "plan_id": "N1",
                        "title": "Sintetitzar en paraules pròpies i agrupar cites evita la fragmentació",
                        "body_md": (
                            "Quan es llegeix un llibre per construir coneixement durador, copiar fragments aïllats "
                            "sense context dificulta entendre la idea mesos després. L'autor mostra que reformular "
                            "les tesis pròpies i reunir totes les cites que suporten el mateix principi —incloent-hi "
                            "exemples com el de l'estudiant que subratlla massa— evita la fragmentació. "
                            "Vegeu [[La síntesi només és fidel si preserva condicions i atribució]]."
                        ),
                        "citations": [
                            {
                                "span_id": "S1",
                                "quote": "La comprensió profunda exigeix sintetitzar les idees en paraules pròpies",
                            },
                            {
                                "span_id": "S2",
                                "quote": "un estudiant que subratlla cada frase sovint recorda menys",
                            },
                            {
                                "span_id": "S4",
                                "quote": "agrupar les cites que il·lustren el mateix principi evita la fragmentació",
                            },
                        ],
                        "properties": {},
                    },
                    {
                        "plan_id": "N2",
                        "title": "La síntesi només és fidel si preserva condicions i atribució",
                        "body_md": (
                            "Agrupar idees no vol dir diluir-ne el rigor: una nota autònoma només conserva el seu "
                            "valor epistemològic si deixa clares les condicions sota les quals val la tesi i a qui "
                            "s'atribueix cada afirmació."
                        ),
                        "citations": [
                            {
                                "span_id": "S5",
                                "quote": "la síntesi només funciona si es preserven les condicions i l'atribució exacta",
                            }
                        ],
                        "properties": {},
                    },
                ]
            }
        if phase == "concept-review":
            return {
                "decisions": [
                    {"note_index": 1, "status": "ok", "target_note": None, "revised_title": None, "revised_body_md": None, "reason": "Fidel i autònoma"},
                    {"note_index": 2, "status": "ok", "target_note": None, "revised_title": None, "revised_body_md": None, "reason": "Fidel i autònoma"},
                ]
            }
        raise AssertionError(f"Unexpected phase: {phase}")

    checkpoints: dict[tuple[str, str], dict[str, object]] = {}
    reader = _make_reader(origins, handler, with_reviewer=True, checkpoints=checkpoints)
    plan, models = run_concept(reader)

    assert calls == ["concept-extract", "concept-plan", "concept-draft", "concept-review"]
    assert plan["reviewed"] is True
    notes = plan["notes"]
    assert isinstance(notes, list) and len(notes) == 2

    # Note 1 merged C1 + C3 and grouped all 3 verbatim citations across chapters 1 and 2.
    first_cits = notes[0]["citations"]
    assert [c["segment_id"] for c in first_cits] == ["seg-1", "seg-2", "seg-4"]
    assert [c["locator"]["page"] for c in first_cits] == [12, 13, 45]

    # Dropped transition C2 is recorded in coverage and NOT published as a note.
    coverage_rows = plan["coverage"]
    assert isinstance(coverage_rows, list)
    coverage = {str(row["segment_id"]): str(row["reason"]) for row in coverage_rows}
    assert "Editorial drop:" in coverage["seg-3"]
    assert models


def test_concept_estimate_stays_within_2_to_5_eur_for_standard_and_large_books() -> None:
    runtime = SimpleNamespace(input_budget=128_000, count_tokens=lambda s: max(1, len(s) // 4))
    reviewer = SimpleNamespace(input_budget=128_000)

    def make_book(chapters: int, words_per_chapter: int) -> list[dict[str, object]]:
        segs: list[dict[str, object]] = []
        para = ("Aquesta és una frase de prova sobre filosofia i mètode científic. " * 25).strip()
        paras_per_chapter = max(1, words_per_chapter // 250)
        order = 0
        for ch in range(1, chapters + 1):
            for p in range(1, paras_per_chapter + 1):
                order += 1
                segs.append({
                    "id": f"c{ch}-p{p}",
                    "order": order,
                    "text": para,
                    "locator": {"page": order, "section_path": [{"key": f"ch{ch}", "title": f"Capítol {ch}"}]},
                })
        return [{"origin_id": "book-1", "kind": "pdf", "label": "Book", "segments": segs}]

    def usd_cost(est: dict[str, Any], in_rate: float = 2.50, out_rate: float = 10.0) -> float:
        total_in = est["input_token_bound"] + est.get("editor_input", 0)
        total_out = est["output_tokens_assumed"] + est.get("editor_output_assumed", 0)
        return (total_in / 1_000_000) * in_rate + (total_out / 1_000_000) * out_rate

    standard_est = concept_phase_estimate(runtime, make_book(10, 9_500), reviewer=reviewer, granularity="balanced")
    standard_usd = usd_cost(standard_est)
    assert 0.50 <= standard_usd <= 3.00

    large_est = concept_phase_estimate(runtime, make_book(16, 11_000), reviewer=reviewer, granularity="balanced")
    large_usd = usd_cost(large_est)
    assert large_usd <= 5.00


def test_protect_consolidation_preserves_synthesized_body_above_1250_chars() -> None:
    notes: list[dict[str, object]] = [
        {"title": "Títol 1", "body_md": "Cos 1 " * 120, "citations": [{"segment_id": "s1", "quote": "q1"}]},
        {"title": "Títol 2", "body_md": "Cos 2 " * 120, "citations": [{"segment_id": "s2", "quote": "q2"}]},
    ]
    synthesized = ("Síntesi autònoma cohesionada. " * 60).strip()  # ~1,800 chars (> old 1,250 cap, < 4,000 cap)
    assert 1250 < len(synthesized) < MAX_MERGED_BODY_CHARS
    decision: dict[str, Any] = {
        "keep": [],
        "merge": [{"into": 1, "absorb": [2], "title": "Títol unificat", "body_md": synthesized}],
        "drop": [],
    }
    protect_consolidation(notes, decision)
    assert len(decision["merge"]) == 1
    assert decision["merge"][0]["title"] == "Títol unificat"
    assert decision["merge"][0]["body_md"] == synthesized


def test_concept_reading_review_merge_into_and_checkpoint_resume() -> None:
    origins = _make_origins()
    calls: list[str] = []

    def handler(req: dict[str, Any]) -> dict[str, Any]:
        phase = req["phase"]
        calls.append(phase)
        if phase == "concept-extract":
            return {
                "chapter_thesis": "Lectura activa i agrupació.",
                "candidate_ideas": [
                    {
                        "title": "Idea A",
                        "claim": "Sintetitzar en paraules pròpies.",
                        "context_needed": "Context A",
                        "spans": [{"span_id": "S1", "role": "thesis", "quote": "sintetitzar les idees en paraules pròpies"}],
                    },
                    {
                        "title": "Idea B",
                        "claim": "Agrupar cites evita fragmentació.",
                        "context_needed": "Context B",
                        "spans": [{"span_id": "S4", "role": "argument", "quote": "agrupar les cites que il·lustren el mateix principi"}],
                    },
                ],
            }
        if phase == "concept-plan":
            return {
                "global_summary": "Síntesi i agrupació.",
                "note_plans": [
                    {"plan_id": "N1", "title": "Nota 1", "candidate_ids": ["C1"], "editorial_focus": "A", "absorbed_examples": "", "related_plan_ids": []},
                    {"plan_id": "N2", "title": "Nota 2", "candidate_ids": ["C2"], "editorial_focus": "B", "absorbed_examples": "", "related_plan_ids": []},
                ],
                "dropped_candidates": [],
            }
        if phase == "concept-draft":
            return {
                "notes": [
                    {
                        "plan_id": "N1",
                        "title": "Nota 1",
                        "body_md": "Cos autònom 1.",
                        "citations": [{"span_id": "S1", "quote": "sintetitzar les idees en paraules pròpies"}],
                        "properties": {},
                    },
                    {
                        "plan_id": "N2",
                        "title": "Nota 2",
                        "body_md": "Cos autònom 2.",
                        "citations": [{"span_id": "S4", "quote": "agrupar les cites que il·lustren el mateix principi"}],
                        "properties": {},
                    },
                ]
            }
        if phase == "concept-review":
            return {
                "decisions": [
                    {"note_index": 1, "status": "ok", "target_note": None, "revised_title": None, "revised_body_md": None, "reason": "OK"},
                    {
                        "note_index": 2,
                        "status": "merge_into",
                        "target_note": 1,
                        "revised_title": "Nota unificada a revisió",
                        "revised_body_md": "Cos unificat que integra ambdues cites sense repetició.",
                        "reason": "Reflexa la mateixa idea",
                    },
                ]
            }
        raise AssertionError(f"Unexpected phase: {phase}")

    checkpoints: dict[tuple[str, str], dict[str, object]] = {}
    reader1 = _make_reader(origins, handler, with_reviewer=True, checkpoints=checkpoints)
    plan1, _ = run_concept(reader1)
    assert len(plan1["notes"]) == 1  # type: ignore[arg-type]
    merged_note = plan1["notes"][0]  # type: ignore[index]
    assert merged_note["title"] == "Nota unificada a revisió"
    assert [c["segment_id"] for c in merged_note["citations"]] == ["seg-1", "seg-4"]

    # Second run reusing checkpoints makes ZERO new LLM calls!
    calls.clear()
    reader2 = _make_reader(origins, handler, with_reviewer=True, checkpoints=checkpoints)
    plan2, _ = run_concept(reader2)
    assert calls == []
    assert len(plan2["notes"]) == 1  # type: ignore[arg-type]


def test_concept_phase_costs_and_budget_error_propagation() -> None:
    import pytest

    from backend.domains.vault.knowledge.reading_cost_contracts import ReadingPhaseCosts
    from backend.services.reading_budget import ReadingBudgetError

    # CR-01: phase_costs matches ReadingPhaseCosts Pydantic contract.
    validated = ReadingPhaseCosts.model_validate({
        "reading_usd": 0.42,
        "visual_usd": 0.0,
        "corrections_usd": 0.0,
        "audit_usd": 1.15,
        "audit_samples": 0,
    })
    assert validated.reading_usd == 0.42 and validated.audit_usd == 1.15

    # CR-02 & CR-05: ReadingBudgetError propagates out of Phase 3b, and fallback plan_id avoids collisions.
    origins = _make_origins()

    def handler(req: dict[str, Any]) -> dict[str, Any]:
        phase = req["phase"]
        if phase == "concept-extract":
            return {
                "chapter_thesis": "Tesi.",
                "candidate_ideas": [
                    {
                        "title": "Idea 1",
                        "claim": "Claim 1",
                        "context_needed": "Ctx 1",
                        "spans": [{"span_id": "S1", "role": "thesis", "quote": "sintetitzar les idees en paraules pròpies"}],
                    },
                    {
                        "title": "Idea 2",
                        "claim": "Claim 2",
                        "context_needed": "Ctx 2",
                        "spans": [{"span_id": "S4", "role": "argument", "quote": "agrupar les cites que il·lustren el mateix principi"}],
                    },
                ],
            }
        if phase == "concept-plan":
            # Deliberately use plan_id N2 and omit C2 so fallback guard must NOT collide with N2.
            return {
                "global_summary": "Resum.",
                "note_plans": [
                    {"plan_id": "N2", "title": "Nota 2", "candidate_ids": ["C1"], "editorial_focus": "A", "absorbed_examples": "", "related_plan_ids": []},
                ],
                "dropped_candidates": [],
            }
        if phase == "concept-draft":
            plan_ids = [p["plan_id"] for p in req["note_plans"]]
            assert len(plan_ids) == 2 and len(set(plan_ids)) == 2
            return {
                "notes": [
                    {
                        "plan_id": plan_ids[0],
                        "title": "Nota 2",
                        "body_md": "Cos 1.",
                        "citations": [{"span_id": "S1", "quote": "sintetitzar les idees en paraules pròpies"}],
                        "properties": {},
                    },
                    {
                        "plan_id": plan_ids[1],
                        "title": "Idea 2",
                        "body_md": "Cos 2.",
                        "citations": [{"span_id": "S4", "quote": "agrupar les cites que il·lustren el mateix principi"}],
                        "properties": {},
                    },
                ]
            }
        if phase == "concept-review":
            raise ReadingBudgetError("budget_exceeded")
        raise AssertionError(f"Unexpected phase: {phase}")

    reader = _make_reader(origins, handler, with_reviewer=True)
    with pytest.raises(ReadingBudgetError):
        run_concept(reader)


def test_choose_anchor_skips_front_matter_blurb_and_caps_section_depth() -> None:
    origins = [
        {
            "origin_id": "book-1",
            "input_order": 1,
            "kind": "pdf",
            "label": "El método Zettelkasten",
            "segments": [
                {
                    "id": "blurb-p4",
                    "order": 1,
                    "text": "Sinopsis inicial.",
                    "locator": {
                        "page": 4,
                        "section_path": [{"key": "title", "title": "EL MÉTODO ZETTELKASTEN"}],
                    },
                },
                {
                    "id": "ch9-s1",
                    "order": 20,
                    "text": "Desarrollo profundo A.",
                    "locator": {
                        "page": 93,
                        "section_path": [
                            {"key": "part2", "title": "Seis pasos para escribir con éxito"},
                            {"key": "ch9", "title": "9 Tareas que se dividen o se entrelazan"},
                            {"key": "s91", "title": "9.1 Presta total atención a cada tarea"},
                        ],
                    },
                },
                {
                    "id": "ch9-s2",
                    "order": 25,
                    "text": "Desarrollo profundo B.",
                    "locator": {
                        "page": 96,
                        "section_path": [
                            {"key": "part2", "title": "Seis pasos para escribir con éxito"},
                            {"key": "ch9", "title": "9 Tareas que se dividen o se entrelazan"},
                            {"key": "s92", "title": "9.2 Multitarea"},
                        ],
                    },
                },
            ],
        }
    ]
    _, spans_by_id = build_chapter_windows(origins, input_budget=64_000)
    seg_to_span = {sp.segment_id: sp for sp in spans_by_id.values()}
    citations: list[dict[str, object]] = [
        {"segment_id": "blurb-p4", "quote": "Sinopsis inicial."},
        {"segment_id": "ch9-s1", "quote": "Desarrollo profundo A."},
        {"segment_id": "ch9-s2", "quote": "Desarrollo profundo B."},
    ]
    anchor_seg, clean_path = choose_anchor_and_section_path(
        citations, seg_to_span, "El método Zettelkasten: Cómo tomar notas",
    )
    assert anchor_seg == "ch9-s1"
    assert [n["key"] for n in clean_path] == ["part2", "ch9"]


def test_concept_reading_emits_resource_thesis_abstract_before_notes() -> None:
    from backend.domains.llm_wiki import resource_thesis

    origins = _make_origins()
    thesis_lines = (
        "El llibre defensa que escriure notes permanents transforma la lectura en pensament actiu.",
        "Cada idea es redacta amb paraules pròpies perquè es pugui entendre sense obrir la font original.",
        "Connectar notes per rellevància substitueix les carpetes rígides i fa emergir nous temes.",
        "Aquesta rutina evita la pàgina en blanc i converteix la recerca en un procés acumulatiu.",
    )
    tagged_summary = (
        "Mapa editorial del recurs.\n"
        "<resource-thesis>\n"
        + "\n".join(thesis_lines)
        + "\n</resource-thesis>"
    )
    seen_plan_instructions: list[str] = []

    def handler(req: dict[str, Any]) -> dict[str, Any]:
        phase = req["phase"]
        if phase == "concept-extract":
            return {
                "chapter_thesis": "Tesi.",
                "candidate_ideas": [
                    {
                        "title": "Idea 1",
                        "claim": "Claim 1",
                        "context_needed": "Ctx 1",
                        "spans": [{"span_id": "S1", "role": "thesis", "quote": "sintetitzar les idees en paraules pròpies"}],
                    },
                ],
            }
        if phase == "concept-plan":
            seen_plan_instructions.append(str(req.get("instruction") or ""))
            return {
                "global_summary": tagged_summary,
                "note_plans": [
                    {"plan_id": "N1", "title": "Nota 1", "candidate_ids": ["C1"], "editorial_focus": "A", "absorbed_examples": "", "related_plan_ids": []},
                ],
                "dropped_candidates": [],
            }
        if phase == "concept-draft":
            return {
                "notes": [
                    {
                        "plan_id": "N1",
                        "title": "Nota 1",
                        "body_md": "Cos autònom.",
                        "citations": [{"span_id": "S1", "quote": "sintetitzar les idees en paraules pròpies"}],
                        "properties": {},
                    },
                ]
            }
        if phase == "concept-review":
            return {
                "decisions": [
                    {"note_index": 1, "status": "ok", "target_note": None, "revised_title": None, "revised_body_md": None, "reason": "ok"},
                ]
            }
        raise AssertionError(f"Unexpected phase: {phase}")

    reader = _make_reader(origins, handler, with_reviewer=True)
    plan, _ = run_concept(reader)
    assert seen_plan_instructions and "<resource-thesis>" in seen_plan_instructions[0]
    extracted = resource_thesis.extract(plan["summary"])
    assert extracted == thesis_lines
    updated_body = resource_thesis.update_body("# Notes\n\n<!-- gnosi-view:def {} -->\n", extracted)
    assert updated_body.startswith("<!-- gnosi:resource-thesis ")
    assert updated_body.index("<!-- /gnosi:resource-thesis -->") < updated_body.index("# Notes")
    assert "##" not in updated_body.split("# Notes")[0]


def test_concept_forecast_uses_window_count_and_does_not_extrapolate_prior_spend() -> None:
    from backend.services import reading_progress

    plan = {
        "quoted_usd": 1.59,
        "before_usd": 2.09,
        "joint_usd": 1.52,
        "joint_calls": 14,
        "audit_usd": 0.0,
        "calls": 51,
        "chunks": 0,
        "reviewed": 0,
        "phases": {"overview": 0, "interpretation": 22, "review": 14, "independent_review": 15},
    }
    job = {
        "reading_engine": "concept",
        "phase": "planning",
        "progress": 48,
        "chunks_total": 139,
        "chunks_done": 22,
    }
    budget = {"spent_usd": 2.14, "reserved_usd": 0.0, "remaining_usd": 2.86}
    proj = reading_progress.forecast(job, budget, plan)
    assert proj["forecast_total_usd"] < 4.0
    assert proj["forecast_warning"] is False

    # Mid-drafting (progress=69%): remaining specialist cost scales down cleanly.
    job_mid = {**job, "phase": "writing", "progress": 69}
    budget_mid = {"spent_usd": 2.89, "reserved_usd": 0.0, "remaining_usd": 2.11}
    proj_mid = reading_progress.forecast(job_mid, budget_mid, plan)
    assert proj_mid["forecast_total_usd"] < 4.0
    assert proj_mid["forecast_warning"] is False


def test_choose_anchor_repairs_root_level_numbered_subsection_bookmark() -> None:
    origins = [
        {
            "origin_id": "book-1",
            "input_order": 1,
            "kind": "pdf",
            "label": "Zettelkasten",
            "segments": [
                {
                    "id": "ch11-s1",
                    "order": 10,
                    "text": "Capítulo 11.",
                    "locator": {
                        "page": 153,
                        "section_path": [
                            {"key": "part2", "title": "Seis pasos para escribir con éxito"},
                            {"key": "ch11", "title": "11 Toma notas eficaces"},
                        ],
                    },
                },
                {
                    "id": "ch11-4-s1",
                    "order": 20,
                    "text": "Añadir notas permanentes.",
                    "locator": {
                        "page": 173,
                        "section_path": [
                            {"key": "orphan-11-4", "title": "11.4 Añadir notas permanentes al Zettelkasten"},
                        ],
                    },
                },
            ],
        }
    ]
    _, spans_by_id = build_chapter_windows(origins, input_budget=64_000)
    seg_to_span = {sp.segment_id: sp for sp in spans_by_id.values()}
    anchor_seg, clean_path = choose_anchor_and_section_path(
        [{"segment_id": "ch11-4-s1", "quote": "Añadir notas permanentes."}],
        seg_to_span,
        "El método Zettelkasten",
    )
    assert anchor_seg == "ch11-4-s1"
    assert [n["key"] for n in clean_path] == ["part2", "ch11"]




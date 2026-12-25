"""Preserve original evidence while reducing optional reading work."""
from copy import deepcopy
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.adaptive_audits import expand
from backend.domains.llm_wiki.audit_groups import passage_coverage
from backend.domains.llm_wiki.quantity_checks import discrepancies, flag_quantities
from backend.domains.llm_wiki.reading_navigation import focus_review
from backend.tests.test_reading_passage_repair import attach_reviewer
from backend.tests.test_semantic_reading import setup, response
from scripts.reading_fidelity import compare, corpus, reference


def test_unheaded_pdf_localizes_one_defect_and_expands_with_more_evidence():
    sources = [dict(id=str(i), text="plain text", locator={"page": i+1}) for i in range(240)]
    chunks = [dict(id=s["id"], origin_id="book", segments=[s]) for s in sources]
    reviewed = [(c, {"notes": []}) for c in chunks]
    state = {"reading_efficiency": 1, "precise_review": 1}
    cases = []
    accepted = {}

    def add(i):
        cases.append(SimpleNamespace(primary=sources[i], chunk=chunks[i], occurrence=str(i), drafts=[]))
        accepted[str(i)] = ({"changes": [{"position": 0}]}, [])

    add(12)
    assert expand(state, reviewed, cases, accepted, set(), chunks)
    assert len(state["adaptive_passages"]) == 23 + 9 * 2
    assert not expand(deepcopy(state), reviewed, cases, accepted, set(), chunks)
    for i in range(36, 240, 24):
        add(i)
    assert expand(state, reviewed, cases, accepted, set(), chunks)
    assert set(state["adaptive_passages"]) | set(accepted) == {s["id"] for s in sources}


def test_review_navigation_keeps_sources_and_warns_about_partial_maps():
    source = {"text": "Tides track lunar cycles.", "locator": {"chapter": "Tides"}}
    reader = SimpleNamespace(chunks=[{"segments": [source]}], dependencies=SimpleNamespace(count_tokens=len))
    overview = "Botany concerns plant growth. " * 56 + "Tides track lunar cycles. Mira rejects weekly voting."
    payload = dict(global_map=overview, all_notes_map=overview, notes=[{"primary": source}], retrieved_originals=[source],
                   available_originals=["full index"], instruction="Read the joint map of ALL notes")
    targets = [(0, 0, dict(title="Tides", body_md="Lunar cycles", citations=[{"quote": "Tides"}]), source)]
    before = deepcopy(payload)
    focus_review(reader, payload, targets)
    assert len(json.dumps(payload)) < len(json.dumps(before))
    assert "Mira rejects" in payload["all_notes_map"] and "lunar" in payload["global_map"]
    assert "ALL notes" not in payload["instruction"] and payload["review_headings"] == ["Tides"]
    for field in ("notes", "retrieved_originals", "available_originals"):
        assert payload[field] == before[field]
    targets[0][2]["body_md"] = "The author rejects weekly voting."
    control = deepcopy(before)
    focus_review(reader, control, targets)
    assert control == before


@pytest.mark.parametrize("original,wrong", [("15 %", "50 %"), ("1998", "1989"), ("200 people", "2,000 people"),
                                           ("−10 to −5 °C", "−5 °C"), ("10 mg/kg to 20 mg/kg", "20 mg/kg"),
                                           ("5 mg", "5 Mg"), ("1 de maig de 2025", "1 de març de 2025"),
                                           ("març de 2025", "maig de 2025"), ("March 2025", "April 2025"),
                                           ("5 m²", "5 m³"), ("2 cm^2", "2 cm^3"), ("€25", "$25"),
                                           ("03/2024. Baixa 05/2025.", "03/2025"),
                                           ("2 kg m⁻²", "2 kg m⁻³"), ("3 km h⁻¹", "3 km s⁻¹"),
                                           ("5 mg kg⁻¹", "5 mg"), ("1998-02-03", "1998-03-02"), ("10–20 mg", "20 mg"),
                                           ("entre 10 i 20", "20"), ("10 mg", "10 mg/kg"),
                                           ("5 mg", "5 g"), ("entre 10 i 20", "15"), ("30 dies", "30 mesos")])
def test_quantity_mismatches_reach_the_independent_audit(original, wrong):
    note = dict(title="Finding", source_segment_id="s", body_md=wrong, citations=[{"quote": original}])
    plan = dict(notes=[note], coverage=[dict(segment_id="s", reason="interpreted")])
    chunks = [dict(id="c", segments=[{"id": "s"}])]
    assert flag_quantities(chunks, {"c": plan}) == {"s"}
    assert "Verify" in passage_coverage(plan, {"id": "s"})[0]
    assert not discrepancies(dict(note, body_md=original))


def test_library_detects_wrong_meaning_and_duplicates_at_constant_quotes():
    base = reference(True)
    _, cases = corpus(True)
    assert len(compare(base, base, library=True)["candidate"]["genres"]) == 6
    for i, case in enumerate(cases):
        attempt = deepcopy(base)
        attempt["notes"][i]["body_md"] = case["errors"][0]
        scores = compare(base, attempt, library=True)
        assert not scores["quality_passed"] and scores["candidate"]["quote_fidelity"] == 1
        assert scores["candidate"]["genres"][case["genre"]]["errors"] == 1
        attempt["notes"][i]["body_md"] = case["paraphrases"][0]
        assert compare(base, attempt, library=True)["quality_passed"]
    attempt["notes"].append(deepcopy(attempt["notes"][0]))
    assert not compare(base, attempt, library=True)["quality_passed"]


def _manual(title, *, late=False):
    pages = [case["pages"][0] for case in corpus(True)[1] if case["genre"] == "Manual tècnic"]

    def generate(request):
        result = response(request)
        if request["phase"] == "interpret":
            text = request["primary_passages"][0]["text"]
            result.update(themes=[text], questions=[], contradictions=["Earlier calibration changed."] if late and text == pages[-1] else [])
        return result

    reader, calls, saved = setup(count=len(pages), generate=generate)
    reader.title = title
    reader.dependencies.batch_size = 1
    for i, chunk in enumerate(reader.chunks):
        chunk["segments"][0]["locator"]["section"] = ["Calibratge", "Registre", "Sensor"][i]
        chunk["segments"][0]["text"] = pages[i]
        reader.origins[0]["segments"][i]["text"] = pages[i]
    audited = []

    def audit(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-synthesis":
            answer = {"summary": "Verified manual"}
        else:
            audited.append(request["original"]["text"])
            answer = {"assessment": "Verified.", "evidence_quote": audited[-1], "changes": [], "unresolved_issues": []}
        validate(answer)
        return json.dumps(answer), "audit"

    attach_reviewer(reader, audit)
    plan, _ = reader.run()
    return plan, calls, saved["new", "semantic-state"], audited


def test_guided_extraction_preserves_manual_ideas_and_falls_back_on_late_contradiction():
    base, normal, _, _ = _manual("Technical argument")
    candidate, calls, state, _ = _manual("Technical manual")
    assert state["overview_route"] == "reference"
    assert candidate["notes"] == base["notes"] and candidate["coverage"] == base["coverage"]
    assert sum(c["phase"] == "overview" for c in calls) < sum(c["phase"] == "overview" for c in normal)
    assert "Provisional themes" in [c for c in calls if c["phase"] == "interpret"][-1]["global_map"]
    _, _, state, audits = _manual("Technical manual", late=True)
    assert state["overview_route"] == "full" and len(state["unit_rechecks"]) == len(audits) == 3


def test_unresolved_quantity_outside_sample_reaches_specialist_with_its_source():
    from backend.domains.llm_wiki.review_selection import selected_passages

    def generate(request):
        result = response(request)
        if request["phase"] == "interpret":
            result.update(questions=[], contradictions=[])
            for passage in result["passages"]:
                note = passage["notes"][0]
                note["body_md"] = note["body_md"].replace("15 %", "50 %")
        return result

    reader, calls, _ = setup(count=9, generate=generate)
    for i, chunk in enumerate(reader.chunks):
        chunk["segments"][0].update(locator={"section": "One"}, text=f"Plot {i} contains grass.")
    sample = selected_passages(reader.chunks, {"risk_sampling": 1}, "balanced")
    target = next(c["segments"][0] for c in reader.chunks if c["segments"][0]["id"] not in sample)
    target["text"] = "Grass covers 15 % of the plot."
    seen = []

    def audit(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-audit":
            quote = request["original"]["text"]
            changes = []
            if quote == target["text"]:
                seen.extend(request["coverage"])
                changes.append({"position": 1, "reason": "Correct the percentage.",
                                "replacement": {"title": quote, "body_md": quote, "properties": {}, "quotes": [quote]}})
            answer = {"assessment": "Verified.", "evidence_quote": quote, "changes": changes, "unresolved_issues": []}
        else:
            answer = {"summary": "Grass cover."}
        validate(answer)
        return json.dumps(answer), "audit"

    attach_reviewer(reader, audit)
    plan, _ = reader.run()
    assert any("50%" in issue for issue in seen)
    assert any("50%" in str(n["validation_issues"]) for c in calls if c["phase"] == "verify" for n in c["notes"])
    assert [n["body_md"] for n in plan["notes"] if n["source_segment_id"] == target["id"]] == [target["text"]]


def test_scheduled_review_defers_compaction_until_inherited_disputes_are_known():
    from backend.domains.llm_wiki.review_pool import review_payload
    from backend.domains.llm_wiki.semantic_review_execution import prepare_batch
    from backend.domains.llm_wiki.semantic_review_findings import include_prior_findings
    from backend.tests.test_review_planning import sample

    engine, entries, targets, keys, _ = sample(pages=(1,), length=12)
    engine.state["precise_review"] = 1
    engine.reader.chunks[0]["kind"] = "text"
    note = targets[0][2]
    note.update(title="Lunar tides", citations=[{"quote": "Source"}])
    overview = "Botany concerns plant growth. " * 56 + "Tides track lunar cycles."

    def schedule():
        return prepare_batch(engine, entries, targets, 0, overview, overview, set(), keys, {})

    batch = schedule()
    assert len(review_payload(engine.reader, batch)[1]["global_map"]) < len(overview)
    dispute = {"old": {"offset": 0, "size": 1, "prior_findings": ["Review attribution."]}}
    revised = include_prior_findings(batch, dispute)
    assert review_payload(engine.reader, revised)[1]["global_map"] == overview
    note["citations"].append({"quote": "cycles"})
    assert review_payload(engine.reader, schedule())[1]["all_notes_map"] == overview


def test_argumentative_manual_keeps_the_full_map():
    from backend.domains.llm_wiki.structured_overview import outline
    rows = [("Premissa primera", "Tots els humans són mortals."), ("Premissa segona", "Sòcrates és humà."),
            ("Demostració", "D’acord amb les dues premisses, Sòcrates és mortal.")]
    chunks = [dict(kind="epub", segments=[dict(locator={"section": name}, text=text)]) for name, text in rows]
    reader = SimpleNamespace(title="Manual de lògica", origins=[{}], chunks=chunks, granularity="balanced", budget=48000)
    engine = SimpleNamespace(state={"precise_review": 1}, reader=reader, deps=SimpleNamespace(count_tokens=len))
    assert not outline(engine)
    reader.title = "Manual"
    assert not outline(engine)


def test_completed_outline_is_not_repriced_but_a_fallback_stays_funded():
    from backend.services.reading_semantic_estimate import phase_estimate
    reader, _, _ = setup(count=3)
    runtime = SimpleNamespace(input_budget=48000, count_tokens=len, instructions="Policy")
    state = {"overview_route": "reference", "global_map": "Complete", "notes_map": "Complete"}
    assert phase_estimate(runtime, reader.chunks, [], [], state, 4)["phase_calls"]["overview"] == 0
    assert phase_estimate(runtime, reader.chunks, reader.chunks, [], state, 4)["phase_calls"]["overview"] > 0


@pytest.mark.parametrize("separator", [" ", "\n", "\r\n", "\n\n", "\t"])
def test_literal_quote_cannot_silently_remove_a_denominator(separator):
    from backend.domains.llm_wiki.semantic_review import review_material
    reader, _, _ = setup(count=1)
    chunk = reader.chunks[0]
    source = chunk["segments"][0]
    quote = "The recommended daily dose of the solution is 5 mg"
    source["text"] = quote + separator + "kg⁻¹."
    note = dict(title="Daily amount", body_md=quote + ".", source_segment_id=source["id"], dimensions={},
                citations=[dict(segment_id=source["id"], quote=quote)])
    plans = {chunk["id"]: dict(notes=[note], coverage=[], evidence_segments=[source])}
    _, entries, _ = review_material(reader, plans, precise=True)
    assert any("boundaries" in reason for reason in entries[0]["validation_issues"])
    assert flag_quantities([chunk], plans) == {source["id"]}
    note.update(body_md=source["text"], citations=[dict(segment_id=source["id"], quote=source["text"])])
    assert not discrepancies(note, [source])


def test_library_never_folds_the_case_of_measurement_prefixes():
    base = reference(True)
    attempt = deepcopy(base)
    sample = next(n for n in attempt["notes"] if "5 mg" in n["body_md"])
    sample["body_md"] = sample["body_md"].replace("5 mg", "5 Mg")
    assert not compare(base, attempt, library=True)["quality_passed"]


def test_complete_numeric_quotation_keeps_its_original_punctuation():
    source = "The second edition was published in 1986."

    def check(body, quote=source):
        return discrepancies(dict(body_md=body, citations=[dict(quote=quote)]))

    assert not check(f"Nota editorial.\n\n“{source}”")
    assert check("“The first edition was published in 1986.”")
    assert check("“The second edition was published in 1986.”", source[:-1] + "?")
    assert check(f"“{source}”", "It was claimed that " + source)
    assert check(f"Al contrari “{source}”")
    assert check("“the total is 42.”", "It is false that\nthe total is 42.")

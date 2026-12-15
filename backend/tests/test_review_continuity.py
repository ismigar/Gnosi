"""Offline behavior checks for continuity, scoped retrieval and publication-safe review."""
from copy import deepcopy
from dataclasses import replace
import json
from unittest.mock import patch
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.contextual_reading import ContextualReader
from backend.domains.llm_wiki.reading_batch_recovery import ReadingInputTooLarge, PendingPassagesRemaining
from backend.domains.llm_wiki.reading_language import AUTO, reading_language
from backend.domains.llm_wiki.review_continuity import complete_edges
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.domains.llm_wiki.semantic_review_execution import ReviewBatch, ask_batch, review_page_context
from backend.services.reading_budget import ReadingBudgetError
from backend.tests.test_semantic_reading import response, setup
from backend.tests.test_semantic_review_evidence import request_evidence
from backend.tests.test_semantic_review_parallel import prepared


def pdf_case():
    reader, _, _ = setup(count=1)
    def segment(page, paragraph, text):
        return {"id": f"p{page}-{paragraph}", "text": text, "origin_label": "Book",
                "locator": {"page": page, "paragraph": paragraph}}
    sources = [segment(1, 1, "The choice of edition depends on the subject."),
               segment(2, 1, "Where the work itself is studied,"),
               segment(3, 1, "Table of variants."), segment(3, 2, "Other editions."),
               segment(4, 1, "the variants can be material evidence."),
               segment(5, 1, "Preferred references."), segment(6, 1, "Use an updated catalogue.")]
    reader.chunks = [{"id": str(i), "origin_label": "Book", "origin_id": "b", "kind": "pdf", "segments": [s]}
                     for i, s in enumerate(sources)]
    original = sources[1]
    note = {"citations": [{"segment_id": original["id"], "quote": original["text"]}]}
    targets = [(1, 0, note, original, [original])]
    batch = ReviewBatch(0, [{}], targets, [sources[3], sources[-1]], {"instruction": ""}, {}, "k", False,
                        continuity=True)
    return reader, batch, sources


def test_reviewer_supplies_partial_page_and_continuation_across_table_without_losing_prior_sources():
    reader, batch, sources = pdf_case()
    original = deepcopy(batch)
    result = complete_edges(reader, batch)
    assert result.retrieved[:2] == batch.retrieved and batch == original
    assert sources[2] in result.evidence and sources[4] in result.evidence
    assert sources[5] not in result.evidence and result.evidence.count(sources[3]) == 1
    assert complete_edges(reader, result) is result
    assert all(row["text"] == s["text"] for row, s in zip(
        result.payload["retrieved_originals"], result.retrieved, strict=True))


def test_backwards_context_and_distant_cited_original_control_the_direction():
    reader, batch, sources = pdf_case()
    later = sources[4]
    backward = replace(batch, targets=[(4, 0, {}, later, [later])])
    assert sources[1] in complete_edges(reader, backward).evidence
    sources[1]["text"] = "One case is considered later."
    assert complete_edges(reader, batch) is batch
    batch.targets[0][2]["citations"].append({"segment_id": sources[-1]["id"]})
    extended = complete_edges(reader, batch)
    assert sources[5] in extended.evidence and sources[4] in extended.evidence


@pytest.mark.parametrize("reason", ["identity", "capacity", "old", "dispute", "lookup"])
def test_optional_context_never_replaces_selected_evidence(reason):
    reader, batch, sources = pdf_case()
    if reason == "identity":
        reader.chunks.append(dict(reader.chunks[1], origin_id="another"))
    elif reason == "capacity":
        reader.dependencies.input_budget = 100
    elif reason == "old":
        batch = replace(batch, continuity=False)
    elif reason == "dispute":
        batch.payload["prior_findings"] = {"issue": "A prior warning"}
    else:
        batch.payload["evidence_lookup"] = [{"pages": [4]}]
    assert complete_edges(reader, batch) is batch


def test_local_input_refusal_drops_only_optional_pages_before_retry(monkeypatch):
    reader, batch, sources = pdf_case()
    sent = []
    def simulated(self, *args, **kwargs):
        sent.append(kwargs["quote_evidence"])
        if sources[4] in sent[-1]:
            raise ReadingInputTooLarge("Simulated local budget")
        return {"assessment": "OK", "unresolved_issues": [], "warnings": [], "changes": []}
    monkeypatch.setattr(ContextualReader, "ask", simulated)
    answer, _, evidence = ask_batch(reader, batch)
    assert answer["assessment"] == "OK"
    assert len(sent) == 2 and sent[1] == batch.evidence
    assert evidence == batch.retrieved + review_page_context(reader, batch).additions


@pytest.mark.parametrize("slot", [1, 2, 3])
@pytest.mark.parametrize("approved", [True, False, None])
def test_one_evidence_round_costs_one_followup_and_requires_explicit_independence(slot, approved):
    def generate(req):
        answer = response(req)
        if req["phase"] == "verify" and not req.get("provisional_review"):
            request = dict(request_evidence("knowledge"), note=slot)
            if approved is not None:
                request["others_final"] = approved
            answer["evidence_requests"] = [request]
            other = 1 if slot != 1 else 2
            updated = dict(req["notes"][other - 1]["note"], title="Experience contradicts innate knowledge")
            answer["changes"] = [{"note": other, "replacement": updated}]
        if req.get("provisional_review") and not approved:
            answer["changes"] = req["provisional_review"]["changes"]
        return answer
    engine, gm, nm, calls, checkpoints = prepared(generate, count=3, size=3)
    reviewed = engine.review(gm, nm)
    before, after = [req for req in calls if req["phase"] == "verify"]
    assert len(before["notes"]) == 3 and len(after["notes"]) == (1 if approved else 3)
    assert after["provisional_review"]["evidence_requests"][0]["note"] == (1 if approved else slot)
    assert after["evidence_rounds_remaining"] == 1
    if approved:
        assert after["notes"][0]["primary"] == before["notes"][slot - 1]["primary"]
    assert sum(n["title"] == "Experience contradicts innate knowledge" for _, plan in reviewed for n in plan["notes"]) == 1
    reused, new_calls, _ = setup(count=3, checkpoints=checkpoints, resume="new")
    assert len(SemanticReader(reused).review(gm, nm)) == 3 and not new_calls


@pytest.mark.parametrize("mode", ["shared", "multiple", "other", "ambiguous"])
def test_joint_evidence_and_unscoped_findings_are_not_projected(mode):
    def generate(req):
        answer = response(req)
        if req["phase"] == "verify" and not req.get("provisional_review"):
            answer["evidence_requests"] = [dict(request_evidence("knowledge"), others_final=True)]
            if mode == "multiple":
                answer["evidence_requests"].append(dict(request_evidence("knowledge"), note=2, others_final=True))
            if mode == "other":
                answer["warnings"] = ["note_2: Check this observation."]
            if mode == "ambiguous":
                answer["warnings"] = ["Check this observation."]
        elif req.get("provisional_review") and req.get("prior_findings"):
            raise RuntimeError("Proof still required")
        return answer
    engine, gm, nm, calls, _ = prepared(generate, count=3, size=3)
    if mode == "shared":
        engine.deps.reviewer = SimpleNamespace(identity="r")
        with patch("backend.domains.llm_wiki.reading_units.candidates", return_value=[[1, 3]]):
            engine.review(gm, nm)
    elif mode == "multiple":
        engine.review(gm, nm)
    else:
        with pytest.raises(RuntimeError, match="Proof still required"):
            engine.review(gm, nm)
    assert [len(r["notes"]) for r in calls if r["phase"] == "verify"] == [3, 3]


def test_budget_pause_does_not_repeat_validated_siblings_or_discard_the_pending_finding():
    def interrupted(req):
        answer = response(req)
        if req.get("provisional_review"):
            raise ReadingBudgetError("reading_budget_exhausted")
        if req["phase"] == "verify":
            answer["evidence_requests"] = [dict(request_evidence("knowledge"), note=2, others_final=True)]
            answer["warnings"] = ["note_2: Verify attribution of the knowledge claim."]
        return answer
    engine, gm, nm, _, checkpoints = prepared(interrupted, count=3, size=3)
    with pytest.raises(ReadingBudgetError):
        engine.review(gm, nm)
    assert len(engine.state["reviewed_groups"]) == 2 and engine.pending_count() == 1
    restored, calls, _ = setup(count=3, checkpoints=checkpoints, resume="new")
    resumed = SemanticReader(restored)
    resumed.review(gm, nm)
    operation, = calls
    assert len(operation["notes"]) == 1 and operation["evidence_lookup"]
    assert operation["prior_findings"]["issue_1"]["notes"] == [1]
    assert operation["prior_findings"]["issue_1"]["finding"].startswith("note_1:")
    assert operation["provisional_review"]["warnings"] == [operation["prior_findings"]["issue_1"]["finding"]]
    assert not resumed.state["pending_review_groups"] and resumed.state["resolved_review_findings"]


def test_repeated_disputed_request_is_not_reset_by_splitting():
    def generate(req):
        answer = response(req)
        if req["phase"] == "verify":
            item = request_evidence("knowledge")
            if len(req["notes"]) == 3:
                item.update(note=2, others_final=True)
            answer["evidence_requests"] = [item]
        return answer
    engine, gm, nm, calls, _ = prepared(generate, count=3, size=3)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(gm, nm)
    assert [len(r["notes"]) for r in calls if r["phase"] == "verify"] == [3, 1]
    assert len(engine.state["reviewed_groups"]) == 2 and engine.pending_count() == 1


def test_scope_flag_survives_strict_quote_transport_and_is_never_inferred():
    engine, gm, nm, calls, _ = prepared(count=2, size=2)
    engine.review(gm, nm)
    sent, = [r for r in calls if r["phase"] == "verify"]
    selection = quote_selection(sent)
    literal = dict(assessment="Checked", warnings=[], unresolved_issues=[], source_limitations=[],
                   changes={"note_1": None, "note_2": None}, evidence_requests=[request_evidence()])
    assert "others_final" not in json.loads(selection.restore(encoded(literal)))["evidence_requests"][0]
    literal["evidence_requests"][0]["others_final"] = True
    assert json.loads(selection.restore(encoded(literal)))["evidence_requests"][0]["others_final"] is True
    literal["evidence_requests"][0]["others_final"] = "yes"
    with pytest.raises(ValueError):
        selection.restore(encoded(literal))


_SAMPLES = {
    "ca": "Per a aquesta recerca cal consultar els llibres i les revistes perquè són les fonts amb què es pot entendre millor el tema. També és útil comprovar quan es va publicar cada obra.",
    "es": "Para esta investigación hay que consultar los libros y las revistas porque son las fuentes con las que se puede entender el tema. También es útil comprobar cuando se publicó cada obra.",
    "en": "The books and journals are the sources you should consult when you need to understand the topic. You can also check when each work was published and what has changed since.",
    "fr": "Pour cette recherche il faut consulter les livres et les revues car ce sont les sources qui donnent des informations sur le sujet. Il est aussi utile de vérifier la date de chaque édition.",
}


@pytest.mark.parametrize("language", _SAMPLES)
def test_language_is_selected_from_the_whole_resource_and_kept_on_resume(language):
    def make_reader(checkpoints=None):
        reader, calls, saved = setup(count=5, checkpoints=checkpoints, resume="new" if checkpoints else "")
        reader.language = AUTO
        for i, chunk in enumerate(reader.chunks):
            chunk["segments"][0]["text"] = (_SAMPLES["ca" if language != "ca" else "es"] if i == 0 else
                                            _SAMPLES[language])
        return reader, calls, saved
    reader, calls, saved = make_reader()
    source = deepcopy(reader.chunks)
    reader.run()
    assert {q["phase"] for q in calls} >= {"interpret", "verify", "overview"}
    assert {q["language"] for q in calls} == {language}
    assert reader.chunks == source
    again, second, _ = make_reader(saved)
    again.run()
    assert again.language == language and second == []


def test_preference_and_saved_jobs_are_preserved_and_uncertainty_does_not_force_a_guess():
    chunks = [{"segments": [{"text": _SAMPLES["es"] * 4}]}]
    assert reading_language("Català", chunks, {"resolved_language": "en"}) == "Català"
    assert reading_language(AUTO, chunks, {"plans": {"paid": True}}) == AUTO
    assert reading_language(AUTO, chunks, {"resolved_language": "fr"}) == "fr"
    for text in ("Bibliography", "試験資料" * 100, (_SAMPLES["ca"] + " " + _SAMPLES["es"]) * 5):
        assert reading_language(AUTO, [{"segments": [{"text": text}]}], {}) == AUTO


def test_similar_notes_across_review_windows_get_compared_but_no_automatic_edit_is_authorized():
    from backend.domains.llm_wiki.cross_fragment_units import across_reviews, review_decisions, signature
    from backend.tests.test_editorial_rewrites import note
    pairs = []
    windows = {}
    for i in range(3):
        a = note(2 * i, "An accurate index follows the text", "An accurate index orients the reader.")
        b = note(2 * i + 1, "Indentation reveals the hierarchy", "Indentation shows which headings are subordinate.")
        if i:
            both = a["citations"] + b["citations"]
            a["citations"], b["citations"] = both, both[::-1]
        pairs.append([a, b])
        windows[signature(a)] = "first"
        windows[signature(b)] = "last" if i == 2 else "first"
    material = [({"origin_id": "book"}, {"notes": [n for pair in pairs for n in pair]})]
    ordered = across_reviews(pairs, windows, material)
    assert ordered == [pairs[0], pairs[2], pairs[1]]
    assert review_decisions(ordered, {"summary": "Distinct criteria", "combine": [2]}, "en") == []
    assert across_reviews(pairs, {}, material) == pairs


def test_flex_verification_prefix_reuses_book_context_without_caching_variable_instructions_or_schema():
    from backend.services.reading_performance import _shared_input
    prefixes = []
    for index in (1, 2):
        payload = dict(phase="verify", language="es", resource="Book", global_map="Repeated map",
                       all_notes_map="All notes", notes=[index], instruction=f"Inspect page {index}",
                       output_schema={"name": str(index)}, available_originals={"chapters": ["One", "Two"]})
        request = {"operation": "knowledge.process-source.phase", "input": encoded(payload), "other": "keep"}
        prefix, rest = _shared_input(encoded(request))
        envelope = json.loads(prefix["text"] + rest["text"])
        assert json.loads(envelope["input"]) == payload and envelope["other"] == "keep"
        assert "Inspect page" in rest["text"] and "output_schema" in rest["text"]
        assert prefix["prompt_cache_breakpoint"] == {"mode": "explicit"}
        prefixes.append(prefix["text"])
    assert prefixes[0] == prefixes[1] and "Repeated map" in prefixes[0]


def test_corrected_note_citing_the_questioned_anchor_stays_in_the_joint_followup():
    def generate(req):
        answer = response(req)
        if req["phase"] == "verify" and not req.get("provisional_review"):
            answer["evidence_requests"] = [dict(request_evidence("knowledge"), note=2, others_final=True)]
            from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
            sources = [chunk["segments"][0] | {"origin_label": "Argument"} for chunk in engine.reader.chunks[:2]]
            answer["changes"] = [{"note": 1, "replacement": dict(
                req["notes"][0]["note"], quotes=[s["text"] for s in sources],
                quote_source_keys=[segment_source_key(s) for s in sources])}]
        return answer
    engine, gm, nm, calls, _ = prepared(generate, count=3, size=3)
    engine.review(gm, nm)
    assert [len(r["notes"]) for r in calls if r["phase"] == "verify"] == [3, 3]


def test_cache_boundary_keeps_the_common_rules_and_reassembles_escaped_text_and_variable_fields():
    from backend.domains.llm_wiki.reading_units import REVIEW_SUMMARY
    from backend.services.reading_performance import _shared_input
    prefixes = []
    for tail in ('Layout "A".', "Use the next page.\nKeep this caveat."):
        body = {"phase": "verify", "global_map": "B", "notes": [tail],
                "instruction": 'Check "è" and \\ escapes.\n' + REVIEW_SUMMARY + tail}
        blocks = _shared_input(encoded({"operation": "knowledge.process-source.phase", "input": encoded(body)}))
        prefixes.append(blocks[0]["text"])
        assert "Preserve all proofs." in prefixes[-1]
        assert json.loads(json.loads("".join(b["text"] for b in blocks))["input"]) == body
    assert prefixes[0] == prefixes[1]


@pytest.mark.parametrize("second_round", [False, True])
@pytest.mark.parametrize("invalid", [None, "omission", "empty_lookup", "omission_without_lookup"])
def test_unresolved_request_after_resume_keeps_evidence_and_requires_resolution(second_round, invalid):
    warning = "note_1: The example omits two conditions on the source's claim."
    unresolved = "note_1: The claim belongs to the opponent rather than the author."

    def generate(req):
        answer = response(req)
        if req["phase"] == "verify":
            item = request_evidence("knowledge")
            if len(req["notes"]) == 3:
                item.update(note=2, others_final=True)
            elif second_round:
                item.update(query="refutation")
            if len(req["notes"]) == 1 and (not second_round or req["evidence_rounds_remaining"] == 0):
                answer.update(warnings=[warning], unresolved_issues=[unresolved])
                if invalid == "empty_lookup":
                    item.update(query="", pages=[])
                if invalid in ("omission", "omission_without_lookup"):
                    answer["changes"] = [{"note": 1, "omit_reason": "The sentence is truncated."}]
                    if invalid == "omission_without_lookup":
                        return answer
            answer["evidence_requests"] = [item]
        return answer
    engine, gm, nm, calls, checkpoints = prepared(generate, count=3, size=3)
    with pytest.raises(PendingPassagesRemaining):
        engine.review(gm, nm)
    assert [len(r["notes"]) for r in calls if r["phase"] == "verify"] == [3, 1] + [1] * second_round

    def missing_proof(req):
        answer = response(req)
        # Proving the lookup alone must not clear either new objection.
        for key, binding in req["prior_findings"].items():
            if binding["finding"] in (warning, unresolved):
                answer["resolution_proofs"].pop(key)
        return answer
    restored, attempts, _ = setup(count=3, checkpoints=checkpoints, resume="new", generate=missing_proof)
    retry = SemanticReader(restored)
    with pytest.raises(PendingPassagesRemaining):
        retry.review(gm, nm)
    request, = attempts
    assert request["provisional_review"] and request["prior_findings"]
    findings = {binding["finding"] for binding in request["prior_findings"].values()}
    assert {warning, unresolved} < findings
    if invalid != "omission_without_lookup":
        assert any("Resolve the first note" in finding for finding in findings)
    if invalid:
        reason = "query or concrete pages" if invalid == "empty_lookup" else "truncated sentence"
        assert any(reason in finding for finding in findings)
    assert request["evidence_lookup"][0]["request"]["query"] == ("refutation" if second_round else "knowledge")
    assert request["evidence_rounds_remaining"] == 0
    assert len(retry.state["reviewed_groups"]) == 2 and retry.pending_count() == 1

    final, calls, _ = setup(count=3, checkpoints=checkpoints, resume="new")
    assert len(SemanticReader(final).review(gm, nm)) == 3
    assert len(calls) == 1 and calls[0]["prior_findings"] == request["prior_findings"]


@pytest.mark.parametrize("model, repetitions", [("gpt-6.1-sol", 38), ("unknown", 20)])
def test_verified_highlight_choices_are_priced_before_adding_optional_pages(model, repetitions):
    from backend.domains.llm_wiki.pdf_review_excerpts import verified_excerpts
    reader, batch, sources = pdf_case()
    batch = replace(batch, pdf_reviewer=True)
    reader.dependencies.reviewer = SimpleNamespace(input_budget=48000, provider="other" if model == "unknown" else "openai", model=model)
    sources[4]["text"] = ("the texts were transcribed at the beginning of the eighteenth century by a number "
                          "of monks from the Benedictine order as testimony to the first edition. ") * repetitions
    reader.dependencies.pdf_quote_excerpts = lambda src, origins, retained: verified_excerpts(
        src, lambda group: [len(text) < 75 for _, text in group], retained)
    result = complete_edges(reader, batch)
    assert sources[4] not in result.retrieved
    assert all(original in result.evidence for original in batch.evidence)


def test_scoped_siblings_keep_their_actual_shared_window_on_resume():
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
    from backend.domains.llm_wiki.cross_fragment_units import signature, proposals

    def generate(req):
        answer = response(req)
        if req["phase"] == "verify" and not req.get("provisional_review"):
            answer["evidence_requests"] = [dict(request_evidence("knowledge"), note=2, others_final=True)]
            sources = [engine.reader.chunks[i]["segments"][0] | {"origin_label": "Argument"} for i in [0, 2]]
            answer["changes"] = [{"note": i + 1, "replacement": dict(
                req["notes"][i]["note"], title="Experience challenges innatism",
                body_md="Experience challenges the idea of innate knowledge.",
                quotes=[s["text"] for s in sources], quote_source_keys=[segment_source_key(s) for s in sources])}
                for i in (0, 2)]
        return answer
    engine, gm, nm, calls, saved = prepared(generate, count=3, size=3)
    engine.state["units_prepared"] = 1

    def check(current):
        reviewed = current.review(gm, nm)
        first, third = proposals(reviewed, [])[0]
        assert current.review_windows[signature(first)] == current.review_windows[signature(third)]
        assert len(set(current.review_windows.values())) == 2
    check(engine)
    check(SemanticReader(setup(count=3, checkpoints=saved, resume="new")[0]))
    assert [len(r["notes"]) for r in calls if r["phase"] == "verify"] == [3, 1]


def test_common_spanish_words_do_not_override_catalan():
    text = ("Quan es parla del coneixement no es parla d’una llista de fets que es poden comprovar. "
            "Es parla de la capacitat que té cada persona de donar sentit al que sap, de relacionar-ho amb "
            "el que ha viscut i de construir una explicació sobre el que encara no entén. Aquesta capacitat "
            "no es pot desenvolupar si no es dedica prou temps a la lectura i a la conversa.")
    assert reading_language(AUTO, [{"segments": [{"text": text}]}], {}) == "ca"
    for other in ("Para realizar uma investigação é importante consultar as fontes que são mais úteis "
                  "para cada uma das questões. Os livros e as revistas podem ser usados como ponto de partida.",
                  "Para realizar unha investigación é preciso consultar as fontes que son máis útiles para "
                  "cada pregunta. Os libros e as revistas poden servir como punto de partida."):
        assert reading_language(AUTO, [{"segments": [{"text": (other + " ") * 4}]}], {}) == AUTO


def test_visual_preflight_preserves_the_original_image_when_optional_pages_do_not_fit(monkeypatch):
    from hashlib import sha256
    from backend.agent import model_catalog
    from backend.domains.llm_wiki import pdf_visual_pages
    from backend.domains.llm_wiki.semantic_context import source_view
    from backend.services.reading_correction_facsimile import attach_review_visual_pages
    from backend.tests.test_reading_diagram_layout import Runtime

    reader, batch, sources = pdf_case()
    reviewer = Runtime("vision", input_budget=12000)
    reader.dependencies.reviewer = reviewer
    reader.pdf_visual_pages = {"b": {2: ("positioned_labels",)}}
    monkeypatch.setattr(model_catalog, "catalog_model_metadata_index", lambda: {"fixture:vision": {"tags": ["vision"]}})
    monkeypatch.setattr(ContextualReader, "pdf_origin_file", lambda self, key: ("Book.pdf", "digest"))
    png = b"fixture image"
    manifest = {"pages": [2], "png_sha256": sha256(png).hexdigest()}
    monkeypatch.setattr(pdf_visual_pages, "render_visual_pages", lambda *args, **kw: (png, manifest))
    batch = replace(batch, pdf_reviewer=True)
    batch.payload["retrieved_originals"] = [source_view(s) for s in batch.retrieved]
    batch.payload["global_map"] = ""
    _, baseline = attach_review_visual_pages(reviewer, reader, [sources[1]],
        dict(batch.payload, reading_engine="semantic", output_schema=batch.schema))
    size = len(encoded({"phase": "verify", "resource": reader.title, "language": reader.language, **baseline}))
    batch.payload["global_map"] = "x" * (reviewer.input_budget - size - 2048 - 256 - 10)
    enhanced = complete_edges(reader, batch)
    with pytest.raises(ReadingInputTooLarge):
        attach_review_visual_pages(reviewer, reader, [sources[1]],
            dict(enhanced.payload, reading_engine="semantic", output_schema=batch.schema))

    sent = []
    def simulated(self, key, phase, payload, *args, **kwargs):
        sent.append((kwargs["executor"].correction_crop, payload["visual_pages"], kwargs["quote_evidence"]))
        return {"assessment": "OK", "unresolved_issues": [], "warnings": [], "changes": []}
    monkeypatch.setattr(ContextualReader, "ask", simulated)
    ask_batch(reader, batch)
    assert sent == [(png, manifest, batch.evidence)]


def test_a_short_foreign_quote_cannot_determine_the_language_of_the_resource():
    text = ("La relació entre un mapa i el territori que representa no es basa en una còpia exacta de la realitat. "
            "Tot mapa omet informació i en destaca una part segons la finalitat per a la qual es va dissenyar. "
            "Un mapa de carreteres permet planificar un viatge, mentre que un mapa de relleu facilita la identificació "
            "de muntanyes i valls. Per entendre el valor de cada representació, convé preguntar-se quina decisió es "
            "vol prendre amb la informació disponible. En anglès, la idea es resumeix en una frase senzilla: "
            "“The map is not the territory, and the same map can serve different purposes.”")
    assert reading_language(AUTO, [{"segments": [{"text": text}]}], {}) in ("ca", AUTO)
    italian = ("Il lavoro sulla storia della moneta richiede attenzione e pazienza. Prima di tutto lui deve capire "
               "da dove provengono i documenti e chi ha scritto ogni riga. Anche qui i riferimenti sono essenziali "
               "per ricostruire il percorso di una ricerca. Se il materiale manca, ce ne accorgiamo solo quando "
               "vogliamo verificare una data o una conclusione già formulata in precedenza.")
    for uncertain in (italian, _SAMPLES["es"] + " " + _SAMPLES["en"],
                      (_SAMPLES["fr"] + " " + _SAMPLES["en"] + " ") * 3):
        assert reading_language(AUTO, [{"segments": [{"text": uncertain}]}], {}) == AUTO


def test_repeated_text_at_different_offsets_cannot_displace_a_pair_with_the_same_evidence():
    from backend.domains.llm_wiki.cross_fragment_units import across_reviews, offer, proposals, signature
    from backend.domains.llm_wiki.review_synthesis import _select_pairs
    from backend.tests.test_editorial_rewrites import note
    title = "Choosing reference editions"
    body = "Compatible entries should be grouped by date and author."
    notes = [note(1, title, "Choosing the right edition means comparing complete texts."),
             note(2, title, "The example of Jones proves that an edition should fit the research question."),
             note(3, "Sorting criteria", body), note(4, "Grouping conventions", body)]
    for a, b in (notes[:2], notes[2:]):
        both = a["citations"] + b["citations"]
        a["citations"], b["citations"] = both, deepcopy(both[::-1])
    notes[2]["citations"][0]["source_locator"] = {"char_start": 0, "char_end": 100}
    notes[3]["citations"][1]["source_locator"] = {"char_start": 1050, "char_end": 1150}
    material = [({"origin_id": "book"}, {"notes": notes})]
    windows = {signature(n): str(i) for i, n in enumerate(notes)}
    original = proposals(material, [])
    assert len(original) == 2 and original[0][0]["title"] == title
    ranked = across_reviews(original, windows, material)
    source = {"instruction": ""}
    cap = len(encoded(offer(source, original[:1], questions=True)))
    indexes, _ = _select_pairs(source, original, ranked, True, SimpleNamespace(count_tokens=len),
                               lambda phase, payload: len(encoded(payload)) <= cap)
    assert indexes == [0]


def test_parallel_translations_keep_automatic_language_regardless_of_segmentation():
    ca = ["Els mapes són útils per planificar viatges i entendre el territori.",
          "Amb aquesta informació es pot preveure el temps del trajecte.",
          "També cal comprovar si el camí té algun tram difícil.",
          "Quan hi ha neu, la distància deixa de ser el factor decisiu.",
          "Els excursionistes poden triar un camí més curt segons la situació.",
          "El que importa és arribar al final del recorregut sense cap incidència."]
    en = ["Maps are useful for planning trips and understanding the area.",
          "With this information you can estimate the length of the trip.",
          "You should also check whether there are any difficult sections on the route.",
          "When there is snow on the ground, distance is not the deciding factor.",
          "Hikers can choose a shorter path depending on the situation.",
          "What matters is that you reach the end of the route without any incident."]

    def language(lines):
        return reading_language(AUTO, [{"segments": [{"text": line} for line in lines]}], {})

    assert language(ca) == "ca" and language(en) == "en"
    for first, second in [(ca, en), (en, ca)]:
        parallel = [line for pair in zip(first, second, strict=True) for line in pair]
        assert language(parallel) == language([" ".join(parallel)]) == AUTO
        for separator in (" / ", "\t", " | ", " — ", " "):
            rows = [a.rstrip(".") + separator + b for a, b in zip(first, second, strict=True)]
            assert language(rows) == language([" ".join(rows)]) == AUTO

def test_bilingual_table_cells_with_few_function_words_still_count_toward_document_length():
    rows = [
        ("Els llibres són més accessibles quan es poden consultar sense sortir de casa",
         "Books are more accessible when you can consult them without leaving home"),
        ("La biblioteca del poble obre cada dia de nou a vuit", "The village library is open every day from nine to eight"),
        ("La sala de lectura ocupa la planta baixa de l’edifici", "The reading room occupies the ground floor of the building"),
        ("Un grup de voluntaris hi organitza tallers de lectura i escriptura", "Volunteers organize workshops there"),
        ("La majoria de famílies hi van un cop per setmana", "Most families go there once a week"),
        ("El servei de préstec funciona durant les vacances", "The lending service operates during the holidays"),
        ("A la tarda també es formen cues davant del taulell de recepció", "In the afternoon there are also queues at the desk"),
        ("La direcció preveu ampliar l’horari durant el mes de setembre", "The management plans to extend the hours in September"),
    ]
    for separator in (" / ", "\t", " | ", " — ", "  ", " ↔ ", " "):
        for order in (1, -1):
            lines = [separator.join(row[::order]) + "." for row in rows]
            for segments in (lines, [" ".join(lines)]):
                assert reading_language(AUTO, [{"segments": [{"text": t} for t in segments]}], {}) == AUTO


def test_pdf_normalization_does_not_turn_parallel_text_into_english():
    from backend.domains.llm_wiki.documents import split_paragraphs

    raw = (
        "Vaig créixer al barri de la biblioteca municipal\tI grew up in the neighborhood of the public library.\n"
        "Cada dissabte anava a tornar un llibre i a buscar-ne un altre\tI used to return a book on Saturday and look for another.\n"
        "Em van preguntar si volia aprendre a catalogar les publicacions\tI was asked if I wanted to learn how to catalogue the publications."
    )
    for transform in (str, str.lower, str.upper):
        for order in (1, -1):
            lines = ["\t".join(line.rstrip(".").split("\t")[::order]) + "." for line in raw.splitlines()]
            text = transform("\n".join(lines))
            segments = [{"text": t} for t in split_paragraphs(text)]
            assert len(segments) == 3 and all("\t" not in s["text"] for s in segments)
            assert reading_language(AUTO, [{"segments": segments}], {}) == AUTO


@pytest.mark.parametrize("objection", ["initial", "deferred"])
@pytest.mark.parametrize("decision", ["addressed", "unresolved"])
def test_scoped_pdf_objection_keeps_the_independent_verdict_and_reuses_the_proposal(objection, decision):
    from backend.tests.test_disputed_review import verdict

    disputed = "note_1: Check attribution"
    pause = [True]

    def generate(req):
        if req["phase"] == "source-assessment":
            assert req["findings"] == [disputed]
            if pause:
                pause.pop()
                raise ReadingBudgetError("reading_budget_exhausted")
            return verdict(findings=[1], status=decision)
        answer = response(req)
        if req["phase"] != "verify":
            return answer
        if not req.get("provisional_review"):
            answer["evidence_requests"] = [dict(request_evidence("", pages=[2]), others_final=True)]
            if objection == "initial":
                answer["unresolved_issues"] = [disputed]
        elif objection == "deferred" and not req.get("disputed_claims") and not req.get("prior_findings"):
            answer["unresolved_issues"] = [disputed]
        elif req.get("disputed_claims"):
            note = dict(req["notes"][0]["note"], body_md="The author rejects the opponent's claim on the basis of experience.")
            answer["changes"] = [{"note": 1, "replacement": note}]
        return answer

    def as_pdf(current):
        for i, chunk in enumerate(current.reader.chunks):
            chunk.update(kind="pdf")
            chunk["segments"][0]["locator"]["page"] = i + 1
        current.deps.reviewer = SimpleNamespace(identity="reviewer", count_tokens=len, input_budget=80000,
                                                generate_structured=current.deps.generate_structured)

    engine, gm, nm, calls, saved = prepared(generate, count=3, size=3)
    as_pdf(engine)
    if objection == "deferred":
        with pytest.raises(PendingPassagesRemaining):
            engine.review(gm, nm)
    with pytest.raises(ReadingBudgetError):
        engine.review(gm, nm)
    assert len(engine.state["reviewed_groups"]) == 2 and engine.pending_count() == 1
    assert calls[-2]["disputed_claims"] and len(calls[-2]["notes"]) == 1
    reader, calls, _ = setup(count=3, checkpoints=saved, resume="new", generate=generate)
    engine = SemanticReader(reader)
    as_pdf(engine)
    if decision == "unresolved":
        with pytest.raises(PendingPassagesRemaining):
            engine.review(gm, nm)
        assert [r["phase"] for r in calls] == ["source-assessment"]
        assert len(engine.state["reviewed_groups"]) == 2 and engine.pending_count() == 1
        return
    assert len(engine.review(gm, nm)) == 3
    assert [r["phase"] for r in calls] == ["source-assessment"]
    key, = engine.state["resolved_review_findings"]
    proof = engine.state["resolved_review_findings"][key]["proofs"]
    assert proof["assessment"] and proof["decisions"] == verdict(findings=[1])["decisions"]
    assert engine.state["pdf_review_revisions"][key] == "reviewer"
    calls.clear()
    assert len(engine.review(gm, nm)) == 3 and not calls

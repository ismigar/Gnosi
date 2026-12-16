"""Section-aware reading and evidence transport with no external service."""
from copy import deepcopy
import json

from backend.domains.llm_wiki.chunking import encoded, reading_chunks
from backend.domains.llm_wiki.front_matter import classify_non_substantive_chunks, opening_roles
from backend.domains.llm_wiki.planning import validate_ai_dimensions, validate_and_reduce_plans
from backend.domains.llm_wiki.reading_hierarchy import grounded_plans, local_map, upward_windows
from backend.domains.llm_wiki.reading_references_compact import share_provisional
from backend.domains.llm_wiki.semantic_context import chunk_view, extraction_groups, reading_context
from backend.domains.llm_wiki.semantic_contracts import review_schema
from backend.domains.llm_wiki.semantic_quote_contracts import source_key
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.domains.llm_wiki.semantic_reading import SemanticReader
from backend.tests.test_semantic_reading import setup


def chunk(i, *route, text=None):
    path = [{"key": k, "title": k, "order": j} for j, k in enumerate(route)]
    locator = {"page": i, "section_path": path}
    return {"id": f"c{i}", "origin_id": "book", "origin_label": "Book", "kind": "pdf",
            "segments": [{"id": f"s{i}", "order": i, "locator": locator, "text": text or f"Claim {i}."}]}


def test_partition_keeps_small_sections_whole_and_never_joins_across_a_reused_gap():
    chunks = [chunk(i, "Parent", "First" if i <= 2 else "Next") for i in range(1, 6)]
    for work, expected in ((chunks, [[1, 2], [3, 4, 5]]), (chunks[:1] + chunks[2:], [[1], [3, 4, 5]])):
        result = extraction_groups(chunks, work, len, 40000, 4)
        assert [[c["passages"][0]["location"]["page"] for c in batch] for batch in result] == expected
    assert len(extraction_groups(chunks, chunks, len, 40000, 1)) == len(chunks)


def test_parent_and_closing_evidence_survive_multiple_windows_and_deep_repeated_titles():
    route = ["Part", "Chapter", "Section", "Translations"]
    nodes = [chunk(1, *route), *(chunk(i, *route, "Date") for i in range(2, 6)),
             chunk(6, "Other", "Date")]
    context = reading_context(nodes, [nodes[3]], {}, len, 48000)
    assert {1, 2, 5} <= {p["location"]["page"] for p in context["retrieved_originals"]}
    windows = [[chunk_view(c) for c in group] for group in (nodes[:3], nodes[3:5], nodes[5:])]
    state = {"overview_complete": {"0": ["Rule"], "1": ["Exception"], "2": ["Other"]}}
    assert local_map(nodes, [nodes[3]], windows, state, len, 200) == ["Exception", "Rule"]
    state.update(plans={n["id"]: {"notes": [{"title": n["id"], "body_md": n["segments"][0]["text"]}]}
                        for n in nodes}, observations={})
    batches = upward_windows(nodes, state, len, 230)
    assert all(len(encoded(b)) <= 230 for b in batches)
    assert [row["title"] for b in batches for row in b] == [n["id"] for n in nodes]
    for b in batches:
        assert b[0]["section"] == [r["title"] for r in nodes[int(b[0]["title"][1:])-1]["segments"][0]["locator"]["section_path"]]


def test_short_prologue_and_quotes_are_assessed_even_beside_metadata():
    data = [chunk(1, text="«Watch the dates.» — Editor"), chunk(2, "Pròleg", text="© 2026"),
            chunk(2, "Pròleg", text="The translator disputes the attribution."),
            chunk(3, text="INTRODUCCIÓN"), chunk(4, text="A method requires evidence.")]
    data.extend(chunk(i, text="The remaining material.") for i in range(5, 11))
    assert not classify_non_substantive_chunks(data)
    assert opening_roles(data) == {"passage_1": "possible epigraph", "passage_2": "opening",
                                   "passage_3": "opening", "passage_4": "opening"}


def test_mixed_introduction_reaches_reader_with_exact_coverage_and_no_extra_pass():
    reader, calls, _ = setup(count=3)
    for i, c in enumerate(reader.chunks):
        c["segments"][0]["locator"] = {"section": "Preface" if i == 0 else "Body"}
    result, _ = SemanticReader(reader).run()
    request, = [c for c in calls if c["phase"] == "interpret"]
    assert request["opening_candidates"] == {"passage_1": "opening"}
    assert len(result["coverage"]) == len(reader.chunks)
    assert calls[-1]["phase"] == "verify"


def test_reducer_retains_a_verified_example_from_another_chunk_but_checks_the_original():
    a, b = chunk(1, "Rule"), chunk(2, "Example")
    source = {"origin_id": "book", "label": "Book", "segments": a["segments"] + b["segments"]}
    plan = {"evidence_segments": b["segments"], "notes": [
        {"title": "The date matters", "body_md": "The example explains why.", "source_segment_id": "s1",
         "citations": [{"segment_id": "s1", "quote": "Claim 1."}, {"segment_id": "s2", "quote": "Claim 2."},
                       {"segment_id": "s2", "quote": "Wrong."}]}]}
    notes, warnings = validate_and_reduce_plans(grounded_plans([(a, plan)]), [source], [],
                                               normalized_text=str, validate_dimensions=validate_ai_dimensions)
    assert not warnings
    assert [c["locator"]["page"] for c in notes[0]["citations"]] == [1, 2]
    assert notes[0]["source_section_path"][0]["title"] == "Rule"


def test_deep_paths_are_transmitted_once_without_mutating_source_locators():
    source = {"origin_id": "book", "label": "Book",
              "segments": [chunk(i, "Part", "Chapter", "Section", "Topic", "Example")["segments"][0]
                           for i in range(1, 10)]}
    before = deepcopy(source)
    parts = reading_chunks([source], budget=2000, count=len)
    assert len(parts) == 1
    view = chunk_view(parts[0])
    assert len(view["section_path"]) == 5
    assert [dict(p["location"], section_path=view["section_path"]) for p in view["passages"]] == [
        item["locator"] for item in before["segments"]]
    assert source == before


def test_repeated_observations_and_quotes_are_reversible_even_with_duplicate_text():
    words = "A repeated passage can have more than one origin. " * 4
    sources = [{"text": words, "location": {"page": i}} for i in [3, 4]]
    note = {"title": "Claim", "body_md": "Claim.", "quotes": [words], "properties": {}}
    request = {"phase": "verify", "reading_engine": "semantic", "output_schema": review_schema(2, []),
               "notes": [{"note": note, "primary": s, "support": [], "prior_observations": [words * 2]} for s in sources]}
    original = deepcopy(request)
    selection = quote_selection(request)
    wire = json.loads(selection.input)
    assert request == original
    assert [wire["shared_observations"][entry["observation_set"]] for entry in wire["notes"]] == [[words * 2]] * 2
    keys = [source_key(s) for s in reversed(sources)]
    payload = {"instruction": "", "provisional_review": {"changes": [
        {"replacement": {"quotes": [words, words], "quote_source_keys": keys}}]}}
    untouched = deepcopy(payload)
    share_provisional(payload, {1: words, 2: words}, {1: keys[1], 2: keys[0]})
    assert payload["provisional_review"]["changes"][0]["replacement"]["provisional_quote_ids"] == [2, 1]
    copy = deepcopy(untouched)
    share_provisional(copy, {1: words, 2: words}, {1: keys[0], 2: keys[0]})
    assert copy == untouched


def test_a_deferred_preface_claim_needs_evidence_but_a_decorative_epigraph_does_not():
    from backend.domains.llm_wiki.reading_units import unit_audits

    intro = chunk(1, "Introducció", text="The date determines whether the theory was new.")
    quote = chunk(2, text="«For the journey.»")
    plans = {"c1": {"notes": [], "coverage": [{"segment_id": "s1", "reason": "Developed later"}]},
             "c2": {"notes": [], "coverage": [{"segment_id": "s2", "reason": "Decorative epigraph"}]}}
    assert unit_audits(plans, [intro, quote], reviewed=True) == ["s1"]


def test_deep_paths_fit_the_uncompressed_request_before_quote_binding():
    for title in ("The present document studies the role of literary criticism in modern science at length",
                  "Crítica literària, música i interpretació. La qüestió de l’autoria en la història de les literatures hispàniques i europees"):
        _check_deep_reading(title)


def _check_deep_reading(title):
    from backend.domains.llm_wiki.origins import finalize_origin
    from backend.domains.llm_wiki.source_structure import HeadingContext
    from backend.services.llm_wiki_reading_runtime import token_bound

    headings = HeadingContext("pdf-number:")
    for i in range(1, 7):
        headings.push(i, ".".join(["1"] * i) + ". " + title)
    origin = finalize_origin({"kind": "pdf", "label": "Test", "segments": [
        {"text": f"Term {i}.", "locator": {**headings.locator(), "page": 6, "paragraph": i}} for i in range(1, 50)]})
    for budget in (32000, 48000):
        reader, calls, _ = setup(count=1)
        reader.dependencies.input_budget = budget
        reader.origins = [origin]
        reader.chunks = reading_chunks([origin], budget=min(8192, budget // 5), count=token_bound)
        engine = SemanticReader(reader)
        groups = extraction_groups(reader.chunks, reader.chunks, token_bound, budget, 4)
        offset = 0
        for batch in groups:
            group = reader.chunks[offset:offset + len(batch)]
            offset += len(group)
            key, prepared = engine.prepare_interpretation(group, "M")
            engine.ask_interpretation(reader, key, prepared, group)
        assert sum(len(call["primary_passages"]) for call in calls) == 49


def test_nested_preface_is_not_a_cover_and_unheaded_deferrals_are_audited():
    from backend.domains.llm_wiki.reading_units import unit_audits

    first = chunk(1, "Preface", "Purpose", text="Purpose")
    first["segments"].append({**first["segments"][0], "id": "p", "text": "Only self-reported outcomes are considered"})
    assert not classify_non_substantive_chunks([first, *(chunk(i) for i in range(2, 10))])
    intro = chunk(1, text="Introducció")
    intro["segments"].append({**intro["segments"][0], "id": "p", "text": "The date determines novelty."})
    plans = {"c1": {"notes": [], "coverage": [{"segment_id": "s1", "reason": "Heading"},
                                              {"segment_id": "p", "reason": "Developed later"}]}}
    assert unit_audits(plans, [intro], reviewed=True) == ["p"]


def test_unheaded_preface_continues_on_same_page_across_batches_only_for_this_document():
    from backend.domains.llm_wiki.reading_units import unit_audits

    intro = chunk(1, text="Prefaci")
    continuation = chunk(2, text="The study excludes younger subjects.")
    continuation["segments"][0]["locator"]["page"] = 1
    other = {**chunk(3, text="A different book."), "origin_id": "other"}
    other["segments"][0]["locator"]["page"] = 1
    data = [intro, continuation, other]
    assert opening_roles(data) == {"passage_1": "opening", "passage_2": "opening context"}
    plans = {c["id"]: {"notes": [], "coverage": [{"segment_id": c["segments"][0]["id"],
             "reason": "Heading" if c is intro else "Developed later"}]} for c in data}
    assert unit_audits(plans, data, reviewed=True) == ["s2"]
    reader, _, _ = setup(count=1)
    reader.chunks = data
    _, prepared = SemanticReader(reader).prepare_interpretation([continuation], "M")
    assert prepared["payload"]["opening_candidates"] == {"passage_1": "opening context"}

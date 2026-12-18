"""Offline behavior of the semantic pass, from Brain notes to graph edges."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki import legacy_ports
from backend.domains.llm_wiki.citation_rendering import render_citations
from backend.services import agent_execution, llm_wiki_config, llm_wiki_storage
from backend.services import llm_wiki_suggestions as service

FIRST = "La memòria col·lectiva canvia quan s'obren els arxius."
SECOND = "Los archivos modifican la memoria de una comunidad."


def proposal(left="a", right="b", **changes):
    return {
        "kind": "support", "title": "Arxius i memòria",
        "why": "Les dues notes vinculen l'accés als arxius amb el canvi de la memòria.",
        "member_ids": [left, right], "evidence": [FIRST, SECOND], **changes,
    }


@pytest.fixture
def brain(monkeypatch, tmp_path):
    pages, prompts, response = [], [], []

    def note(key, text, resource="", **metadata):
        path = tmp_path / f"{key}.md"
        path.write_text(f"---\ntitle: 'Private --- metadata'\n---\n{text}\n", encoding="utf-8")
        page = SimpleNamespace(
            id=key, title=f"Note {key}", path=path,
            metadata=llm_wiki_storage.prepare_managed_markdown({
                "id": key, "note_type": "lectura", "llm_wiki_resource_id": resource, **metadata,
            }),
        )
        pages.append(page)
        return page

    def generate(operation, prompt, **kwargs):
        prompts.append((operation, json.loads(prompt), len(prompt.encode())))
        return json.dumps({"suggestions": response}), "fake"

    table = {"properties": [
        {"id": "material", "name": "Old catalog", "type": "relation"},
        {"id": "kind", "name": "Category", "type": "select"},
        {"id": "renamed", "name": "Reading material", "type": "relation",
         "aliases": ["Original name"], "config": {"plugin_roles": {"llm-wiki": "source:books"}}},
    ]}
    monkeypatch.setattr(legacy_ports, "table_pages", lambda _: pages)
    monkeypatch.setattr(legacy_ports, "table_by_id", lambda _: table)
    monkeypatch.setattr(legacy_ports, "path_for", lambda key: tmp_path / key)
    monkeypatch.setattr(llm_wiki_config, "load_config", lambda: {
        "ui_locale": "ca", "brain_table_id": "brain", "brain_roles": {"note_type": "kind"},
        "source_tables": [{"table_id": "docs", "relation_property_id": "material"}],
    })
    monkeypatch.setattr(agent_execution, "generate_for", generate)
    return SimpleNamespace(note=note, prompts=prompts, response=response)


def test_managed_provenance_and_citations_reach_the_inbox_and_graph(brain):
    cites = render_citations([{"quote": FIRST, "locator": {"page": 5}}], "Book", "one")
    page = brain.note("a", f"<!-- gnosi:llm-wiki:start note:x -->\nIdea.{cites}"
                      "<!-- gnosi:llm-wiki:end note:x -->", "one",
                      Fonts=["[[Obsolete|two]]"], llm_wiki_review_status="joint_validated")
    assert "llm_wiki_resource_id" not in page.metadata
    state = llm_wiki_storage.page_state_path("a")
    original = page.path.read_bytes(), state.read_bytes()
    brain.note("b", SECOND, "two", llm_wiki_review_status="validated")
    brain.note("x", "Review problem", "three", llm_wiki_review_status="pending")
    brain.note("y", "Retired", "four", llm_wiki_stale=True)
    brain.note("z", "Empty form", "five", is_template=True)
    brain.response.extend([proposal(), proposal("a", "x"), proposal("a", "y")])

    assert service.generate_suggestions("brain") == 1
    [(operation, prompt, _)] = brain.prompts
    assert (operation, prompt["task"], prompt["data"]["language"]) == (
        "knowledge", "knowledge.connections", "Catalan",
    )
    notes = {n["id"]: n for n in prompt["data"]["notes"]}
    assert {key: n["source"] for key, n in notes.items()} == {"a": "one", "b": "two"}
    assert FIRST in notes["a"]["excerpt"]
    assert all(value not in str(notes) for value in ("gnosi:", "gnosi-cite:", "metadata"))
    [item] = service.localized_queue("ca")
    assert item["member_titles"] == ["Note a", "Note b"]
    assert item["evidence"] == [FIRST, SECOND]
    assert service.list_graph_edges() == [{
        "source": "a", "target": "b", "kind": "suggestion",
        "reason": item["title"], "suggestion_id": item["id"],
    }]
    assert service.pop_suggestion(str(item["id"])) == item
    assert service.list_graph_edges() == []
    assert (page.path.read_bytes(), state.read_bytes()) == original


@pytest.mark.parametrize("relation", [
    {"renamed": ["one"]}, {"Original name": ["one"]}, {"Old catalog": ["one"]},
    {"Reading material": "[[First book|one]]"}, {"Fonts": ["[[First book|one]]"]},
])
def test_registered_and_legacy_source_relations(brain, relation):
    brain.note("a", FIRST, **relation)
    brain.note("b", SECOND, "two")
    brain.response.append(proposal())
    assert service.generate_suggestions("brain") == 1


def test_no_invocation_for_ineligible_notes_or_absent_focus(brain, monkeypatch):
    reads = []
    original = service.read_metadata_text

    def track(path, **kwargs):
        reads.append(path)
        return original(path, **kwargs)

    monkeypatch.setattr(service, "read_metadata_text", track)
    brain.note("a", FIRST, "one", Fonts=["[[Unrelated|three]]"])
    brain.note("b", SECOND, "one", Fonts=["[[Unrelated|four]]"])
    brain.note("c", SECOND, "two", llm_wiki_review_status="pending")
    brain.note("d", SECOND, "three", note_type="index")
    assert service.generate_suggestions("brain") == 0
    brain.note("e", SECOND, "two")
    assert service.generate_suggestions("brain", focus_ids=["c"]) == 0
    assert brain.prompts == []
    assert not any(path.suffix == ".md" for path in reads)


def test_subitems_never_become_connection_sources_or_targets(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.note("child", SECOND, "three", parent_id="a")
    brain.note("nested", FIRST, note_type="permanent", parent_id="child")
    brain.note("editorial", SECOND, "four", llm_wiki_editorial_parent_id="b")
    brain.response.extend([proposal(), proposal("a", "child"), proposal("nested", "b"),
                           proposal("a", "editorial")])

    assert service.generate_suggestions("brain", focus_ids=["child", "nested", "editorial"]) == 0
    assert brain.prompts == []
    assert service.generate_suggestions("brain") == 1
    [(_, prompt, _)] = brain.prompts
    assert {row["id"] for row in prompt["data"]["notes"]} == {"a", "b"}
    assert [item["member_ids"] for item in service.load_queue()] == [["a", "b"]]


def test_connection_queue_rechecks_parent_after_model_response(brain, monkeypatch):
    brain.note("a", FIRST, "one")
    moved = brain.note("b", SECOND, "two")
    generate = agent_execution.generate_for
    brain.response.append(proposal())

    def demote(*args, **kwargs):
        result = generate(*args, **kwargs)
        moved.metadata["parent_id"] = "a"
        return result

    monkeypatch.setattr(agent_execution, "generate_for", demote)
    assert service.generate_suggestions("brain", focus_ids=["a"]) == 0
    assert service.load_queue() == []
    assert len(brain.prompts) == 1

    moved.metadata.pop("parent_id")
    monkeypatch.setattr(agent_execution, "generate_for", generate)
    assert service.generate_suggestions("brain", focus_ids=["a"]) == 1
    assert [item["member_ids"] for item in service.load_queue()] == [["a", "b"]]


@pytest.mark.parametrize("bad", [
    {"evidence": []}, {"evidence": [FIRST]}, {"evidence": [FIRST, "Made up"]},
    {"evidence": [SECOND, FIRST]}, {"evidence": [FIRST, FIRST]}, {"evidence": SECOND},
    {"member_ids": ["a", "b", "missing"]}, {"member_ids": ["a", "b", "a"]},
    {"member_ids": "ab"}, {"why": ""}, {"kind": "invented"}, {"title": ["Not text"]},
    {"member_ids": 7}, {"evidence": 1}, {"evidence": [".", "."]},
])
def test_unsupported_rows_do_not_poison_a_valid_manual_connection(brain, bad):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, note_type="permanent")
    brain.response.extend([proposal(**bad), proposal(kind="gap", title="Valid question")])
    assert service.generate_suggestions("brain") == 1
    [saved] = service.load_queue()
    assert saved["title"] == "Valid question"


def test_pending_and_unfocused_groups_do_not_exhaust_the_cap(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.note("c", SECOND, "three")
    brain.note("d", FIRST, "four")
    service.add_suggestions([{"id": "existing", **proposal()}])
    brain.response.extend([proposal("d", "b"), proposal("b", "a", evidence=[SECOND, FIRST])] * 8)
    brain.response.append(proposal("a", "c"))
    assert service.generate_suggestions("brain", focus_ids=["a"]) == 1
    assert [s["member_ids"] for s in service.load_queue()] == [["a", "b"], ["a", "c"]]
    assert brain.prompts[0][1]["data"]["focus_ids"] == ["a"]
    assert brain.prompts[0][1]["data"]["pending_groups"] == [["a", "b"]]


def test_large_brain_finds_rare_cross_source_matches_beyond_the_first_pages(brain):
    for i in range(130):
        brain.note(f"n{i}", "Common preamble in all the notes. " * 80, "one")
    brain.note("a", FIRST + " Microhistòria.", "one")
    brain.note("b", SECOND + " Microhistòria.", "two")
    brain.response.extend([proposal("n99", "b", evidence=["Common preamble", SECOND]), proposal()])
    assert service.generate_suggestions("brain") == 1
    [(_, prompt, size)] = brain.prompts
    assert size < 36_000
    assert {"a", "b"} <= {n["id"] for n in prompt["data"]["notes"]}
    assert service.load_queue()[0]["member_ids"] == ["a", "b"]


def test_same_source_is_rejected_even_when_other_resources_are_available(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "one")
    brain.note("c", SECOND, "two")
    brain.response.extend([proposal(), proposal("a", "c")])
    assert service.generate_suggestions("brain") == 1
    assert service.load_queue()[0]["member_ids"] == ["a", "c"]


def test_only_pending_pair_is_not_requested_again(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.response.append(proposal())
    assert service.generate_suggestions("brain") == 1
    assert service.generate_suggestions("brain") == 0
    assert len(brain.prompts) == 1


def test_duplicate_groups_do_not_consume_the_eight_review_slots(brain):
    brain.note("a", FIRST, "one")
    for i in range(10):
        brain.note(f"b{i}", SECOND, "two")
        brain.response.extend([proposal("a", f"b{i}"), proposal(f"b{i}", "a", evidence=[SECOND, FIRST])])
    assert service.generate_suggestions("brain") == 8
    assert [s["member_ids"] for s in service.load_queue()] == [["a", f"b{i}"] for i in range(8)]


def test_long_reading_preserves_the_original_passage_without_joining_distant_text(brain):
    cites = render_citations([{"quote": FIRST, "locator": {"page": 5}}], "Book", "one")
    brain.note("a", "Long text. " * 200 + cites, "one")
    brain.note("b", SECOND, "two")
    brain.response.extend([proposal(evidence=["### Cites", SECOND]), proposal()])
    assert service.generate_suggestions("brain") == 1
    assert service.load_queue()[0]["evidence"] == [FIRST, SECOND]
    assert len(brain.prompts[0][1]["data"]["notes"][0]["excerpt"]) <= 1200


def test_maintenance_reads_renamed_permanent_field_only_when_semantic(brain, monkeypatch):
    from backend.services import llm_wiki_actions, llm_wiki_index_jobs, llm_wiki_indices, llm_wiki_lint

    monkeypatch.setattr(llm_wiki_index_jobs, "retry_pending_indexes", lambda *_: None)
    monkeypatch.setattr(llm_wiki_indices, "rebuild_indexes", lambda *_: {})
    monkeypatch.setattr(llm_wiki_lint, "run_lint", lambda *_: {})
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, note_type="", Category="Permanent")
    brain.response.append(proposal())
    assert llm_wiki_actions.run_maintenance()["suggestions_queued"] == 0
    assert brain.prompts == []
    report = llm_wiki_actions.run_maintenance(semantic=True)
    assert report["suggestions_queued"] == report["suggestions_pending"] == 1
    assert len(brain.prompts) == 1


@pytest.mark.parametrize("name", ["Fonts", "Fuente", "Sources"])
def test_unbound_legacy_relation_accepts_a_normalized_id(brain, monkeypatch, name):
    from backend.services.relation_links import relation_keys_from_table, strip_relation_wikilinks

    table = {"properties": [{"type": "relation", "name": name, "relation_database_id": "books"}]}
    monkeypatch.setattr(legacy_ports, "table_by_id", lambda _: table)
    relation = strip_relation_wikilinks({name: ["[[Book|one]]"]}, relation_keys_from_table(table))
    brain.note("a", FIRST, **relation)
    brain.note("b", SECOND, "two")
    brain.response.append(proposal())
    assert service.generate_suggestions("brain") == 1


def test_all_pending_groups_including_triples_need_no_repeat_call(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.note("c", SECOND, "three")
    brain.response.extend([proposal(), proposal("a", "c"), proposal("b", "c", evidence=[SECOND, SECOND])])
    assert service.generate_suggestions("brain") == 3
    brain.response.append(proposal(member_ids=["a", "b", "c"], evidence=[FIRST, SECOND, SECOND]))
    assert service.generate_suggestions("brain") == 1
    assert service.generate_suggestions("brain") == 0
    assert len(brain.prompts) == 2


@pytest.mark.parametrize("body", [
    "...", "## An isolated heading", "<!-- not content -->", "<https://example.test/entry>",
    "[https://example.test](https://example.test)", "## <!-- note-anchor --> Archive heading",
    "![](file:///synthetic/notes.png)", "[Document](file:///synthetic/paper.pdf)",
    "<ftp://example.test/archive>", "…" * 1200 + "Body",
    "[Paper](file:///Users/Synthetic/Research_(2024)/Private-notes.pdf)",
    "[Paper](<file:///Users/Synthetic/Research (2024)/Private notes.pdf>)",
    "[Archive][doc]\n\n[doc]: file:///Users/Synthetic/Private-notes.pdf",
    "[[*Archives*|archive-id]] [Next](chapter.md)",
    "[[1]](chapter.md)", "![[Cover]](images/compressed.jpg)", "[[[source]]](source)",
    "[[1]](<file:///Users/Synthetic/Research (2024)/Private notes.pdf>)",
])
def test_unquotable_text_does_not_trigger_a_call(brain, body):
    brain.note("a", body, "one")
    brain.note("b", SECOND, "two")
    assert service.generate_suggestions("brain") == 0
    assert not brain.prompts


def test_headings_and_link_destinations_cannot_support_a_connection(brain):
    brain.note("a", "## Metadata hint\n\n## <!-- anchor --> Archive heading\n" + FIRST, "one")
    brain.note("b", "[Reference](https://example.test/entry)\n\n"
               "[Document](file:///synthetic/paper.pdf)\n\n" + SECOND, "two")
    brain.response.extend([
        proposal(evidence=["Metadata hint", SECOND]),
        proposal(evidence=[FIRST, "https://example.test/entry"]),
        proposal(evidence=["Archive heading", SECOND]),
        proposal(evidence=[FIRST, "file:///synthetic/paper.pdf"]),
        proposal(),
    ])
    assert service.generate_suggestions("brain") == 1
    assert service.load_queue()[0]["evidence"] == [FIRST, SECOND]


def test_malformed_unicode_cannot_prevent_a_valid_group_being_saved(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.note("c", SECOND, "three")
    brain.response.extend([proposal(title="Invalid \ud802"), proposal("a", "c")])
    assert service.generate_suggestions("brain") == 1
    assert service.load_queue()[0]["member_ids"] == ["a", "c"]


def test_unrelated_permanent_does_not_authorize_an_unknown_reading(brain):
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.note("c", SECOND)
    brain.note("d", FIRST, note_type="permanent")
    brain.response.extend([
        proposal(member_ids=["a", "b", "c"], evidence=[FIRST, SECOND, SECOND]),
        proposal("d", "c"),
    ])
    assert service.generate_suggestions("brain") == 1
    assert service.load_queue()[0]["member_ids"] == ["d", "c"]


def test_links_in_prose_do_not_expose_destinations_or_join_separate_passages(brain):
    brain.note("a", "Before [Paper](file:///tmp/Study_(2024)/Private-notes.pdf) " + FIRST, "one")
    brain.note("b", "[[*Archives*|archive-id]] [Next](chapter.md) [[1]](paper.pdf) " + SECOND, "two")
    brain.response.extend([
        proposal(evidence=["Private-notes.pdf", SECOND]),
        proposal(evidence=[FIRST, "archive-id"]),
        proposal(evidence=[FIRST, "paper.pdf"]),
        proposal(evidence=["Before " + FIRST, SECOND]),
        proposal(),
    ])
    assert service.generate_suggestions("brain") == 1
    assert service.load_queue()[0]["evidence"] == [FIRST, SECOND]
    notes = str(brain.prompts[0][1]["data"]["notes"])
    assert "Before" in notes
    assert all(value not in notes for value in ("Private-notes", "archive-id", "paper.pdf"))


def test_multi_source_focus_prioritizes_visible_view_resources_over_unrelated_books(brain):
    for i in range(40):
        brain.note(f"other{i}", f"Unrelated book {i} about gardening and soil chemistry. " * 25, f"book-{i}")
    focus_ids = []
    for res in ("met-1", "met-2", "met-3"):
        for j in range(6):
            nid = f"{res}-{j}"
            focus_ids.append(nid)
            brain.note(nid, f"Zettelkasten permanent notes method in {res} note {j}. " * 12, res)
    brain.response.append(proposal(
        "met-1-0", "met-2-0",
        evidence=["Zettelkasten permanent notes method in met-1 note 0.", "Zettelkasten permanent notes method in met-2 note 0."],
    ))
    assert service.generate_suggestions("brain", focus_ids=focus_ids) == 1
    sent_ids = [n["id"] for n in brain.prompts[0][1]["data"]["notes"]]
    assert sum(1 for nid in sent_ids if nid in set(focus_ids)) >= 12
    assert {"met-1-0", "met-2-0", "met-3-0"} <= set(sent_ids)


def test_single_source_focus_keeps_multiple_focused_notes_and_cross_source_matches(brain):
    for i in range(30):
        brain.note(f"other{i}", f"Unrelated topic {i} about astronomy and stars. " * 25, f"book-{i}")
    brain.note("partner-a", "Zettelkasten slip-box index cards and atomic writing workflow. " * 15, "book-partner")
    focus_ids = []
    for j in range(15):
        nid = f"zet-{j}"
        focus_ids.append(nid)
        brain.note(nid, f"Zettelkasten slip-box atomic writing workflow note {j}. " * 15, "book-zet")
    brain.response.append(proposal(
        "zet-0", "partner-a",
        evidence=["Zettelkasten slip-box atomic writing workflow note 0.", "Zettelkasten slip-box index cards and atomic writing workflow."],
    ))
    assert service.generate_suggestions("brain", focus_ids=focus_ids) == 1
    sent_ids = [n["id"] for n in brain.prompts[0][1]["data"]["notes"]]
    assert sum(1 for nid in sent_ids if nid in set(focus_ids)) >= 6
    assert "partner-a" in sent_ids


def test_run_maintenance_forwards_focus_ids_when_semantic(brain, monkeypatch):
    from backend.services import llm_wiki_actions, llm_wiki_index_jobs, llm_wiki_indices, llm_wiki_lint

    monkeypatch.setattr(llm_wiki_index_jobs, "retry_pending_indexes", lambda *_: None)
    monkeypatch.setattr(llm_wiki_indices, "rebuild_indexes", lambda *_: {})
    monkeypatch.setattr(llm_wiki_lint, "run_lint", lambda *_: {})
    captured = {}

    def fake_generate(brain_table_id, language=None, focus_ids=None):
        captured["brain_table_id"] = brain_table_id
        captured["focus_ids"] = focus_ids
        return 0

    monkeypatch.setattr(service, "generate_suggestions", fake_generate)
    llm_wiki_actions.run_maintenance(semantic=True, focus_ids=["n1", "n2"])
    assert captured == {"brain_table_id": "brain", "focus_ids": ["n1", "n2"]}


def test_semantic_maintenance_skips_heavy_index_rebuild_and_lint(brain, monkeypatch):
    from backend.services import llm_wiki_actions, llm_wiki_index_jobs, llm_wiki_indices, llm_wiki_lint

    def fail(*_args, **_kwargs):
        raise AssertionError("Heavy maintenance must not run during semantic connection analysis")

    monkeypatch.setattr(llm_wiki_index_jobs, "retry_pending_indexes", fail)
    monkeypatch.setattr(llm_wiki_indices, "rebuild_indexes", fail)
    monkeypatch.setattr(llm_wiki_lint, "run_lint", fail)
    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.response.append(proposal())

    report = llm_wiki_actions.run_maintenance(semantic=True, focus_ids=["a"])
    assert report["suggestions_queued"] == 1
    assert report["suggestions_pending"] == 1
    assert report["indexes"] == {}


def test_suggestions_prefer_local_search_cache_and_skip_unavailable_cloud_files(brain, monkeypatch):
    from backend.services import llm_wiki_indices
    from backend.utils.metadata_io import MetadataUnavailable

    brain.note("a", FIRST, "one")
    brain.note("b", SECOND, "two")
    brain.note("c", "Cloud only", "three")

    monkeypatch.setattr(
        llm_wiki_indices,
        "load_search_cache",
        lambda _table_id: [
            {"id": "a", "excerpt": f"<!-- gnosi:llm-wiki:start note:a --> {FIRST} <!-- gnosi:llm-wiki:end note:a -->"},
            {"id": "b", "excerpt": f"<!-- gnosi:llm-wiki:start note:b --> {SECOND} <!-- gnosi:llm-wiki:end note:b -->"},
        ],
    )
    original_read = service.read_metadata_text
    reads = []

    def guarded_read(path, **kwargs):
        if path.suffix != ".md":
            return original_read(path, **kwargs)
        reads.append(path.name)
        raise MetadataUnavailable("Cloud file is unavailable")

    monkeypatch.setattr(service, "read_metadata_text", guarded_read)
    brain.response.append(proposal())
    assert service.generate_suggestions("brain") == 1
    assert reads == ["c.md"]


def test_schedule_post_publication_suggestions_runs_focused_pass(monkeypatch):
    import threading

    done = threading.Event()
    captured = {}

    def fake_generate(brain_table_id, language=None, focus_ids=None):
        captured["brain_table_id"] = brain_table_id
        captured["focus_ids"] = focus_ids
        done.set()
        return 1

    monkeypatch.setattr(service, "generate_suggestions", fake_generate)
    service.schedule_post_publication_suggestions("brain", ["n1", "", "n2"])
    assert done.wait(timeout=5)
    assert captured == {"brain_table_id": "brain", "focus_ids": ["n1", "n2"]}


def test_single_source_focus_excludes_unknown_reading_notes_and_rotates_batches():
    from backend.domains.llm_wiki import connection_proposals as cp

    notes = [{"id": "perm-1", "title": "Manual", "source": "?", "note_type": "permanent", "excerpt": "Unrelated manual note about cooking recipes."}]
    for i in range(10):
        notes.append({
            "id": f"unknown-{i}", "title": "Unknown", "source": "?", "note_type": "lectura",
            "excerpt": f"Zettelkasten atomic cards indexing workflow {i}. " * 12,
        })
    focus_ids = set()
    for i in range(25):
        nid = f"z-focus-{i:02d}"
        focus_ids.add(nid)
        notes.append({
            "id": nid, "title": f"Focus {i}", "source": "book-a", "note_type": "lectura",
            "excerpt": f"Zettelkasten slipbox atomic cards topic{i} workflow. " * 12,
        })
        notes.append({
            "id": f"partner-{i:02d}", "title": f"Partner {i}", "source": "book-b", "note_type": "lectura",
            "excerpt": f"Zettelkasten slipbox atomic cards topic{i} workflow. " * 12,
        })

    batches = cp.select_batches(notes, focus_ids, max_batches=3)
    assert len(batches) >= 2
    for batch_notes, batch_pairs in batches:
        assert all(not (n["source"] == "?" and n["note_type"] == "lectura") for n in batch_notes)
        assert batch_pairs
    first_anchors = {a for a, _ in batches[0][1]}
    second_anchors = {a for a, _ in batches[1][1]}
    assert first_anchors != second_anchors


def test_supported_tolerates_typographic_quotes_and_extra_spaces(brain):
    brain.note("a", "Ahrens explica  «el método  Zettelkasten» con claridad.", "one")
    brain.note("b", "Eco propone organizar “fichas de lectura” temáticas.", "two")
    brain.response.append(proposal(
        evidence=[
            'Ahrens explica "el método Zettelkasten" con claridad.',
            'Eco propone organizar "fichas de lectura" temáticas.',
        ],
    ))
    assert service.generate_suggestions("brain") == 1


def test_min_pair_score_stops_extra_batches_for_weak_pairs():
    from backend.domains.llm_wiki import connection_proposals as cp

    notes = []
    focus_ids = set()
    for i in range(25):
        nid = f"f-{i:02d}"
        focus_ids.add(nid)
        notes.append({
            "id": nid, "title": f"Focus {i}", "source": "book-a", "note_type": "lectura",
            "excerpt": f"Alpha{i} unique word plus sharedterm. " * 25,
        })
        notes.append({
            "id": f"p-{i:02d}", "title": f"Partner {i}", "source": "book-b", "note_type": "lectura",
            "excerpt": f"Beta{i} unrelated prose plus sharedterm. " * 25,
        })
    batches = cp.select_batches(notes, focus_ids, max_batches=10, min_pair_score=99.0)
    assert len(batches) == 1

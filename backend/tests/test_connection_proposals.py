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

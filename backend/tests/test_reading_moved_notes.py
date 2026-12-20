"""Reprocessing preserves manually annotated physical pages."""
from dataclasses import replace
from itertools import count

import pytest

from backend.domains.llm_wiki import writing
from backend.domains.llm_wiki.documents import extract_html
from backend.domains.llm_wiki.origins import finalize_origin
from backend.services import llm_wiki
from backend.tests.test_llm_wiki_writing_open_metadata_contract import _dependencies, _Page


def _reduce(sections):
    origin = finalize_origin(dict(kind="html", label="Book", segments=extract_html(
        "".join(f"<h1>{title}</h1><p>{text}</p>" for title, text in sections))))
    notes = [dict(title="Rule", body_md=s["text"], source_segment_id=s["id"],
                  citations=[dict(segment_id=s["id"], quote=s["text"])]) for s in origin["segments"]]
    result, warnings = llm_wiki._validate_and_reduce_plans([(origin, {"notes": notes})], [origin], [])
    assert not warnings
    return dict(notes=result)


@pytest.mark.parametrize("legacy", [False, True, "direct", "multiple"])
def test_shifted_notes_and_repeated_occurrences(tmp_path, legacy):
    pages, ids = {}, count()
    def save(path, metadata, body):
        pages[path] = _Page(metadata["id"], path, dict(metadata))
        path.write_text(body)
    dep = replace(_dependencies(tmp_path), get_pages_for_table=lambda _: list(pages.values()),
                  uuid_factory=lambda: str(next(ids)), get_unique_filepath=lambda *_: tmp_path / f"{len(pages)}.md",
                  save_page_md=save, parse_frontmatter=lambda text, path: (dict(pages[path].metadata), text))
    def publish(plan):
        return writing.apply_plan(plan, "book", "Book", "brain", dependencies=dep)
    rule = ("Storage", "Keep dry.")
    initial = _reduce([rule])
    if legacy:
        note = initial["notes"][0]
        note["managed_key"] = note.pop("_physical_key")
        note.pop("_passage_anchor")
    publish(initial)
    path = next(iter(pages))
    path.write_text(path.read_text() + "\nManual annotation.")
    if legacy is True:
        assert publish(_reduce([rule]))["updated"] == ["Rule"]
    prefix = "Keep cool.</p><p>Keep quiet." if legacy == "multiple" else "Keep cool."
    shifted = _reduce([("Other", prefix), rule])
    result = publish(shifted)
    assert len(result["created"]) == (2 if legacy == "multiple" else 1)
    assert len(result["updated"]) == 1
    assert not publish(_reduce([("Other", prefix), rule]))["created"]
    assert path.read_text().count("Keep dry.") == 1
    assert "Manual annotation." in path.read_text()
    assert pages[path].id == "0" and not pages[path].metadata["llm_wiki_stale"]
    ambiguous = _reduce([rule, rule])
    assert len(publish(ambiguous)["created"]) == 2
    assert ambiguous["warnings"]
    assert "Manual annotation." in path.read_text() and not pages[path].metadata["llm_wiki_stale"]
    collapsed = _reduce([rule])
    publish(collapsed)
    assert collapsed["warnings"]

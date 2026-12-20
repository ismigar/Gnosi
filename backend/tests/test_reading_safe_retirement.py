"""Replacement is conditional on complete, readable indexed publication."""
from unittest.mock import Mock

import pytest

from backend.services import llm_wiki, llm_wiki_actions, llm_wiki_index_jobs, llm_wiki_storage
from backend.services.reading_replacement import Replacement, index_and_retire, protect


@pytest.mark.parametrize("failure", ["", "editorial", "index", "pending", "edit", "truncated", "cancel", "resume"])
def test_index_before_retirement(tmp_path, monkeypatch, failure):
    old, new = tmp_path / "old.md", tmp_path / "new.md"
    old.write_text("Old approved note")
    linked = [("old", old)]
    events = []
    monkeypatch.setattr(llm_wiki_storage, "page_state_path", lambda key: tmp_path / (key + ".json"))
    monkeypatch.setattr(llm_wiki_actions, "linked_brain_notes", lambda *_: linked)
    monkeypatch.setattr(llm_wiki_actions, "trash_linked_brain_notes",
                        lambda *_, **kw: events.append("trash") or ["old"])
    saved = {}
    monkeypatch.setattr(llm_wiki_storage, "update_job", lambda _, **kw: saved.update(kw))
    target = protect(Replacement("book", "brain"), {}, "job", "")
    assert saved == {"replacement_originals": ["old"]}
    target()
    new.write_text(llm_wiki._replace_note_block("", "key", "Verified"))
    linked.append(("new", new))
    monkeypatch.setattr(llm_wiki_storage, "load_page_state", lambda key: dict(
        llm_wiki_resource_id="book", llm_wiki_key="key", llm_wiki_review_status="validated"))
    report = dict(quality_status="validated", reviewed=True, review_completed=True,
                  created_ids=["new"], managed_keys=["key"])
    if failure == "resume":
        target = protect(None, saved, "next", "job")
        assert target.excluded_ids == {"old"}
    if failure == "editorial":
        report.update(quality_status="editorial_review", reviewed=False, pending_notes=1)
    if failure == "truncated":
        new.write_text("Bad")
    def index(*args):
        events.append("index")
        if failure == "index":
            raise OSError("no space")
        if failure == "edit":
            new.write_text("Changed during indexing")
        return dict(pending_notes=0, pending_indexes=int(failure == "pending"), resource_indexes=1)
    monkeypatch.setattr(llm_wiki_index_jobs, "index_publication", index)
    monkeypatch.setattr(llm_wiki_index_jobs, "refresh_published_resource", lambda *_: events.append("refresh") or {})
    check = Mock(side_effect=RuntimeError("cancel") if failure == "cancel" else None)
    args = target, check, "brain", {}, "source", "book", "Title", report
    if failure in ("index", "cancel"):
        with pytest.raises((OSError, RuntimeError)):
            index_and_retire(*args)
    else:
        index_and_retire(*args)
        if failure:
            assert report["warnings"] and not report["reviewed"]
    assert events == (["index"] if failure else ["index", "trash", "refresh"])

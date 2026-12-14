"""Model-free regression cases against disposable local storage."""
import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from backend.domains.agent import edit_receipts, page_format, gnosi_vault_tools
from backend.domains.agent.conversation_commands import interpret, correction, control
from backend.domains.agent.runtime_tools import _turn_model_tools
from backend.domains.vault.history.repository import HistoryRepository
from backend.services import agent_steps as steps, agent_reliability as rel
from backend.services.context_vars import active_vault_path


@pytest.fixture
def chat(tmp_path, monkeypatch):
    from backend.api import vault_routes
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setattr(vault_routes, "_create_page_version",
                        lambda page, p, force: HistoryRepository(tmp_path).create_file_version(page, p, force=force))
    monkeypatch.setattr(vault_routes, "register_page_in_index", lambda p: None)
    root = active_vault_path.set(tmp_path)
    trace = rel.Diagnostics()
    token = rel.current.set(trace)
    def set_turn(op, chat_id="chat"):
        trace.turn = steps.Turn(steps.Scope("profile", chat_id), op, "same", op, "p")
        return trace.turn.scope
    try:
        yield set_turn
    finally:
        rel.current.reset(token)
        active_vault_path.reset(root)


@pytest.mark.parametrize("stale", [False, True])
def test_checkpoint_and_restore(chat, tmp_path, monkeypatch, stale):
    path = tmp_path / "page.md"
    original = "---\nid: p\ntitle: Index\n---\n\n## Title\n\n- One\n- Two\n"
    path.write_text(original)
    scope = chat("numbered_bold")
    writes = Mock(wraps=page_format._write_page)
    monkeypatch.setattr(page_format, "_write_page", writes)
    monkeypatch.setattr("backend.services.agent_cancellation.is_cancelled", Mock(side_effect=[False, True, False]))
    assert page_format.format_page(path, "p", "numbered_bold")["error"] == "conflict"
    assert steps.load(scope.chat, "edit")["step"] == 1
    assert "1. One" in path.read_text()
    chat("resume")
    assert interpret("repren l'operacio", scope, []).page_id == "p"
    if stale:
        path.write_text(original + "external")
        assert page_format.format_page(path, "p", "resume")["error"] == "conflict"
        assert path.read_text().endswith("external") and writes.call_count == 1
        return
    assert page_format.format_page(path, "p", "resume")["verified"]
    assert writes.call_count == 2 and "**Title**" in path.read_text()
    chat("undo", "other")
    assert edit_receipts.restore_request(path, "p") is None
    chat("undo")
    args = edit_receipts.restore_request(path, "p")
    assert args and args["version_revision"] == edit_receipts.hashlib.sha256(original.encode()).hexdigest()
    edit_receipts.verify_approval(path, args)
    saved = path.read_bytes()
    path.write_text(original + "changed")
    from backend.domains.agent.gnosi_support import ActionConflictError
    with pytest.raises(ActionConflictError):
        edit_receipts.apply_undo(path, args)
    assert path.read_text().endswith("changed")
    path.write_bytes(saved)
    edit_receipts.apply_undo(path, args)
    assert path.read_text() == original
    assert not edit_receipts.restore_request(path, "p")


def test_duplicates_across_retries(chat, tmp_path, monkeypatch):
    from backend.agent.vault_tools import create_page
    monkeypatch.setattr("backend.domains.vault.links.runtime.register_page_in_index", lambda p: None)
    monkeypatch.setattr(gnosi_vault_tools, "_table", lambda _: {"id": "tasks"})
    monkeypatch.setattr(gnosi_vault_tools, "_table_folder", lambda _: "Tasks")
    chat("first")
    assert "Page created" in create_page.invoke({"title": "Example", "content": "body"})
    row = {"table_id_or_name": "tasks", "title": "Call"}
    assert "created" in gnosi_vault_tools.create_table_row.invoke(row)
    assert steps.reserve_creation("pending", "id") != "duplicate"
    chat("retry")
    assert steps.reserve_creation("pending", "id") == "duplicate"
    assert "second copy" in create_page.invoke({"title": "Example", "content": "body\n"})
    assert "second copy" in gnosi_vault_tools.create_table_row.invoke(row)
    assert len(list(tmp_path.glob("*/*.md"))) == 2


def test_language_and_isolation(chat):
    scope = chat("remember")
    refs = [{"type": "page", "id": "a", "ref": "new"}]
    assert interpret("numrea les llistes", scope, refs).operation == "numbered"
    assert interpret("no numrea les llistes", scope, refs) is None
    assert interpret("numrea les llistes?", scope, refs) is None
    assert correction("apren «dibuix» = «numera les llistes»").operation == "clarify"
    assert control(correction("apren «dibuix» = «llista els encapcalaments»"))
    assert not interpret("dibuix", steps.Scope("another", "other"), refs)
    assert interpret("dibuix", scope, refs).operation == "headings"
    with steps.transaction() as db:
        steps.put(db, scope.chat, "last", {"op": "numbered"})
    assert interpret("fes el mateix", scope, refs).page_id == "new"
    assert interpret("fes el mateix", scope, refs * 2).operation == "clarify"
    assert interpret("fes el mateix", chat("repeat", "another"), refs).operation == "clarify"


def test_relevance_keeps_late_required_and_grants():
    names = [f"list_other_{i}" for i in range(24)] + ["list_mail", "required", "remove", "explicit"]
    tools = [SimpleNamespace(name=name) for name in names]
    metadata = [{"name": t.name, "confirmation": "always" if t.name in {"remove", "explicit"} else "none"} for t in tools]
    selected = _turn_model_tools(tools, metadata, ["explicit"], user_message="correu",
                                 required_read_tool_names=["required"])
    assert {t.name for t in selected} == {"list_mail", "required", "explicit"}


def test_trends_need_two_complete_samples():
    rows = [dict(signal="turn", diagnostics_json=json.dumps({"model": "0123456789ab"}), agent_hash="a", mode="lookup",
                 required_tool="read_page", output_strategy="local_words", error_code="", updated_at=i,
                 verification_status="passed" if i < 17 else "limited", tool_names_json='["read_page"]') for i in range(20)]
    assert not rel.report(reversed(rows[1:]))["alerts"]
    alerts = rel.report(reversed(rows))["alerts"]
    assert {a["dimension"] for a in alerts} == {"tool", "model", "family"}
    assert all(a["prior"] == 0 and a["recent"] == 3 for a in alerts)


@pytest.mark.parametrize("operation", ["numbered", "numbered_bold"])
@pytest.mark.parametrize("edit", ["body", "title"])
def test_concurrent_save_never_becomes_an_undo_target(chat, tmp_path, monkeypatch, operation, edit):
    from backend.domains.vault.pages import foundation
    path = tmp_path / "page.md"
    path.write_text("---\nid: p\ntitle: Index\n---\n\n## Title\n\n- One\n- Two\n")
    save = foundation.write_page_with_revision

    def concurrent(*args):
        revision = save(*args)
        text = path.read_text()
        path.write_text(text + "later user edit\n" if edit == "body" else text.replace("Index", "later user edit"))
        return revision

    monkeypatch.setattr(foundation, "write_page_with_revision", concurrent)
    chat(operation)
    assert page_format.format_page(path, "p", operation)["error"] == "verification"
    chat("undo")
    assert edit_receipts.restore_request(path, "p") is None
    assert "later user edit" in path.read_text()

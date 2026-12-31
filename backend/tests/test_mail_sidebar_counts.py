"""Mailbox count regressions with disposable accounts and no external transport."""

import asyncio
import email
from contextlib import nullcontext
from unittest.mock import Mock

import httpx
import pytest
from fastapi import FastAPI, HTTPException

from backend.domains.mail.composition import router
from backend.services import hybrid_mail_service
from backend.services.workspace_service import get_workspace_context
from backend.domains.mail import cache
from backend.domains.mail.repositories import vault
from backend.domains.mail.routes import compose, messages
from backend.domains.mail.services import drafts
from backend.domains.mail.sync.idle import ImapIdleManager
from backend.domains.mail.sync.imap_mutations import _remove_draft_copy
from backend.services.imap_mail_sync_service import imap_sync_service
from backend.services.integration_manager import integration_manager

ACCOUNT = "counts@example.test"


@pytest.fixture
def mailbox(tmp_path, monkeypatch):
    cache._invalidate_mail_cache()
    for module in (drafts, vault):
        monkeypatch.setattr(module, "get_mail_vault_path", lambda: tmp_path)
    monkeypatch.setattr(integration_manager, "get_mail_account", lambda address, **kw: {"email": address})
    monkeypatch.setattr(integration_manager, "is_microsoft_account", lambda _: False)
    monkeypatch.setattr(integration_manager, "is_imap_account", lambda _: True)
    monkeypatch.setattr(imap_sync_service, "mail_folder", tmp_path)
    imap = Mock(capabilities=(b"UIDPLUS",))
    imap.select.return_value = "OK", [b"1"]
    monkeypatch.setattr(imap_sync_service, "_connect", lambda _: nullcontext(imap))
    monkeypatch.setattr(imap_sync_service, "_find_server_folder", lambda *args: "Drafts")
    yield imap
    cache._invalidate_mail_cache()


def test_read_refreshes_inbox_and_all_and_checks_store(mailbox, monkeypatch):
    def counts(_):
        unread = int(not mailbox.uid.called)
        return {"INBOX": {"total": 5, "unread": unread}, "all": {"total": 200, "unread": 131 + unread}}

    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts", counts)
    async def workflow():
        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_workspace_context] = lambda: None
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/api/mail/") as client:
            params = {"email": ACCOUNT}
            read = {**params, "folder": "INBOX"}
            initial = (await client.get("counts", params=params)).json()
            assert initial["INBOX"]["unread"] == 1
            mailbox.uid.return_value = "NO", [b"Rejected"]
            assert (await client.post("messages/imap_3/read", params=read)).status_code == 503
            assert (await client.get("counts", params=params)).json() == initial
            mailbox.uid.return_value = "OK", [br"1 (UID 3 FLAGS (\Seen))"]
            assert (await client.post("messages/imap_3/read", params=read)).status_code == 200
            mailbox.uid.assert_called_with("store", b"3", "+FLAGS", r"\Seen")
            refreshed = (await client.get("counts", params=params)).json()
            assert refreshed["INBOX"]["unread"] == 0
            assert refreshed["all"]["unread"] == 131

    asyncio.run(workflow())


def test_idle_event_invalidates_only_its_account_before_notifying(mailbox, monkeypatch):
    idle = ImapIdleManager()
    for key in (ACCOUNT, "other"):
        cache._COUNTS_CACHE.set(cache._mail_cache_scope(key), {"INBOX": {"unread": 1}})
    observed = []
    monkeypatch.setattr(idle, "_broadcast", lambda event: observed.append(
        cache._COUNTS_CACHE.get(cache._mail_cache_scope(event["account"]))
    ))
    idle._inbox_listener(ACCOUNT, 12)("* 1 FETCH (FLAGS (\\Seen))")
    assert observed == [None]
    assert cache._COUNTS_CACHE.get(cache._mail_cache_scope("other"))


def test_draft_replacement_and_removal_count_one_editable_copy(mailbox, monkeypatch):
    remote = {}
    next_uid = iter(["43", "44"])

    def append(folder, flags, date, content):
        assert "\\Seen" in flags and "\\Draft" in flags
        uid = next(next_uid)
        remote[uid] = email.message_from_bytes(content)["Message-ID"]
        return "OK", [f"[APPENDUID 123 {uid}] Success".encode()]

    def command(name, raw_uid, *args):
        uid = raw_uid.decode()
        if name == "fetch":
            return "OK", [(b"1 (BODY[HEADER.FIELDS (MESSAGE-ID)]", f"Message-ID: {remote[uid]}\r\n\r\n".encode()),
                          f" UID {uid} FLAGS (\\Draft \\Seen))".encode()]
        if name == "expunge":
            remote.pop(uid)
        return "OK", [b"1"]

    mailbox.append.side_effect = append
    mailbox.uid.side_effect = command
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts",
                        lambda _: {"DRAFTS": {"total": len(remote), "unread": 0}})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {
        "messages": [{"id": f"imap_{uid}", "imap_uid": uid, "internet_message_id": mid.strip("<>")}
                     for uid, mid in remote.items()], "total": len(remote),
    })

    def assert_count(expected):
        assert asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == expected
        result = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 50, 0, None, None, False))
        assert result["total"] == len(result["messages"]) == expected
        if expected:
            assert result["messages"][0]["source"] == "vault"

    assert_count(0)
    first = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(account=ACCOUNT, subject="First")))
    assert_count(1)
    updated = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
        account=ACCOUNT, subject="Edited", draft_id=first["draft_id"], imap_uid="900",
    )))
    assert list(remote) == ["44"]
    assert_count(1)
    asyncio.run(compose.delete_draft(updated["draft_id"]))
    assert not remote
    assert_count(0)
    mailbox.expunge.assert_not_called()
    mailbox.append.return_value = None
    mailbox.append.side_effect = lambda *a: ("NO", [])
    local = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(account=ACCOUNT, subject="Local")))
    assert_count(1)
    assert vault.local_draft_count("other@example.test") == 0
    asyncio.run(compose.delete_draft(local["draft_id"]))
    assert_count(0)


def test_draft_cleanup_never_targets_a_reused_uid_or_another_message(mailbox):
    marker = "gnosi-draft-" + "a" * 32 + "@gnosi.invalid"
    mailbox.uid.return_value = "OK", [(b"1 (UID 42 FLAGS (\\Draft)", b"Message-ID: <another@example.test>\r\n")]
    assert not _remove_draft_copy(mailbox, "Drafts", "42", marker)
    assert not _remove_draft_copy(mailbox, "Drafts", "42:*", marker)
    mailbox.capabilities = ()
    assert not _remove_draft_copy(mailbox, "Drafts", "42", marker)
    assert [call.args[0] for call in mailbox.uid.call_args_list] == ["fetch"]
    mailbox.expunge.assert_not_called()


def test_local_drafts_do_not_skip_the_next_provider_page(mailbox, monkeypatch):
    mailbox.capabilities = ()
    saved = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(account=ACCOUNT, subject="Local")))
    mailbox.append.assert_not_called()

    def provider(*args, offset, limit, **kwargs):
        return {"messages": [{"id": str(i)} for i in range(3)][offset:offset + limit], "total": 3}

    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", provider)
    first = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 2, 0, None, None, False))
    second = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 2, len(first["messages"]), None, None, False))
    assert first["total"] == second["total"] == 4
    assert [row["id"] for row in first["messages"] + second["messages"]] == [saved["draft_id"], "0", "1", "2"]


def test_alias_stays_on_parent_and_local_copy_survives_unavailable_folder(mailbox, monkeypatch):
    sender = "alias@example.test"
    monkeypatch.setattr(integration_manager, "get_mail_account",
                        lambda address, **kw: {"email": ACCOUNT} if address == ACCOUNT else None)
    monkeypatch.setattr(integration_manager, "get_account_by_alias",
                        lambda address: {"email": ACCOUNT} if address == sender else None)
    monkeypatch.setattr(imap_sync_service, "_find_server_folder", lambda *args: None)
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts", lambda _: {"INBOX": {"total": 3, "unread": 1}})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {
        "messages": [], "total": 0, "error": "No Drafts folder",
    })
    saved = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(account=sender, subject="Local")))
    assert asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == 1
    assert vault.local_draft_count(sender) == 0
    result = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 50, 0, None, None, False))
    assert result["total"] == 1 and result["error"]
    assert result["messages"][0]["id"] == saved["draft_id"]
    assert result["messages"][0]["sender"] == sender
    assert result["messages"][0]["account"] == ACCOUNT
    updated = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
        account=ACCOUNT, draft_id=saved["draft_id"], subject="Reopened",
    )))
    assert updated["draft_id"] == saved["draft_id"]
    assert vault.local_draft_count(ACCOUNT) == 1


def test_background_counts_never_repair_malformed_drafts_and_keep_legacy_work(mailbox, tmp_path, monkeypatch):
    bad = tmp_path / "draft_broken.md"
    content = "---\ntype: Draft\naccount: other@example.test\ntitle: [broken\n---\n\ncontent"
    bad.write_text(content)
    (tmp_path / "draft_scalar.md").write_text("---\nscalar\n---\n\nbody")
    (tmp_path / "draft_legacy.md").write_text(
        f"---\nid: draft_legacy\ntype: Draft\naccount: {ACCOUNT}\nimap_uid: 42\n---\n\nLegacy"
    )
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts", lambda _: {"DRAFTS": {"total": 0, "unread": 0}})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {"messages": [], "total": 0})
    counts = asyncio.run(messages.get_mail_counts(ACCOUNT))
    assert counts["DRAFTS"]["total"] == 1
    result = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 50, 0, None, None, False))
    assert result["messages"][0]["body_text"] == "Legacy"
    assert bad.read_text() == content
    asyncio.run(compose.delete_draft("draft_legacy"))
    mailbox.uid.assert_not_called()


@pytest.mark.parametrize("reply", [[br"1 (UID 4 FLAGS (\Seen))"], [b"1 (UID 3 FLAGS ())"], [None]])
def test_read_requires_matching_uid_and_seen(mailbox, reply):
    mailbox.uid.return_value = "OK", reply
    assert not imap_sync_service.mark_read(ACCOUNT, "imap_3", True, imap_folder="INBOX")


def test_read_in_one_account_preserves_another_inflight_count(mailbox, monkeypatch):
    async def workflow():
        started = asyncio.Event()
        release = asyncio.Event()

        async def counts(email):
            started.set()
            await release.wait()
            return {"INBOX": {"unread": 7, "total": 9}}

        monkeypatch.setattr(messages, "_load_mail_counts", counts)
        task = asyncio.create_task(messages.get_mail_counts("other@example.test"))
        await started.wait()
        mailbox.uid.return_value = "OK", [br"1 (UID 3 FLAGS (\Seen))"]
        await compose.mark_as_read("imap_3", ACCOUNT, "INBOX")
        release.set()
        assert (await task)["INBOX"]["unread"] == 7

    asyncio.run(workflow())


@pytest.mark.parametrize("missing_uid", [True, False])
def test_uncertain_draft_sync_does_not_repeat_uploads_or_double_count(mailbox, monkeypatch, missing_uid):
    remote = {}

    def append(folder, flags, date, content):
        uid = str(len(remote) + 1)
        remote[uid] = email.message_from_bytes(content)["Message-ID"]
        return "OK", [b"OK" if missing_uid else f"[APPENDUID 123 {uid}] Success".encode()]

    def command(name, raw_uid, *args):
        if name == "fetch":
            uid = raw_uid.decode()
            return "OK", [(f"1 (UID {uid} FLAGS (\\Draft)".encode(), f"Message-ID: {remote[uid]}\r\n\r\n".encode())]
        return "NO", [None]

    mailbox.append.side_effect = append
    mailbox.uid.side_effect = command
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts",
                        lambda _: {"DRAFTS": {"total": len(remote), "unread": 0}})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {
        "messages": [{"id": f"imap_{uid}", "imap_uid": uid, "internet_message_id": mid.strip("<>")}
                     for uid, mid in remote.items()], "total": len(remote),
    })
    draft_id = None
    for subject in ("First", "Second", "Third"):
        result = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
            account=ACCOUNT, draft_id=draft_id, subject=subject,
        )))
        draft_id = result["draft_id"]
        if missing_uid or subject != "First":
            assert result["imap_uid"] is None
        assert asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == len(remote)
        page = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 50, 0, None, None, False))
        assert len(page["messages"]) == page["total"] == len(remote)
        assert [row["subject"] for row in page["messages"] if row["id"] == draft_id] == [subject]
    assert len(remote) == (1 if missing_uid else 2)
    mailbox.expunge.assert_not_called()


def test_editing_only_subject_case_keeps_the_same_draft_file_and_body(mailbox, tmp_path, monkeypatch):
    mailbox.append.return_value = "NO", [None]
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts", lambda _: {"DRAFTS": {"total": 0, "unread": 0}})
    first = asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
        account=ACCOUNT, subject="sample", body="First",
    )))
    path, = tmp_path.glob("draft_*.md")
    asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
        account=ACCOUNT, draft_id=first["draft_id"], subject="Sample", body="Second",
    )))
    assert list(tmp_path.glob("draft_*.md")) == [path]
    assert asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == 1
    row, = vault._load_vault_drafts(ACCOUNT)
    assert (row["subject"], row["body_text"].strip()) == ("Sample", "Second")


@pytest.mark.parametrize("provider_uid", ["42", "208"])
def test_unverified_legacy_uid_cannot_hide_local_work_among_server_rows(mailbox, tmp_path, monkeypatch, provider_uid):
    (tmp_path / "draft_legacy_first.md").write_text(
        f"---\nid: draft_legacy\ntype: Draft\naccount: {ACCOUNT}\nimap_uid: 42\n---\n\nLegacy"
    )
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts", lambda _: {"DRAFTS": {"total": 1, "unread": 0}})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {
        "messages": [{"id": f"imap_{provider_uid}", "imap_uid": provider_uid, "subject": "Other"}], "total": 1,
    })
    for body in ("Legacy", "Edited"):
        if body == "Edited":
            asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
                account=ACCOUNT, draft_id="draft_legacy", subject="First", body=body,
            )))
        result = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 50, 0, None, None, False))
        assert result["total"] == asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == 2
        editable, other = result["messages"]
        assert editable["source"] == "vault" and editable["body_text"].strip() == body
        assert other["subject"] == "Other"
    mailbox.append.assert_not_called()
    mailbox.uid.assert_not_called()


def test_partial_draft_cleanup_refreshes_listing_and_counts_on_failure(mailbox, tmp_path, monkeypatch):
    marker = "gnosi-draft-" + "c" * 32 + "@gnosi.invalid"
    previous = "gnosi-draft-" + "b" * 32 + "@gnosi.invalid"
    local = tmp_path / "draft_unfinished.md"
    local.write_text(
        f"---\nid: draft_unfinished\ntype: Draft\naccount: {ACCOUNT}\nimap_uid: 2\ndraft_message_id: {marker}\n"
        f"draft_pending_cleanup:\n  imap_uid: 1\n  draft_message_id: {previous}\n---\n\nKeep this"
    )
    remote = {"1": previous, "2": marker}

    def retire(account, uid, message_id):
        assert account == ACCOUNT and remote[uid] == message_id
        if uid == "2":
            return False
        del remote[uid]
        return True

    monkeypatch.setattr(imap_sync_service, "remove_draft_copy", retire)
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts",
                        lambda _: {"DRAFTS": {"total": len(remote), "unread": 0}})
    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", lambda *a, **k: {
        "messages": [{"id": f"imap_{uid}", "imap_uid": uid, "internet_message_id": mid}
                     for uid, mid in remote.items()], "total": len(remote),
    })

    def assert_count(expected):
        page = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 50, 0, None, None, False))
        assert page["total"] == len(page["messages"]) == expected
        assert asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == expected

    assert_count(2)
    with pytest.raises(HTTPException) as error:
        asyncio.run(compose.delete_draft("draft_unfinished"))
    assert error.value.status_code == 503
    assert "Keep this" in local.read_text()
    assert_count(1)


@pytest.mark.parametrize("mirror", ["gone", "present", "reused", "different_uid"])
def test_failed_edit_stays_visible_once_across_provider_pages(mailbox, monkeypatch, mirror):
    mailbox.append.side_effect = [("OK", [b"[APPENDUID 123 42] Success"]), ("NO", [None])]

    def save(subject, draft_id=None):
        return asyncio.run(compose.save_draft(compose.mail_schemas.MailDraftSaveRequest(
            account=ACCOUNT, draft_id=draft_id, subject=subject, body=subject,
        )))

    first = save("Original")
    marker = vault._load_vault_drafts(ACCOUNT)[0]["internet_message_id"]
    assert save("Latest local work", first["draft_id"])["imap_uid"] is None
    remote = [{"id": "imap_98", "imap_uid": "98", "subject": "Independent"}]
    if mirror != "gone":
        uid = "99" if mirror == "different_uid" else "42"
        remote.append({"id": f"imap_{uid}", "imap_uid": uid, "subject": "Original",
                       "internet_message_id": "unrelated" if mirror == "reused" else marker})

    def listing(*args, offset, limit, search=None, **kwargs):
        rows = [r for r in remote if not search or search in r["subject"]]
        return {"messages": rows[offset:offset + limit], "total": len(rows)}

    monkeypatch.setattr(hybrid_mail_service, "imap_list_messages", listing)
    monkeypatch.setattr(hybrid_mail_service, "imap_get_counts",
                        lambda _: {"DRAFTS": {"total": len(remote), "unread": 0}})
    expected = len(remote) + int(mirror != "present")
    assert asyncio.run(messages.get_mail_counts(ACCOUNT))["DRAFTS"]["total"] == expected
    rows = []
    for _ in remote:
        page = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 1, len(rows), None, None, True))
        assert page["total"] == expected
        rows.extend(page["messages"])
    assert len(rows) == expected
    assert [r["subject"] for r in rows if r["id"] == first["draft_id"]] == ["Latest local work"]
    assert sum(r["id"] == "imap_98" for r in rows) == 1
    filtered = asyncio.run(messages.get_messages(ACCOUNT, "DRAFTS", None, 5, 0, None, "Latest", True))
    assert [r["id"] for r in filtered["messages"]] == [first["draft_id"]]
    mailbox.expunge.assert_not_called()

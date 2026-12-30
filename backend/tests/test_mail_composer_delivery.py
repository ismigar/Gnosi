"""A reply and a reopened draft must address the same mailbox."""

import asyncio
import smtplib
from email import policy
from email.parser import BytesParser
from unittest.mock import Mock

import pytest
from fastapi import HTTPException

from backend.api import mail_routes as _mail_routes  # noqa: F401
from backend.domains.mail.routes import compose
from backend.domains.mail.services import submission
from backend.domains.mail.sync import smtp
from backend.services import hybrid_mail_service
from backend.services.integration_manager import integration_manager


@pytest.fixture
def delivery(monkeypatch):
    sender = "writer@example.test"
    account = {"email": sender, "provider": "manual", "smtp_host": "mail.invalid"}
    monkeypatch.setattr(integration_manager, "get_mail_account", lambda *a, **k: account)
    monkeypatch.setattr(integration_manager, "resolve_imap_defaults", lambda acc: acc)
    monkeypatch.setattr(submission, "_account_key", lambda email: ("test", email))
    monkeypatch.setattr(compose, "_invalidate_mail_cache", Mock())
    monkeypatch.setattr(compose, "send_reply", Mock(return_value=False))
    server = Mock()
    server.sendmail.return_value = {}
    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *a, **k: server)
    return sender, server


def test_reopened_draft_has_one_envelope_address_per_mailbox(delivery):
    sender, server = delivery
    result = asyncio.run(compose.send_mail(
        email=sender, to="García Riu, Èlia <elia@example.test>, two@example.test",
        cc='"Lau, Jan" <jan@example.test>', bcc="Cañé, Núria <nuria@example.test>",
        subject="Re: Plans", body="<p>Hola</p>", attachments=[], from_email=None, from_name=None,
    ))
    assert result == {"status": "success"}
    server.sendmail.assert_called_once()
    _, addresses, raw = server.sendmail.call_args.args
    assert addresses == ["elia@example.test", "two@example.test", "jan@example.test", "nuria@example.test"]
    parsed = BytesParser(policy=policy.default).parsebytes(raw)
    assert parsed["To"].addresses[0].display_name == "García Riu, Èlia"
    assert parsed["Cc"].addresses[0].display_name == "Lau, Jan"
    assert not parsed["Bcc"] and b"nuria@" not in raw


def test_imap_reply_uses_the_selected_mailbox_and_internet_message_id(delivery, monkeypatch):
    sender, server = delivery
    original = Mock(return_value={
        "internet_message_id": "original@example.test", "subject": "RE: Plans",
        "sender": "García Riu, Èlia <elia@example.test>",
    })
    monkeypatch.setattr(hybrid_mail_service, "imap_get_message", original)
    result = asyncio.run(compose.reply_message(
        "imap_123", sender, "Archive", "<p>Reply</p>", "García Riu, Èlia <elia@example.test>",
        None, None, [],
    ))
    original.assert_called_once_with(sender, "123", "Archive")
    assert result == {"status": "success"}
    compose.send_reply.assert_not_called()
    server.sendmail.assert_called_once()
    _, addresses, raw = server.sendmail.call_args.args
    assert addresses == ["elia@example.test"]
    parsed = BytesParser(policy=policy.default).parsebytes(raw)
    assert parsed["Subject"] == "RE: Plans"
    assert parsed["In-Reply-To"] == parsed["References"] == "<original@example.test>"


@pytest.mark.parametrize("recipient", [
    "Bad, Èlia <one@example.test>, <", "lost address", "one@example.test, broken", "good@example.test\r\nBcc: other@example.test",
])
def test_bad_address_cannot_cause_partial_submission(delivery, recipient):
    sender, server = delivery
    assert not smtp.imap_smtp_send(
        {"email": sender, "smtp_host": "mail.invalid"}, recipient, "Hi", "Hello",
    )
    server.sendmail.assert_not_called()

def test_partial_acceptance_is_not_success_and_never_automatically_retried(delivery):
    sender, server = delivery
    server.sendmail.return_value = {"second@example.test": (550, b"Unavailable")}
    with pytest.raises(HTTPException) as failure:
        asyncio.run(compose.send_mail(
            email=sender, to="First <first@example.test>, second@example.test",
            cc="first@example.test", bcc=None,
            subject="Plans", body="<p>Hi</p>", attachments=[], from_email=None, from_name=None,
        ))
    assert failure.value.detail == {"code": "mail_delivery_partial"}
    server.sendmail.assert_called_once()
    assert server.sendmail.call_args.args[1] == ["first@example.test", "second@example.test"]


def test_imap_lookup_failure_is_known_to_precede_submission(delivery, monkeypatch):
    sender, server = delivery
    original = Mock(side_effect=RuntimeError("Mail content connection is temporarily unavailable"))
    monkeypatch.setattr(hybrid_mail_service, "imap_get_message", original)
    with pytest.raises(HTTPException) as failure:
        asyncio.run(compose.reply_message(
            "imap_123", sender, "Archive", "<p>Reply</p>", "Riera, Júlia <julia@example.test>",
            None, None, [],
        ))
    original.assert_called_once_with(sender, "123", "Archive")
    compose.send_reply.assert_not_called()
    server.sendmail.assert_not_called()
    assert failure.value.status_code == 503
    assert failure.value.detail == {"code": "mail_original_unavailable"}


@pytest.mark.parametrize("outcome", ["found", "delayed", "missing", "offline", "rejected"])
def test_verify_gmail_smtp_copy_once_per_submission(delivery, monkeypatch, outcome):
    from contextlib import nullcontext
    from backend.services.imap_mail_sync_service import imap_sync_service

    sender, server = delivery
    integration_manager.get_mail_account(sender)["smtp_host"] = "smtp.gmail.com"
    imap = Mock()
    monkeypatch.setattr(imap_sync_service, "_connect", lambda address: nullcontext(
        imap if address == sender and outcome != "offline" else None
    ))
    imap.list.return_value = ("OK", [
        rb'(\HasNoChildren) "/" "Clients/Sent"',
        rb'(\Noselect \Sent) "/" "Unavailable"',
        rb'(\HasNoChildren \Sent) "/" "[Gmail]/Correu enviat"',
    ])
    imap.select.return_value = ("OK", [b"31"])
    if outcome == "rejected":
        server.sendmail.side_effect = smtplib.SMTPDataError(550, b"rejected")

    def search(command, charset, criterion, header, value):
        raw = server.sendmail.call_args.args[2]
        mid = BytesParser(policy=policy.default).parsebytes(raw)["Message-ID"]
        assert mid and str(mid) == value.strip('"')
        assert (command.lower(), charset, criterion.lower(), header.lower()) == (
            "search", None, "header", "message-id"
        )
        if outcome == "missing" or (outcome == "delayed" and imap.uid.call_count == 1):
            return "OK", [b""]
        return "OK", [b"402"]

    imap.uid.side_effect = search
    operation = compose.send_mail(
        email=sender, to="recipient@example.test", subject="Same subject", body="Hi",
        attachments=[], cc=None, bcc=None, from_email=None, from_name=None,
    )
    if outcome in ("found", "delayed"):
        assert asyncio.run(operation) == {"status": "success"}
        imap.select.assert_called_once_with('"[Gmail]/Correu enviat"', readonly=True)
        assert imap.uid.call_count == (2 if outcome == "delayed" else 1)
    else:
        with pytest.raises(HTTPException) as exc:
            asyncio.run(operation)
        if outcome == "rejected":
            assert exc.value.status_code == 500
            imap.uid.assert_not_called()
        else:
            assert exc.value.detail == {"code": "mail_delivery_unknown"}
    server.sendmail.assert_called_once()


def test_reaction_reply_has_one_recipient_and_interoperable_parts(delivery, monkeypatch):
    import json

    sender, server = delivery
    original = Mock(return_value={
        "internet_message_id": "original@example.test", "subject": "Plans",
        "sender": "Recipient <recipient@example.test>",
    })
    monkeypatch.setattr(hybrid_mail_service, "imap_get_message", original)
    result = asyncio.run(compose.reply_message(
        "imap_123", sender, "Archive", '<span data-gnosi-reaction="1">🎉</span>',
        "recipient@example.test", None, None, [],
    ))
    assert result == {"status": "success"}
    original.assert_called_once_with(sender, "123", "Archive")
    server.sendmail.assert_called_once()
    _, addresses, raw = server.sendmail.call_args.args
    assert addresses == ["recipient@example.test"]
    parsed = BytesParser(policy=policy.default).parsebytes(raw)
    assert parsed.get_all("In-Reply-To") == ["<original@example.test>"]
    assert parsed["References"] == "<original@example.test>"
    assert parsed["Subject"] == "Re: Plans"
    assert not parsed["Cc"] and not parsed["Bcc"]
    assert parsed.get_content_type() == "multipart/alternative"
    plain, metadata, html = parsed.iter_parts()
    assert plain["Content-Disposition"] == "reaction"
    assert plain.get_content_type() == "text/plain"
    assert plain.get_content_charset() == "utf-8"
    assert plain.get_content() == "🎉\r\n"
    assert metadata.get_content_type() == "text/vnd.google.email-reaction+json"
    assert json.loads(metadata.get_content()) == {"version": 1, "emoji": "🎉"}
    assert html.get_content_type() == "text/html" and "🎉" in html.get_content()


def test_ordinary_reply_with_quoted_reaction_is_not_a_reaction(delivery):
    sender, server = delivery
    body = '<p>Thanks</p><blockquote><span data-gnosi-reaction="1">❤️</span></blockquote>'
    assert smtp.imap_smtp_send(
        {"email": sender, "smtp_host": "mail.invalid"}, "recipient@example.test",
        "Re: Plans", body, in_reply_to="original@example.test",
    )
    parsed = BytesParser(policy=policy.default).parsebytes(server.sendmail.call_args.args[-1])
    assert parsed.get_content_type() == "text/html"
    assert parsed.get_content() == body


def test_reaction_in_gmail_targets_selected_message_not_last(monkeypatch):
    import base64

    from backend.services import google_mail_service as gmail

    service = Mock()
    messages = service.users.return_value.messages.return_value
    messages.get.return_value.execute.return_value = {
        "threadId": "thread", "payload": {"headers": [
            {"name": "Message-ID", "value": "<chosen@example.test>"},
            {"name": "Subject", "value": "Plans"},
        ]},
    }
    monkeypatch.setattr(gmail, "get_gmail_service", lambda _: service)
    monkeypatch.setattr(gmail, "confirm_gmail_api", Mock())
    assert gmail.send_reply("me@example.test", "chosen", '<span data-gnosi-reaction="1">❤️</span>',
                            to_recipients="sender@example.test")
    assert messages.get.call_args.kwargs["id"] == "chosen"
    service.users.return_value.threads.assert_not_called()
    messages.send.assert_called_once()
    request = messages.send.call_args.kwargs["body"]
    assert request["threadId"] == "thread"
    wire = BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(request["raw"]))
    assert wire["In-Reply-To"] == "<chosen@example.test>"
    assert wire["To"] == "sender@example.test"
    assert list(wire.iter_parts())[0].get_content().strip() == "❤️"


def test_graph_reaction_never_substitutes_another_recipient(monkeypatch):
    from backend.services import microsoft_mail_service as graph

    sender = {"emailAddress": {"address": "sender@example.test"}}
    original = {"from": sender, "replyTo": [{"emailAddress": {"address": "other@example.test"}}]}
    post = Mock(return_value=True)
    monkeypatch.setattr(graph, "_authed_get", Mock(return_value=original))
    monkeypatch.setattr(graph, "_authed_post", post)
    args = ("me@example.test", "chosen", '<span data-gnosi-reaction="1">👍</span>', "sender@example.test")
    assert not graph.microsoft_reply_message(*args)
    post.assert_not_called()
    original["replyTo"] = []
    assert graph.microsoft_reply_message(*args)
    post.assert_called_once_with("me@example.test", "/me/messages/chosen/reply", {"comment": "👍"})


@pytest.mark.parametrize("parent", [None, "invalid", "bad@example.test\r\nCc: leak@example.test"])
def test_reaction_without_a_usable_parent_falls_back_to_readable_emoji(parent):
    from backend.domains.mail.services.reactions import reaction_message

    parsed = BytesParser(policy=policy.default).parsebytes(reaction_message("😮", parent).as_bytes())
    assert parsed.get_content_type() == "text/plain"
    assert parsed.get_content() == "😮"
    assert not parsed["In-Reply-To"] and not parsed["Cc"]

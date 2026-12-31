"""MERGE policy on contacts pull (remote → Gnosi).

Regression of the silent data-loss bug in
`ContactsSyncEngine.sync_remote_to_gnosi`: when the remote contact does NOT carry a
field (e.g. the vCard has no TEL, or the Google person has no phoneNumbers), both
parsers return it as an empty string "" (key PRESENT), not absent. The old
code did `updated_data["phone"] = parsed.get("phone")` → it clobbered the local
phone to "" on every sync, losing data entered by the user.

The sync is BIDIRECTIONAL (see docs/dev_memory/directives/contacts-sync.md): an
empty/absent remote field must NEVER overwrite the local value. The fix uses
`parsed.get(k) or existing.X`, parser-agnostic (Google and CardDAV).

Real integration test: in-memory SQLite + real ContactsService + the REAL
providers (authentic parse_to_internal); only the list_contacts network call is mocked.
"""

from __future__ import annotations

from datetime import datetime, timezone
import os
import tempfile

# The backend does mkdir on the data directory at import time; it must be pointed at scratch
# BEFORE importing anything from `backend.*` (without this, the import crashes trying /app).
os.environ.setdefault("GNOSI_DATA_DIR", tempfile.mkdtemp(prefix="gnosi-test-contacts-"))

import pytest  # noqa: E402
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from backend.data.management_db import Base  # noqa: E402

# Import the models so the mappers (relationship("Workspace")) get configured.
import backend.models.contact  # noqa: E402,F401
import backend.models.management  # noqa: E402,F401  (Workspace)
from backend.services.contacts_service import ContactsService  # noqa: E402
from backend.services.contacts_sync_engine import ContactsSyncEngine  # noqa: E402

WS = "ws-test"
LOCAL_PHONE = "+34 600 111 222"
LOCAL_COMPANY = "ACME"
LOCAL_NOTES = "nota local de l'usuari"
LOCAL_PHOTO = "/vault/Assets/joan.png"


@pytest.fixture()
def db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _seed_local(db, **overrides):
    """Create a local contact with all fields filled in by the user."""
    svc = ContactsService(db, WS)
    data = {
        "name": "Joan Prova",
        "email": "joan@x.example",
        "phone": LOCAL_PHONE,
        "company": LOCAL_COMPANY,
        "job_title": "CTO",
        "address": "Carrer Gran 1",
        "notes": LOCAL_NOTES,
        "photo_url": LOCAL_PHOTO,
        "source": "local",
    }
    data.update(overrides)
    return svc.create_contact(data)


def test_recent_contact_preview_limits_inside_the_workspace_and_preserves_default_order(db):
    first = _seed_local(db, name="Alpha")
    last = _seed_local(db, name="Zulu")
    other = ContactsService(db, "another-workspace").create_contact(
        {"name": "Other", "email": "other@example.test"}
    )
    first.updated_at = datetime(2025, 1, 1, tzinfo=timezone.utc)
    last.updated_at = datetime(2025, 1, 2, tzinfo=timezone.utc)
    other.updated_at = datetime(2025, 1, 3, tzinfo=timezone.utc)
    db.commit()
    service = ContactsService(db, WS)
    assert [row.name for row in service.list_contacts(limit=1, sort="updated")] == ["Zulu"]
    assert [row.name for row in service.list_contacts()] == ["Alpha", "Zulu"]


def _engine_with_fake_remote(db, integration, remote_people):
    """Real ContactsSyncEngine with the network mocked (REAL parse_to_internal)."""
    engine = ContactsSyncEngine(db, WS, integration)
    engine.provider.list_contacts = lambda: list(remote_people)
    return engine


# --- Fixtures for "poor" remote data (without the optional fields) -----------

GOOGLE_INTEGRATION = {"provider": "google", "email": "joan@x.example"}
CARDDAV_INTEGRATION = {
    "provider": "carddav",
    "email": "joan@x.example",
    "url": "https://dav.example",
    "token": "tok",
}

# Google person with ONLY name and email (no phoneNumbers/organizations/biographies).
GOOGLE_PERSON_BARE = {
    "resourceName": "people/c1",
    "names": [{"displayName": "Joan Prova"}],
    "emailAddresses": [{"value": "joan@x.example"}],
    "metadata": {"sources": [{"type": "CONTACT", "updateTime": "2026-07-05T10:00:00Z"}]},
}

# Minimal vCard: FN + EMAIL, no TEL/ORG/NOTE/ADR (and the parser doesn't include photo_url).
CARDDAV_PERSON_BARE = {
    "href": "/c/1.vcf",
    "etag": "e1",
    "vcard": "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:c1\r\nFN:Joan Prova\r\nEMAIL:joan@x.example\r\nEND:VCARD",
}


@pytest.mark.parametrize(
    "integration,remote",
    [
        pytest.param(GOOGLE_INTEGRATION, GOOGLE_PERSON_BARE, id="google"),
        pytest.param(CARDDAV_INTEGRATION, CARDDAV_PERSON_BARE, id="carddav"),
    ],
)
def test_pull_preserves_local_when_remote_field_empty(db, integration, remote):
    """The core bug: remote without phone/company/notes must NOT wipe out the local data."""
    local = _seed_local(db)

    res = _engine_with_fake_remote(db, integration, [remote]).sync_remote_to_gnosi()
    db.refresh(local)

    assert res["errors"] == []
    assert res["updated"] == 1
    # Fields that the remote does NOT provide → what the user entered is preserved.
    assert local.phone == LOCAL_PHONE
    assert local.company == LOCAL_COMPANY
    assert local.job_title == "CTO"
    assert local.address == "Carrer Gran 1"
    assert local.notes == LOCAL_NOTES
    assert local.photo_url == LOCAL_PHOTO


def test_carddav_pull_preserves_local_even_with_absent_photo_url_key(db):
    """CardDAV doesn't even include the photo_url key (None, not ""): it's preserved too."""
    local = _seed_local(db)
    parsed = ContactsSyncEngine(db, WS, CARDDAV_INTEGRATION).provider.parse_to_internal(
        CARDDAV_PERSON_BARE
    )
    # We guarantee the test's premise: the key is truly ABSENT in the CardDAV parser.
    assert "photo_url" not in parsed

    _engine_with_fake_remote(db, CARDDAV_INTEGRATION, [CARDDAV_PERSON_BARE]).sync_remote_to_gnosi()
    db.refresh(local)
    assert local.photo_url == LOCAL_PHOTO


@pytest.mark.parametrize(
    "integration,remote",
    [
        pytest.param(
            GOOGLE_INTEGRATION,
            {
                **GOOGLE_PERSON_BARE,
                "phoneNumbers": [{"value": "+34 700 000 000"}],
                "organizations": [{"name": "NouCorp", "title": "CEO"}],
            },
            id="google",
        ),
        pytest.param(
            CARDDAV_INTEGRATION,
            {
                "href": "/c/1.vcf",
                "etag": "e2",
                "vcard": (
                    "BEGIN:VCARD\r\nVERSION:3.0\r\nUID:c1\r\nFN:Joan Prova\r\n"
                    "EMAIL:joan@x.example\r\nTEL;type=CELL:+34 700 000 000\r\n"
                    "ORG:NouCorp\r\nEND:VCARD"
                ),
            },
            id="carddav",
        ),
    ],
)
def test_pull_applies_remote_value_when_present(db, integration, remote):
    """We don't over-preserve: if the remote DOES carry a value, the remote wins (last-write-wins)."""
    local = _seed_local(db)

    _engine_with_fake_remote(db, integration, [remote]).sync_remote_to_gnosi()
    db.refresh(local)

    assert local.phone == "+34 700 000 000"
    assert local.company == "NouCorp"
    # Fields that the remote still doesn't carry are preserved.
    assert local.notes == LOCAL_NOTES


def test_pull_imports_new_contact_when_no_local_match(db):
    """Sanity: the creation path (no local contact) still works."""
    svc = ContactsService(db, WS)
    assert svc.list_contacts() == []

    res = _engine_with_fake_remote(
        db, GOOGLE_INTEGRATION, [GOOGLE_PERSON_BARE]
    ).sync_remote_to_gnosi()

    assert res["errors"] == []
    assert res["imported"] == 1
    created = svc.get_contact_by_google_resource("people/c1")
    assert created is not None
    assert created.name == "Joan Prova"
    assert created.email == "joan@x.example"


def test_repeated_full_sync_distinguishes_accounts_shared_emails_and_deletions(db):
    from unittest.mock import Mock
    from json import loads

    one = {
        **GOOGLE_PERSON_BARE,
        "emailAddresses": [
            {"value": "joan@x.example", "type": "home"},
            {"value": "extra@example.org", "type": "work"},
        ],
        "phoneNumbers": [{"value": "123456789"}, {"value": "234567890"}],
        "addresses": [{"streetAddress": "Main", "city": "York"}, {"streetAddress": "Other"}],
    }
    two = {
        **GOOGLE_PERSON_BARE,
        "resourceName": "people/c2",
        "names": [{"displayName": "Someone Else"}],
    }
    svc = ContactsService(db, WS)
    engines = []
    for account in ("first@example.org", "second@example.org"):
        e = _engine_with_fake_remote(db, {"provider": "google", "email": account}, [one, two])
        e.export_to_vault = Mock(return_value={})
        e.provider.create_contact = Mock()
        e.provider.update_contact = Mock()
        engines.append(e)
    for _ in range(2):
        for e in engines:
            assert not e.sync_full_bidirectional()["remote_to_gnosi"]["errors"]
            e.provider.create_contact.assert_not_called()
            e.provider.update_contact.assert_not_called()
    assert len(svc.list_contacts()) == 4
    first = svc.get_contact_by_google_resource("people/c1")
    assert [len(loads(getattr(first, f))) for f in ("emails", "phones", "addresses")] == [2, 2, 2]
    svc.delete_contact(first.id)
    for e in engines:
        assert not e.sync_full_bidirectional()["remote_to_gnosi"]["errors"]
    assert len(svc.list_contacts()) == 3


def test_pending_edit_retry_only_patches_changed_field(db):
    from unittest.mock import Mock

    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [GOOGLE_PERSON_BARE])
    svc = ContactsService(db, WS)
    e.sync_remote_to_gnosi()
    row = svc.list_contacts()[0]
    svc.update_contact(row.id, {"notes": "new note"})
    e.provider.update_contact = Mock(side_effect=[None, {"resourceName": "people/c1"}])
    assert e.sync_gnosi_to_remote()["errors"]
    assert not e.sync_remote_to_gnosi()["errors"]
    assert e.sync_gnosi_to_remote()["updated"] == 1
    assert row.notes == "new note"
    assert set(e.provider.update_contact.call_args.args[1]) == {"notes", "_before"}
    assert e.sync_gnosi_to_remote()["updated"] == 0


def test_carddav_preserves_grouped_properties_and_concurrent_additions(db, monkeypatch):
    from unittest.mock import Mock
    import requests
    import json
    from backend.services.contact_fields import patch_card

    card = "\r\n".join(
        [
            "BEGIN:VCARD",
            "VERSION:3.0",
            "UID:abc",
            "FN:Jo",
            "item1.EMAIL:a@example.org",
            "item1.X-ABLabel:Friends",
            "EMAIL;TYPE=HOME:b@example.org",
            "TEL:123456789",
            "TEL:987654321",
            "ADR;TYPE=HOME:;;One;City;;;",
            "ADR:;;Two;;;;",
            "URL:https://example.org",
            "PHOTO:opaque",
            "END:VCARD",
        ]
    )
    rid = "/remote.php/dav/addressbooks/users/joan/contacts/abc.vcf"
    e = _engine_with_fake_remote(db, CARDDAV_INTEGRATION, [{"href": rid, "vcard": card}])
    assert e.sync_remote_to_gnosi()["imported"] == 1
    svc = ContactsService(db, WS)
    row = svc.list_contacts()[0]
    assert [len(json.loads(getattr(row, f))) for f in ("emails", "phones", "addresses")] == [
        2,
        2,
        2,
    ]
    assert json.loads(row.emails)[0]["label"] == "Friends"
    svc.update_contact(
        row.id,
        {
            "emails": [
                {"value": "a@example.org", "label": "Friends"},
                {"value": "new@example.org", "label": "work"},
            ]
        },
    )
    newer = card.replace("END:VCARD", "EMAIL:concurrent@example.org\r\nEND:VCARD")
    monkeypatch.setattr(
        requests,
        "get",
        Mock(return_value=Mock(status_code=200, headers={"ETag": '"rev"'}, content=newer.encode())),
    )
    put = Mock(return_value=Mock(status_code=204))
    monkeypatch.setattr(requests, "put", put)
    assert e.sync_gnosi_to_remote()["updated"] == 1
    result = put.call_args.kwargs
    assert result["headers"]["If-Match"] == '"rev"'
    rendered = result["data"].decode()
    for line in newer.splitlines():
        if "b@example.org" not in line:
            assert line in rendered
    assert "new@example.org" in rendered and "b@example.org" not in rendered
    assert "NOTE:review" in patch_card(rendered, {"notes": "review"})


def test_google_preserves_secondary_fields_on_primary_edit(db, monkeypatch):
    from backend.services import google_contacts_service as google
    from unittest.mock import Mock

    person = {
        **GOOGLE_PERSON_BARE,
        "etag": "v1",
        "emailAddresses": [
            {"value": "joan@x.example", "type": "home"},
            {"value": "other@example.org", "type": "work"},
        ],
    }
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [person])
    e.sync_remote_to_gnosi()
    svc = ContactsService(db, WS)
    svc.update_contact(svc.list_contacts()[0].id, {"email": "new@example.org"})
    service = Mock()
    monkeypatch.setattr(google, "get_google_contacts_service", lambda email: (service, None))
    monkeypatch.setattr(google, "get_google_contact_by_resource", lambda *args: person)
    service.people().updateContact.return_value.execute.return_value = person
    assert e.sync_gnosi_to_remote()["updated"] == 1
    kwargs = service.people().updateContact.call_args.kwargs
    assert kwargs["updatePersonFields"] == "emailAddresses"
    assert kwargs["body"]["emailAddresses"] == [
        {"value": "new@example.org", "type": "home"},
        {"value": "other@example.org", "type": "work"},
    ]


def test_card_creation_reuses_relative_identity_and_does_not_repeat_after_failure(db):
    from unittest.mock import Mock

    svc = ContactsService(db, WS)
    row = svc.create_contact(
        {"name": "Joan Prova", "email": "joan@x.example", "source": CARDDAV_INTEGRATION["email"]}
    )
    e = _engine_with_fake_remote(db, CARDDAV_INTEGRATION, [])
    e.provider.create_contact = Mock(side_effect=TimeoutError)
    assert e.sync_gnosi_to_remote()["errors"]
    assert e.sync_gnosi_to_remote()["errors"]
    assert e.provider.create_contact.call_count == 1
    e.provider.list_contacts = lambda: [CARDDAV_PERSON_BARE]
    assert e.sync_remote_to_gnosi()["imported"] == 0
    assert row.google_resource_name == "/c/1.vcf"
    e.provider.list_contacts = lambda: [
        {**CARDDAV_PERSON_BARE, "href": "https://dav.example/c/1.vcf"}
    ]
    assert e.sync_remote_to_gnosi()["imported"] == 0
    assert len(svc.list_contacts()) == 1


@pytest.mark.parametrize("account", [CARDDAV_INTEGRATION, GOOGLE_INTEGRATION])
def test_local_address_does_not_duplicate_on_provider_echo(db, account):
    import json
    from backend.services.contact_fields import google_body

    svc = ContactsService(db, WS)
    row = svc.create_contact(
        {
            "name": "Alex",
            "email": "a@example.org",
            "source": account["email"],
            "addresses": [{"label": "home", "value": "Main"}],
            "address": "Main",
        }
    )
    remote = []
    e = _engine_with_fake_remote(db, account, remote)

    def create(data):
        if account["provider"] == "google":
            rec = {"resourceName": "people/abc", **google_body(data, {})}
        else:
            rec = {"href": "/contacts/a.vcf", "vcard": e.provider._build_vcard(data, "abc")}
        remote.append(rec)
        return rec

    e.provider.create_contact = create
    assert e.sync_gnosi_to_remote()["created"] == 1
    for _ in range(2):
        assert e.sync_remote_to_gnosi()["updated"] == 1
        assert [x["value"] for x in json.loads(row.addresses)] == ["Main"]


def test_legacy_link_and_account_assignment(db):
    linked = _seed_local(db, google_resource_name="people/c1")
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [GOOGLE_PERSON_BARE])
    assert e.sync_remote_to_gnosi()["imported"] == 0
    assert linked.source == GOOGLE_INTEGRATION["email"]
    local = _seed_local(db, name="New", email="new@example.org")
    ContactsService(db, WS).update_contact(local.id, {"source": linked.source})
    assert [(ch.contact_id, ch.operation) for ch in e.changes()] == [(local.id, "create")]


def test_remote_replacement_preserves_only_local_extras(db):
    import json

    local = _seed_local(db, emails=[{"value": "local@example.org", "label": "work"}])
    remote = [GOOGLE_PERSON_BARE]
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, remote)
    assert e.sync_remote_to_gnosi()["updated"] == 1
    remote[0] = {**GOOGLE_PERSON_BARE, "emailAddresses": [{"value": "replaced@example.org"}]}
    assert e.sync_remote_to_gnosi()["updated"] == 1
    assert [v["value"] for v in json.loads(local.emails)] == [
        "replaced@example.org",
        "local@example.org",
    ]


def test_assignment_matches_existing_remote_before_background_create(db):
    from unittest.mock import Mock

    row = _seed_local(db)
    ContactsService(db, WS).update_contact(row.id, {"source": GOOGLE_INTEGRATION["email"]})
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [GOOGLE_PERSON_BARE])
    e.provider.create_contact = Mock()
    assert not e.sync_gnosi_to_remote(row.id)["errors"]
    e.provider.create_contact.assert_not_called()
    assert row.google_resource_name == "people/c1"
    assert len(ContactsService(db, WS).list_contacts()) == 1


@pytest.mark.parametrize("deleted", [True, False])
def test_legacy_resource_rename_or_deletion(db, deleted):
    row = _seed_local(db, google_resource_name="people/c1")
    if deleted:
        ContactsService(db, WS).delete_contact(row.id)
    e = _engine_with_fake_remote(
        db, GOOGLE_INTEGRATION, [{**GOOGLE_PERSON_BARE, "names": [{"displayName": "Renamed"}]}]
    )
    assert e.sync_remote_to_gnosi()["imported"] == 0
    if not deleted:
        assert row.name == "Renamed"


def test_scalar_only_phone_becomes_secondary(db):
    import json

    row = _seed_local(db)
    e = _engine_with_fake_remote(
        db, GOOGLE_INTEGRATION, [{**GOOGLE_PERSON_BARE, "phoneNumbers": [{"value": "789"}]}]
    )
    assert e.sync_remote_to_gnosi()["updated"] == 1
    assert row.phone == "789"
    assert [v["value"] for v in json.loads(row.phones)] == ["789", LOCAL_PHONE]


def test_primary_street_is_not_an_additional_address(db):
    import json

    local = _seed_local(
        db,
        address="Main",
        addresses=[{"streetAddress": "Main", "city": "York", "value": "Main, York"}],
    )
    person = {
        **GOOGLE_PERSON_BARE,
        "addresses": [{"streetAddress": "Main", "city": "York", "formattedValue": "Main, York"}],
    }
    assert (
        _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [person]).sync_remote_to_gnosi()["updated"]
        == 1
    )
    assert [v["value"] for v in json.loads(local.addresses)] == ["Main, York"]


@pytest.mark.parametrize("hidden", [True, False])
def test_preflight_considers_unfiltered_remote_secondary_identifiers(db, hidden):
    from unittest.mock import Mock

    remote = {
        **GOOGLE_PERSON_BARE,
        "emailAddresses": [{"value": "work@example.org"}, {"value": "joan@x.example"}],
    }
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [remote])
    svc = ContactsService(db, WS)
    if hidden:
        e.sync_remote_to_gnosi()
        svc.delete_contact(svc.list_contacts()[0].id)
    row = _seed_local(db)
    svc.update_contact(row.id, {"source": GOOGLE_INTEGRATION["email"]})
    e.provider.create_contact = Mock(return_value={"resourceName": "people/new"})
    e.sync_gnosi_to_remote(row.id)
    e.provider.create_contact.assert_not_called()
    assert len(svc.list_contacts()) == 1
    if not hidden:
        assert row.google_resource_name == "people/c1"


def test_unowned_deletion_does_not_hide_unrelated_account(db):
    svc = ContactsService(db, WS)
    svc.delete_contact(_seed_local(db, google_resource_name="people/c1").id)
    remote = {
        **GOOGLE_PERSON_BARE,
        "names": [{"displayName": "Unrelated"}],
        "emailAddresses": [{"value": "other@example.org"}],
    }
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [remote])
    assert e.sync_remote_to_gnosi()["imported"] == 1


@pytest.mark.parametrize("deleted", [True, False])
def test_unowned_same_name_needs_a_matching_channel(db, deleted):
    svc = ContactsService(db, WS)
    row = _seed_local(db, google_resource_name="people/c1")
    if deleted:
        svc.delete_contact(row.id)
    other = {
        **GOOGLE_PERSON_BARE,
        "emailAddresses": [{"value": "other@example.org"}],
        "phoneNumbers": [{"value": "+34999999999"}],
    }
    e = _engine_with_fake_remote(db, {"provider": "google", "email": "second@example.org"}, [other])
    assert e.sync_remote_to_gnosi()["imported"] == 1
    assert len(svc.list_contacts()) == (1 if deleted else 2)


@pytest.mark.parametrize("create_first", [True, False])
def test_pending_update_reserves_identity_before_any_create(db, create_first):
    from unittest.mock import Mock

    svc = ContactsService(db, WS)
    e = _engine_with_fake_remote(db, GOOGLE_INTEGRATION, [GOOGLE_PERSON_BARE])
    assert e.sync_remote_to_gnosi()["imported"] == 1
    linked = svc.list_contacts()[0]
    row = _seed_local(db, email="new@example.org")
    if create_first:
        svc.update_contact(row.id, {"source": linked.source})
    svc.update_contact(linked.id, {"email": "new@example.org"})
    if not create_first:
        svc.update_contact(row.id, {"source": linked.source})
    e.provider.create_contact = Mock(return_value={"resourceName": "people/new"})
    e.provider.update_contact = Mock(return_value={"resourceName": "people/c1"})
    assert e.sync_gnosi_to_remote()["updated"] == 1
    e.provider.create_contact.assert_not_called()


@pytest.mark.parametrize("deleted", [True, False])
def test_unowned_shared_phone_does_not_transfer_private_notes(db, deleted):
    svc = ContactsService(db, WS)
    row = _seed_local(db, google_resource_name="people/c1")
    if deleted:
        svc.delete_contact(row.id)
    other = {
        **GOOGLE_PERSON_BARE,
        "names": [{"displayName": "Maria Other"}],
        "emailAddresses": [{"value": "other@example.org"}],
        "phoneNumbers": [{"value": LOCAL_PHONE}],
    }
    e = _engine_with_fake_remote(db, {"provider": "google", "email": "second@example.org"}, [other])
    assert e.sync_remote_to_gnosi()["imported"] == 1
    (incoming,) = svc.list_contacts(source="second@example.org")
    assert not incoming.notes


@pytest.mark.parametrize("deleted", [True, False])
@pytest.mark.parametrize("primary", ["other@example.org", "joan@x.example"])
def test_unowned_shared_mailbox_cannot_override_conflicting_identity(db, deleted, primary):
    svc = ContactsService(db, WS)
    row = _seed_local(db, google_resource_name="people/c1", emails=[{"value": "team@example.org"}])
    if deleted:
        svc.delete_contact(row.id)
    other = {
        **GOOGLE_PERSON_BARE,
        "names": [{"displayName": "Maria Other"}],
        "emailAddresses": [{"value": primary}, {"value": "team@example.org"}],
        "phoneNumbers": [{"value": "+34999999999"}],
    }
    e = _engine_with_fake_remote(db, {"provider": "google", "email": "second@example.org"}, [other])
    assert e.sync_remote_to_gnosi()["imported"] == 1
    (incoming,) = svc.list_contacts(source="second@example.org")
    assert not incoming.notes


@pytest.mark.parametrize("deleted", [True, False])
@pytest.mark.parametrize("account", [GOOGLE_INTEGRATION, CARDDAV_INTEGRATION])
def test_legacy_isolation_is_independent_of_channel_order(db, account, deleted):
    svc = ContactsService(db, WS)
    rid = "people/c1" if account is GOOGLE_INTEGRATION else "/c/1.vcf"
    row = _seed_local(db, google_resource_name=rid)
    if deleted:
        svc.delete_contact(row.id)
    if account is GOOGLE_INTEGRATION:
        remote = {
            "resourceName": rid,
            "names": [{"displayName": "Maria Other"}],
            "emailAddresses": [
                {"value": "joan@x.example"},
                {"metadata": {"primary": True}, "value": "maria@example.org"},
            ],
            "phoneNumbers": [
                {"value": LOCAL_PHONE},
                {"metadata": {"primary": True}, "value": "+34999999999"},
            ],
        }
    else:
        card = "\r\n".join(
            [
                "BEGIN:VCARD",
                "VERSION:3.0",
                "UID:abc",
                "FN:Maria Other",
                "EMAIL:joan@x.example",
                "EMAIL;TYPE=PREF:maria@example.org",
                "TEL:" + LOCAL_PHONE,
                "TEL;TYPE=PREF:+34999999999",
                "END:VCARD",
            ]
        )
        remote = {"href": rid, "vcard": card}
    e = _engine_with_fake_remote(db, account, [remote])
    assert e.sync_remote_to_gnosi()["imported"] == 1
    (incoming,) = svc.list_contacts(source=account["email"])
    assert not incoming.notes

import json
import logging
import threading
from urllib.parse import urljoin, urlsplit
import re
from abc import ABC, abstractmethod
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, cast

import yaml
from sqlalchemy.orm import Session

from backend.config.paths_config import get_paths
from backend.models.contact import ContactSource, Contact, ContactChange
from backend.services.contact_fields import (
    MULTI,
    SCALARS,
    merge_inbound,
    entries,
    RemoteInventory,
    legacy_match,
    delta,
    snapshot,
    google_fields,
    dav_fields,
    patch_card,
    unescape as _vcard_unescape,
    escape as _vcard_escape,
)
from backend.services.integration_manager import integration_manager
from backend.utils.safe_io import guard_windows_reserved, safe_write_text

from backend.services.contacts_service import ContactsService
from backend.services.google_contacts_service import (
    create_google_contact,
    delete_google_contact,
    list_google_contacts,
    parse_google_contact_to_dict,
    update_google_contact,
)

log = logging.getLogger(__name__)
sync_lock = threading.RLock()


def saved_account(email: str, provider: str | None = None) -> dict[str, Any]:
    matches = [
        a
        for a in integration_manager.get_raw("contacts") or []
        if a.get("email") == email and (not provider or provider == a.get("provider"))
    ]
    if len(matches) != 1:
        return {}
    # Use the saved endpoint and its own secret as a pair.
    return {k: matches[0].get(k) for k in ("email", "provider", "url", "token", "username")}


class BaseContactsProvider(ABC):
    @abstractmethod
    def list_contacts(self) -> list[dict[str, Any]]: ...

    @abstractmethod
    def create_contact(self, contact_data: dict[str, Any]) -> dict[str, Any] | None: ...

    @abstractmethod
    def update_contact(
        self, remote_id: str, contact_data: dict[str, Any]
    ) -> dict[str, Any] | None: ...

    @abstractmethod
    def delete_contact(self, remote_id: str) -> bool: ...

    @abstractmethod
    def parse_to_internal(self, remote_contact: dict[str, Any]) -> dict[str, Any]: ...


class GoogleContactsProvider(BaseContactsProvider):
    def __init__(self, email: str):
        self.email = email

    def list_contacts(self) -> list[dict[str, Any]]:
        return list_google_contacts(self.email)

    def create_contact(self, contact_data: dict[str, Any]) -> dict[str, Any] | None:
        return cast(dict[str, Any] | None, create_google_contact(self.email, contact_data))

    def update_contact(self, remote_id: str, contact_data: dict[str, Any]) -> dict[str, Any] | None:
        return cast(
            dict[str, Any] | None,
            update_google_contact(self.email, remote_id, contact_data),
        )

    def delete_contact(self, remote_id: str) -> bool:
        return delete_google_contact(self.email, remote_id)

    def parse_to_internal(self, remote_contact: dict[str, Any]) -> dict[str, Any]:
        parsed = parse_google_contact_to_dict(remote_contact)
        parsed.update(google_fields(remote_contact))
        parsed["remote_id"] = parsed.get("resource_name")
        return parsed


class CardDAVContactsProvider(BaseContactsProvider):
    """CardDAV provider for Nextcloud, iCloud, and other CardDAV servers."""

    def __init__(self, url: str, token: str, email: str):
        self.email = email
        self.token = token
        # Derive username from email (part before @)
        self.username = email.split("@")[0] if email else ""
        # Build the full CardDAV URL
        self.base_url = self._build_carddav_url(url)
        log.info(f"CardDAV provider initialized: {self.base_url} (user: {self.username})")

    def _build_carddav_url(self, url: str) -> str:
        """Build the full CardDAV addressbook URL from the host."""
        url = url.strip().rstrip("/")
        # If it's already a full path, use it
        if "/remote.php/dav" in url or "/dav/" in url:
            if not url.startswith("http"):
                url = f"https://{url}"
            return url.rstrip("/") + "/"
        # Otherwise, build the Nextcloud standard path
        if not url.startswith("http"):
            url = f"https://{url}"
        return f"{url}/remote.php/dav/addressbooks/users/{self.username}/contacts/"

    def _get_auth(self) -> tuple[str, str]:
        """Returns the auth tuple for requests."""
        return (self.username, self.token)

    def list_contacts(self) -> list[dict[str, Any]]:
        """Fetch all contacts from the CardDAV server via REPORT."""
        import requests
        import xml.etree.ElementTree as ET

        body = (
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<card:addressbook-query xmlns:d="DAV:" xmlns:card="urn:ietf:params:xml:ns:carddav">'
            "<d:prop><d:getetag/><card:address-data/></d:prop>"
            "</card:addressbook-query>"
        )

        try:
            resp = requests.request(
                "REPORT",
                self.base_url,
                auth=self._get_auth(),
                headers={"Depth": "1", "Content-Type": "application/xml"},
                data=body,
                timeout=30,
            )

            if resp.status_code != 207:
                log.error(f"CardDAV REPORT failed ({resp.status_code}): {resp.text[:200]}")
                raise Exception(f"CardDAV server returned {resp.status_code}")

            # Parse the XML response
            contacts: list[dict[str, Any]] = []
            ns = {
                "d": "DAV:",
                "card": "urn:ietf:params:xml:ns:carddav",
            }
            root = ET.fromstring(resp.text)

            for response in root.findall("d:response", ns):
                href = response.findtext("d:href", default="", namespaces=ns)
                propstat = response.find("d:propstat", ns)
                if propstat is None:
                    continue

                status = propstat.findtext("d:status", default="", namespaces=ns)
                if "200" not in status:
                    continue

                prop = propstat.find("d:prop", ns)
                if prop is None:
                    continue

                etag = prop.findtext("d:getetag", default="", namespaces=ns)
                vcard_data = prop.findtext("card:address-data", default="", namespaces=ns)

                if vcard_data and "BEGIN:VCARD" in vcard_data:
                    contacts.append(
                        {
                            "href": href,
                            "etag": etag.strip('"'),
                            "vcard": vcard_data,
                        }
                    )

            log.info(f"CardDAV: fetched {len(contacts)} contacts from {self.base_url}")
            return contacts

        except requests.RequestException as e:
            log.error(f"CardDAV connection error to {self.base_url}: {e}")
            raise Exception(f"Error connecting to CardDAV server: {e}")

    def create_contact(self, contact_data: dict[str, Any]) -> dict[str, Any] | None:
        """Create a new contact on the CardDAV server via PUT."""
        import requests
        import uuid

        uid = str(uuid.uuid4())
        vcard = self._build_vcard(contact_data, uid)
        href = f"{self.base_url}{uid}.vcf"

        try:
            resp = requests.put(
                href,
                auth=self._get_auth(),
                headers={"Content-Type": "text/vcard; charset=utf-8", "If-None-Match": "*"},
                data=vcard.encode("utf-8"),
                timeout=15,
            )

            if resp.status_code in (201, 204):
                log.info(f"CardDAV: created contact {contact_data.get('name')} at {href}")
                return {"href": urlsplit(href).path, "uid": uid, "vcard": vcard}
            else:
                log.error(f"CardDAV PUT failed ({resp.status_code}): {resp.text[:200]}")
                return None
        except requests.RequestException as e:
            log.error(f"CardDAV create error: {e}")
            return None

    def update_contact(self, remote_id: str, contact_data: dict[str, Any]) -> dict[str, Any] | None:
        """Update a contact on the CardDAV server via PUT."""
        import requests

        url = self._resource_url(remote_id)
        current = requests.get(url, auth=self._get_auth(), timeout=20, allow_redirects=False)
        if current.status_code != 200 or not current.headers.get("ETag"):
            raise ValueError("Missing versioned address card")
        card = patch_card(current.content.decode("utf-8"), contact_data)
        result = requests.put(
            url,
            auth=self._get_auth(),
            timeout=20,
            allow_redirects=False,
            headers={
                "If-Match": current.headers["ETag"],
                "Content-Type": "text/vcard; charset=utf-8",
            },
            data=card.encode(),
        )
        if result.status_code not in (200, 204):
            raise ValueError("CardDAV update refused")
        return {"href": remote_id, "vcard": card}

    def _resource_url(self, remote_id: str) -> str:
        url = urljoin(self.base_url, remote_id)
        if (
            not url.startswith(self.base_url)
            or urlsplit(url).netloc != urlsplit(self.base_url).netloc
        ):
            raise ValueError("Resource outside address book")
        return url

    def delete_contact(self, remote_id: str) -> bool:
        """Delete a contact from the CardDAV server via DELETE."""
        import requests

        url = self._resource_url(remote_id)
        try:
            resp = requests.delete(url, auth=self._get_auth(), timeout=15, allow_redirects=False)
            if resp.status_code in (200, 204):
                log.info(f"CardDAV: deleted contact at {url}")
                return True
            else:
                log.error(f"CardDAV DELETE failed ({resp.status_code}): {resp.text[:200]}")
                return False
        except requests.RequestException as e:
            log.error(f"CardDAV delete error: {e}")
            return False

    def parse_to_internal(self, remote_contact: dict[str, Any]) -> dict[str, Any]:
        """Parse a CardDAV response entry (with vcard string) to internal dict."""
        import re

        # RFC 6350/2426 line UNFOLDING: CardDAV servers (Nextcloud,
        # iCloud, Google…) split long lines (>75 chars) with a
        # CRLF followed by a continuation space/tab. Without unfolding them, the
        # per-line regex in `_get_vcard_field` captures ONLY the first line
        # → long notes and addresses were TRUNCATED (an ADR could lose city/
        # zip code/country). Unfolding first recovers it.
        vcard = re.sub(r"\r?\n[ \t]", "", remote_contact.get("vcard", ""))
        href = remote_contact.get("href", "")

        def _get_vcard_field(field_name: str) -> str:
            """Extract a simple field value from vCard text."""
            pattern = rf"^(?:[^.:;\r\n]+\.)?{field_name}(?:;[^:\r\n]*)?:(.*)$"
            match = re.search(pattern, vcard, re.MULTILINE | re.IGNORECASE)
            return match.group(1).strip().replace("\\r", "") if match else ""

        # Parse FN (Full Name)
        fn = _get_vcard_field("FN")

        parsed: dict[str, Any] = {
            "name": _vcard_unescape(fn),
            "company": _vcard_unescape(_get_vcard_field("ORG").rstrip(";")),
            "job_title": _vcard_unescape(_get_vcard_field("TITLE")),
            "notes": _vcard_unescape(_get_vcard_field("NOTE")),
            "remote_id": urlsplit(href).path,
            "uid": _get_vcard_field("UID"),
        }
        for field, items in dav_fields(vcard).items():
            for item in items:
                item.pop("_line")
            parsed[field] = items
            parsed[MULTI[field]] = items[0]["value"] if items else ""
        return parsed

    def _build_vcard(self, contact_data: dict[str, Any], uid: str) -> str:
        """Build a vCard 3.0 string from contact data."""
        return patch_card(
            f"BEGIN:VCARD\r\nVERSION:3.0\r\nUID:{_vcard_escape(uid)}\r\nEND:VCARD", contact_data
        )


class ContactsSyncEngine:
    def __init__(self, db: Session, workspace_id: str, integration: dict[str, Any]) -> None:
        self.db = db
        self.workspace_id = workspace_id
        self.integration = integration
        self.contacts_service = ContactsService(db, workspace_id)

        self.provider = self._get_provider()
        self.inventory: RemoteInventory | None = None

    def _get_provider(self) -> BaseContactsProvider | None:
        provider_type = self.integration.get("provider", "google")
        email = self.integration.get("email")

        if provider_type == "google":
            return GoogleContactsProvider(email) if isinstance(email, str) else None
        elif provider_type in ["icloud", "carddav", "custom"]:
            url = self.integration.get("url")
            token = self.integration.get("token")
            if not all(isinstance(value, str) and value for value in (url, token, email)):
                return None
            return CardDAVContactsProvider(
                url=cast(str, url), token=cast(str, token), email=cast(str, email)
            )
        return None

    def changes(self) -> list[ContactChange]:
        return (
            self.db.query(ContactChange)
            .filter_by(workspace_id=self.workspace_id, account=self.integration.get("email"))
            .all()
        )

    def sync_gnosi_to_remote(
        self, contact_id: str | None = None, *, pulled: bool = False
    ) -> dict[str, Any]:
        """Only explicit local changes belong in the outbound queue."""
        results: dict[str, Any] = dict(created=0, updated=0, deleted=0, skipped=0, errors=[])
        if not self.provider:
            results["errors"].append("No provider configured")
            return results
        with sync_lock:
            # A form save can trigger a push before the first manual pull.
            if (not pulled or self.inventory is None) and any(
                ch.operation == "create" and (not contact_id or ch.contact_id == contact_id)
                for ch in self.changes()
            ):
                pull = self.sync_remote_to_gnosi()
                if pull["errors"]:
                    results["errors"].extend(pull["errors"])
                    return results
            pending = self.changes()
            if self.inventory and any(ch.operation == "create" for ch in pending):
                # Reserve the account's intended identities before writing, independent
                # of queue order or provider read-after-write delays.
                for row in self.contacts_service.list_contacts(source=self.integration["email"]):
                    if row.google_resource_name:
                        self.inventory.add(row.google_resource_name, snapshot(row))
            for change in pending:
                if contact_id and change.contact_id != contact_id:
                    continue
                try:
                    if change.operation == "delete":
                        # A local deletion is a durable suppression, not permission to erase a provider.
                        results["skipped"] += 1
                        continue
                    contact = self.contacts_service.get_contact(change.contact_id)
                    if (
                        not contact
                        or contact.source != change.account
                        or contact.google_resource_name != change.resource
                    ):
                        raise ValueError("Contact identity changed")
                    after = snapshot(contact)
                    if change.operation == "create":
                        if self.inventory is None or self.inventory.matches(after):
                            raise ValueError("Ambiguous existing contact")
                        # A timeout after creation must not trigger a second POST.
                        change.operation = "uncertain"
                        self.db.commit()
                        created = self.provider.create_contact(after) or {}
                        resource = created.get("resourceName") or created.get("href")
                        if not resource:
                            raise ValueError("Missing new identity")
                        self.inventory.add(resource, after)
                        contact.google_resource_name = resource
                        action = "created"
                    elif change.operation == "update" and change.resource:
                        original = json.loads(change.original)
                        patch = delta(original, after)
                        if patch and not self.provider.update_contact(
                            change.resource, {**patch, "_before": original}
                        ):
                            raise ValueError("Provider rejected update")
                        action = "updated"
                    else:
                        raise ValueError("Unconfirmed remote creation")
                    contact.last_synced_at = datetime.now(timezone.utc)
                    self.db.delete(change)
                    self.db.commit()
                    results[action] += 1
                except Exception as exc:
                    self.db.rollback()
                    results["errors"].append(f"Contact push failed ({type(exc).__name__})")
        return results

    def sync_remote_to_gnosi(self) -> dict[str, Any]:
        results: dict[str, Any] = dict(imported=0, updated=0, errors=[])
        if not self.provider:
            results["errors"].append("No provider configured")
            return results
        with sync_lock:
            try:
                account = self.integration["email"]
                remote = [self.provider.parse_to_internal(p) for p in self.provider.list_contacts()]
                inventory = RemoteInventory(remote)
                self.inventory = inventory
                contacts = self.contacts_service.list_contacts()

                def identity(resource: str) -> str:
                    return (
                        urlsplit(resource).path
                        if isinstance(self.provider, CardDAVContactsProvider)
                        else resource
                    )

                linked = {
                    identity(c.google_resource_name): c
                    for c in contacts
                    if c.source == account and c.google_resource_name
                }
                # Prior versions linked some contacts without replacing "local".
                # Never borrow an identity already owned by another account.
                legacy = [
                    c
                    for c in contacts
                    if c.source in ("local", self.integration.get("provider"))
                    and c.google_resource_name
                ]
                pending = self.changes()
                blocked = {identity(ch.resource) for ch in pending if ch.resource}
                # Unowned historical links require identity evidence in addition to the ID.
                raw_by_id = {p["remote_id"]: p for p in remote}
                for tombstone in self.db.query(ContactChange).filter_by(
                    workspace_id=self.workspace_id, operation="delete"
                ):
                    if (
                        tombstone.account in ("local", self.integration.get("provider"))
                        and tombstone.resource
                    ):
                        key = identity(tombstone.resource)
                        original = json.loads(tombstone.original)
                        other = raw_by_id.get(key, {})
                        if key not in linked and legacy_match(original, other):
                            blocked.add(key)
                awaiting = {
                    ch.contact_id for ch in pending if ch.operation in ("create", "uncertain")
                }
                unlinked = [
                    c
                    for c in contacts
                    if not c.google_resource_name and (c.source == "local" or c.id in awaiting)
                ]
                matches_by_id = {c.id: inventory.matches(snapshot(c)) for c in unlinked}
                for parsed in remote:
                    rid = parsed.get("remote_id")
                    if not rid or rid in blocked:
                        continue
                    contact = linked.get(rid)
                    if not contact:
                        matches = [
                            c
                            for c in legacy
                            if c.google_resource_name
                            and identity(c.google_resource_name) == rid
                            and legacy_match(snapshot(c), parsed)
                        ]
                        if len(matches) == 1:
                            contact = matches[0]
                            contact.source = account
                            linked[rid] = contact
                    if not contact:
                        candidates = [c for c in unlinked if matches_by_id[c.id] == {rid}]
                        if len(candidates) == 1:
                            contact = candidates[0]
                            unlinked.remove(contact)
                            if contact.id in awaiting:
                                self.db.delete(
                                    next(ch for ch in pending if ch.contact_id == contact.id)
                                )
                            contact.source = account
                            contact.google_resource_name = rid
                        else:
                            contact = Contact(
                                workspace_id=self.workspace_id,
                                source=account,
                                google_resource_name=rid,
                                name=parsed.get("name") or parsed.get("email") or "Unknown",
                                email=parsed.get("email") or "",
                            )
                            self.db.add(contact)
                        linked[rid] = contact
                    for field in (*SCALARS, "photo_url"):
                        if parsed.get(field):
                            if (
                                field == "company"
                                and (contact.company or "").rstrip(";") == parsed[field]
                            ):
                                continue
                            setattr(contact, field, parsed[field])
                    for field, single in MULTI.items():
                        if parsed.get(field):
                            items = merge_inbound(
                                field,
                                entries(
                                    {
                                        single: getattr(contact, single),
                                        field: json.loads(getattr(contact, field) or "[]"),
                                    },
                                    field,
                                ),
                                parsed[field],
                            )
                            setattr(contact, field, json.dumps(items))
                            setattr(contact, single, items[0]["value"])
                    contact.last_synced_at = datetime.now(timezone.utc)
                    results["updated" if contact.id else "imported"] += 1
                self.db.commit()
            except Exception as exc:
                self.db.rollback()
                results.update(
                    imported=0, updated=0, errors=[f"Contact pull failed ({type(exc).__name__})"]
                )
        return results

    def sync_full_bidirectional(self) -> dict[str, Any]:
        with sync_lock:
            pull = self.sync_remote_to_gnosi()
            push = (
                self.sync_gnosi_to_remote(pulled=True)
                if not pull["errors"]
                else dict(created=0, updated=0, deleted=0, skipped=0, errors=[])
            )
            return {
                "gnosi_to_remote": push,
                "remote_to_gnosi": pull,
                "vault_export": self.export_to_vault()
                if not pull["errors"] and self.integration.get("export_to_vault", True)
                else {"exported": 0, "errors": []},
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

    def export_to_vault(self) -> dict[str, Any]:
        """Export all local contacts for this workspace to the Vault as .contact.md files."""
        results: dict[str, Any] = {"exported": 0, "errors": []}

        paths = get_paths()
        contacts_folder = paths.get("CONTACTS")

        if not contacts_folder:
            results["errors"].append("CONTACTS folder not defined in paths_config")
            return results

        try:
            contacts_folder.mkdir(parents=True, exist_ok=True)
            local_contacts = self.contacts_service.list_contacts()

            for contact in local_contacts:
                try:
                    # Filename: Name.contact.md (sanitize name)
                    contact_name = contact.name
                    clean_name = "".join(
                        [c for c in contact_name if c.isalnum() or c in (" ", "-", "_")]
                    ).strip()
                    if not clean_name:
                        clean_name = f"Unknown_{contact.id}"
                    # Windows blocks by the part before the FIRST dot: a contact
                    # named "CON" would yield CON.contact.md, rejected by OneDrive.
                    clean_name = guard_windows_reserved(clean_name)

                    filename = f"{clean_name}.contact.md"
                    file_path = contacts_folder / filename

                    metadata = {
                        "name": contact.name,
                        **{field: json.loads(getattr(contact, field) or "[]") for field in MULTI},
                        "email": contact.email,
                        "phone": contact.phone,
                        "company": contact.company,
                        "job_title": contact.job_title,
                        "address": contact.address,
                        "source": contact.source,
                        "photo_url": contact.photo_url,
                        "id": contact.id,
                        "uid": contact.id,
                        "type": "contact",
                    }

                    content = f"---\n{yaml.dump(metadata, sort_keys=False, allow_unicode=True)}---\n\n{contact.notes or ''}\n"

                    safe_write_text(file_path, content)
                    results["exported"] += 1
                except Exception as e:
                    results["errors"].append(f"Error exporting {contact.name}: {e}")

            log.info(f"Exported {results['exported']} contacts to vault.")
            return results
        except Exception as e:
            log.error(f"Failed to export contacts to vault: {e}")
            results["errors"].append(f"Failed to export contacts to vault: {e}")
            return results

    def delete_contact_from_remote(self, contact_id: str) -> bool:
        """Delete a contact from remote provider."""
        contact = self.contacts_service.get_contact(contact_id)
        if not contact or not self.provider:
            return False

        if contact.google_resource_name:
            success = self.provider.delete_contact(contact.google_resource_name)
            if success:
                contact.google_resource_name = None
                contact.source = ContactSource.LOCAL.value
                try:
                    self.db.commit()
                except Exception as e:
                    log.error(f"Error committing delete_contact_from_remote: {e}")
                    self.db.rollback()
                    return False
            return success

        return True

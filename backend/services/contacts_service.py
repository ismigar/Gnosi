import json
import logging
from datetime import datetime, timezone
from typing import Any, List, Literal, Optional

from sqlalchemy.orm import Session

from backend.models.contact import Contact, ContactType, ContactSource, ContactChange
from backend.services.contact_fields import MULTI, snapshot, delta, signature

log = logging.getLogger(__name__)


class ContactsService:
    def __init__(self, db: Session, workspace_id: str):
        self.db = db
        self.workspace_id = workspace_id

    def list_contacts(
        self,
        contact_type: Optional[str] = None,
        search: Optional[str] = None,
        source: Optional[str] = None,
        *,
        limit: int | None = None,
        sort: Literal["name", "updated"] = "name",
    ) -> List[Contact]:
        query = self.db.query(Contact).filter(Contact.workspace_id == self.workspace_id)

        if contact_type:
            query = query.filter(Contact.type == contact_type)

        if source:
            query = query.filter(Contact.source == source)

        if search:
            search_term = f"%{search}%"
            query = query.filter(
                (Contact.name.ilike(search_term))
                | (Contact.email.ilike(search_term))
                | (Contact.company.ilike(search_term))
            )

        if sort == "updated":
            query = query.order_by(Contact.updated_at.desc(), Contact.id)
        else:
            query = query.order_by(Contact.name)
        return (query.limit(limit) if limit is not None else query).all()

    def get_contact(self, contact_id: str) -> Optional[Contact]:
        return (
            self.db.query(Contact)
            .filter(Contact.id == contact_id, Contact.workspace_id == self.workspace_id)
            .first()
        )

    def get_contact_by_google_resource(self, resource_name: str) -> Optional[Contact]:
        return (
            self.db.query(Contact)
            .filter(
                Contact.google_resource_name == resource_name,
                Contact.workspace_id == self.workspace_id,
            )
            .first()
        )

    def get_contact_by_email(self, email: str) -> Optional[Contact]:
        if not email or "@" not in email:
            return None

        # 1. Case-insensitive match on main email. It used to be `Contact.email == email`
        # strictly case-sensitive: if the user typed "Joan@gmail.com" and the
        # the DB had "joan@gmail.com", it wasn't found and it fell back to scanning
        # full O(N) even though the contact already existed.
        existing = (
            self.db.query(Contact)
            .filter(
                Contact.email.ilike(email),
                Contact.workspace_id == self.workspace_id,
            )
            .first()
        )
        if existing:
            return existing

        # 2. Search in extended emails (JSON field)
        all_contacts = (
            self.db.query(Contact).filter(Contact.workspace_id == self.workspace_id).all()
        )
        for contact in all_contacts:
            if contact.emails:
                try:
                    emails_list = json.loads(contact.emails)
                    if isinstance(emails_list, list):
                        # The list can be of strings or dicts {"address": "...", "label": "..."}
                        for e in emails_list:
                            addr = e.get("address") if isinstance(e, dict) else e
                            if addr and addr.lower() == email.lower():
                                return contact
                except (json.JSONDecodeError, TypeError):
                    continue
        return None

    def get_contact_by_name(self, name: str) -> Optional[Contact]:
        """Search for a contact by exact name match (case insensitive)."""
        if not name:
            return None
        return (
            self.db.query(Contact)
            .filter(
                Contact.name.ilike(name),
                Contact.workspace_id == self.workspace_id,
            )
            .first()
        )

    def create_contact(self, data: dict[str, Any]) -> Contact:
        contact = Contact(
            id=data.get("id"),
            workspace_id=self.workspace_id,
            name=data["name"],
            email=data["email"],
            type=data.get("type", ContactType.PERSONAL.value),
            phone=data.get("phone"),
            company=data.get("company"),
            job_title=data.get("job_title"),
            address=data.get("address"),
            notes=data.get("notes"),
            tags=json.dumps(data.get("tags", [])),
            emails=json.dumps(data.get("emails", [])),
            phones=json.dumps(data.get("phones", [])),
            addresses=json.dumps(data.get("addresses", [])),
            google_resource_name=data.get("google_resource_name"),
            source=data.get("source", ContactSource.LOCAL.value),
            photo_url=data.get("photo_url"),
        )
        self.db.add(contact)
        if "@" in contact.source and not contact.google_resource_name:
            self.db.flush()
            self._record(contact, "create", {})
        self.db.commit()
        self.db.refresh(contact)
        return contact

    def _record(self, contact: Contact, operation: str, original: dict[str, Any]) -> None:
        change = self.db.get(ContactChange, contact.id)
        if change:
            if operation == "delete":
                if change.operation == "create":
                    self.db.delete(change)
                else:
                    change.operation = "delete"
                    change.original = "{}"
            return
        self.db.add(
            ContactChange(
                contact_id=contact.id,
                workspace_id=self.workspace_id,
                account=contact.source,
                resource=contact.google_resource_name,
                operation=operation,
                original=json.dumps(original),
            )
        )

    def update_contact(
        self,
        contact_id: str,
        data: dict[str, Any],
    ) -> Optional[Contact]:
        contact = self.get_contact(contact_id)
        if not contact:
            return None

        old_source = contact.source
        before = snapshot(contact)
        if data.get("source", contact.source) != contact.source and (
            contact.google_resource_name or self.db.get(ContactChange, contact.id)
        ):
            raise ValueError("Cannot move a linked contact to another account")
        data = dict(data)
        for field, single in MULTI.items():
            if field in data:
                values = [v for v in data[field] or [] if v.get("value")]
                # Preserve structured addresses and origin metadata across form saves.
                values = [
                    {
                        **next(
                            (item for item in before[field] if signature(item) == signature(v)), {}
                        ),
                        **{k: v[k] for k in ("value", "label", "customLabel") if k in v},
                    }
                    for v in values
                ]
                data[field] = values
                data[single] = values[0]["value"] if values else ""
            elif single in data and data[single] != getattr(contact, single):
                items = list(before[field])
                data[field] = (
                    [
                        {
                            "value": data[single],
                            "label": items[0].get("label", "home") if items else "home",
                        }
                    ]
                    if data[single]
                    else []
                ) + items[1:]
        for field in [
            "name",
            "email",
            "type",
            "phone",
            "company",
            "job_title",
            "address",
            "notes",
            "source",
            "photo_url",
        ]:
            if field in data:
                setattr(contact, field, data[field])

        if "tags" in data:
            contact.tags = json.dumps(data["tags"])

        if "emails" in data:
            contact.emails = json.dumps(data["emails"])

        if "phones" in data:
            contact.phones = json.dumps(data["phones"])

        if "addresses" in data:
            contact.addresses = json.dumps(data["addresses"])

        if (
            old_source != contact.source
            and "@" in contact.source
            and not contact.google_resource_name
        ):
            self._record(contact, "create", {})
        if (
            "@" in contact.source
            and contact.google_resource_name
            and delta(before, snapshot(contact))
        ):
            self._record(contact, "update", before)
        contact.updated_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(contact)
        return contact

    def delete_contact(self, contact_id: str) -> bool:
        contact = self.get_contact(contact_id)
        if not contact:
            return False

        if "@" in contact.source or contact.google_resource_name:
            self._record(
                contact,
                "delete",
                {}
                if "@" in contact.source
                else {
                    k: v
                    for k, v in snapshot(contact).items()
                    if k in ("name", "email", "phone", "emails", "phones")
                },
            )
        self.db.delete(contact)
        self.db.commit()
        return True

    def get_sync_status(self) -> dict[str, Any]:
        total = self.db.query(Contact).filter(Contact.workspace_id == self.workspace_id).count()
        synced = (
            self.db.query(Contact)
            .filter(
                Contact.workspace_id == self.workspace_id,
                Contact.google_resource_name.isnot(None),
            )
            .count()
        )

        last_sync = (
            self.db.query(Contact)
            .filter(
                Contact.workspace_id == self.workspace_id,
                Contact.last_synced_at.isnot(None),
            )
            .order_by(Contact.last_synced_at.desc())
            .first()
        )

        return {
            "contacts_count": total,
            "google_synced_count": synced,
            "pending_sync_count": total - synced,
            "last_sync_at": last_sync.last_synced_at if last_sync else None,
            "last_sync": last_sync.last_synced_at.isoformat()
            if last_sync and last_sync.last_synced_at
            else None,
        }

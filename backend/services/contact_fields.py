"""Lossless provider projections for the fields supported by Contacts."""

import json
import re
from typing import Any

from backend.models.contact import Contact

Row = dict[str, Any]
MULTI = {"emails": "email", "phones": "phone", "addresses": "address"}
DAV = {"emails": "EMAIL", "phones": "TEL", "addresses": "ADR"}
GOOGLE = {"emails": "emailAddresses", "phones": "phoneNumbers", "addresses": "addresses"}
SCALARS = ("name", "company", "job_title", "notes")


def entries(record: Row, field: str) -> list[Row]:
    values = [item for item in record.get(field) or [] if item.get("value")]
    primary = record.get(MULTI[field])
    if primary and not any(
        item["value"] == primary or (field == "addresses" and item.get("streetAddress") == primary)
        for item in values
    ):
        values.insert(0, {"value": primary})
    return values


def snapshot(contact: Contact) -> Row:
    data = {k: getattr(contact, k) for k in (*SCALARS, *MULTI.values())}
    for field in MULTI:
        data[field] = json.loads(getattr(contact, field) or "[]")
        data[field] = entries(data, field)
    return data


def label(item: Row) -> str:
    return item.get("customLabel") or item.get("label") or item.get("type") or "home"


def signature(item: Row) -> tuple[str, str]:
    return item["value"], label(item).casefold()


def delta(before: Row, after: Row) -> Row:
    result = {k: after[k] for k in SCALARS if (before.get(k) or "") != (after.get(k) or "")}
    for field in MULTI:
        old = before.get(field, [])
        new = after[field]
        if list(map(signature, old)) != list(map(signature, new)):
            result[field] = new
    return result


def reconcile(old: list[Row], wanted: list[Row], remote: list[Row]) -> list[Row]:
    """Apply edits to known values only, retaining concurrent remote additions."""
    remaining = list(remote)
    result = []
    for item in wanted:
        match = next((r for r in remaining if signature(r) == signature(item)), None)
        if match is not None:
            result.append(match)
            remaining.remove(match)
        elif not any(signature(o) == signature(item) for o in old):
            result.append({"label": label(item), "value": item["value"]})
    for item in old:
        match = next((r for r in remaining if signature(r) == signature(item)), None)
        if match is not None and not any(signature(item) == signature(w) for w in wanted):
            remaining.remove(match)
    return result + remaining


def google_fields(person: Row) -> Row:
    result: Row = {}
    for field, key in GOOGLE.items():
        values = []
        for obj in person.get(key, []):
            value = (
                obj.get("value")
                if field != "addresses"
                else (
                    obj.get("formattedValue")
                    or obj.get("streetAddress")
                    or ", ".join(
                        filter(
                            None,
                            (
                                obj.get(k)
                                for k in (
                                    "poBox",
                                    "extendedAddress",
                                    "city",
                                    "region",
                                    "postalCode",
                                    "country",
                                )
                            ),
                        )
                    )
                )
            )
            if value:
                values.append({**obj, "value": value, "label": obj.get("type") or "home"})
        result[field] = values
    return result


def google_body(data: Row, person: Row) -> Row:
    body: Row = {}
    before = data.get("_before", {})
    current = google_fields(person)
    for field, key in GOOGLE.items():
        if field not in data and MULTI[field] not in data:
            continue
        items = reconcile(before.get(field, []), entries(data, field), current[field])
        body[key] = []
        for item in items:
            if field == "addresses":
                value: Row = {
                    k: item[k]
                    for k in (
                        "poBox",
                        "streetAddress",
                        "extendedAddress",
                        "city",
                        "region",
                        "postalCode",
                        "country",
                        "countryCode",
                        "formattedValue",
                    )
                    if k in item
                }
                if not value:
                    value["streetAddress"] = item["value"]
            else:
                value = {"value": item["value"]}
            if item.get("label"):
                value["type"] = label(item)
            body[key].append(value)
    if "name" in data:
        body["names"] = [{"givenName": data["name"]}]
    if "notes" in data:
        body["biographies"] = (
            [{"value": data["notes"], "contentType": "TEXT_PLAIN"}] if data["notes"] else []
        )
    if "company" in data or "job_title" in data:
        orgs = [
            {k: v for k, v in org.items() if k != "metadata"}
            for org in person.get("organizations", [])
        ] or [{}]
        for field, key in (("company", "name"), ("job_title", "title")):
            if field in data:
                orgs[0][key] = data[field] or ""
        body["organizations"] = orgs
    return body


def escape(value: Any) -> str:
    return (
        str(value or "")
        .replace("\\", "\\\\")
        .replace("\r", "")
        .replace("\n", "\\n")
        .replace(";", "\\;")
        .replace(",", "\\,")
    )


def unescape(value: str) -> str:
    return re.sub(r"\\(.)", lambda m: "\n" if m[1] in "nN" else m[1], value)


def key(line: str) -> str:
    return line.partition(":")[0].partition(";")[0].split(".")[-1].upper()


def unfold(card: str) -> list[str]:
    return re.sub(r"\r?\n[ \t]", "", card).splitlines()


def dav_fields(card: str) -> Row:
    lines = unfold(card)
    labels = {
        l.partition(".")[0].lower(): unescape(l.partition(":")[2])
        for l in lines
        if key(l) == "X-ABLABEL"
    }
    result: Row = {k: [] for k in DAV}
    for line in lines:
        for field, prop in DAV.items():
            if key(line) != prop:
                continue
            head, _, raw = line.partition(":")
            name, *params = head.split(";")
            group = name.partition(".")[0] if "." in name else ""
            types = [
                p.split("=", 1)[-1] for p in params if "=" not in p or p.lower().startswith("type=")
            ]
            value = unescape(raw)
            if prop == "ADR":
                value = ";".join(
                    unescape(s.strip()) for s in re.split(r"(?<!\\);", raw) if s.strip()
                )
            if value:
                result[field].append(
                    dict(
                        value=value,
                        label=labels.get(group.lower()) or ",".join(types) or "home",
                        vcard_value=raw,
                        vcard_params=params,
                        vcard_group=group,
                        _line=line,
                    )
                )
    return result


def patch_card(card: str, data: Row) -> str:
    lines = unfold(card)
    if lines.count("END:VCARD") != 1 or lines.count("BEGIN:VCARD") != 1:
        raise ValueError("Invalid address card")
    current = dav_fields(card)
    additions: list[str] = []
    for field, prop in DAV.items():
        if field not in data and MULTI[field] not in data:
            continue
        merged = reconcile(
            data.get("_before", {}).get(field, []), entries(data, field), current[field]
        )
        for item in current[field]:
            if item not in merged:
                lines.remove(item["_line"])
                group = item["vcard_group"]
                if group and not any(
                    l.startswith(group + ".") and key(l) != "X-ABLABEL" for l in lines
                ):
                    lines = [l for l in lines if not l.startswith(group + ".")]
        for item in merged:
            if "_line" in item:
                continue
            kind = label(item)
            if re.fullmatch(r"[a-zA-Z0-9,-]+", kind):
                prefix = prop + ";TYPE=" + kind
            else:
                group = "item1"
                while any(l.lower().startswith(group + ".") for l in lines + additions):
                    group = "item" + str(int(group[4:]) + 1)
                prefix = group + "." + prop
                additions.append(group + ".X-ABLabel:" + escape(kind))
            additions.append(
                prefix
                + (":;;" if prop == "ADR" else ":")
                + escape(item["value"])
                + (";;;;" if prop == "ADR" else "")
            )
    _patch_scalar_fields(lines, additions, data)
    pos = lines.index("END:VCARD")
    return "\r\n".join(lines[:pos] + additions + lines[pos:]) + "\r\n"


def _patch_scalar_fields(lines: list[str], additions: list[str], data: Row) -> None:
    for field, prop in (
        ("name", "FN"),
        ("name", "N"),
        ("company", "ORG"),
        ("notes", "NOTE"),
        ("job_title", "TITLE"),
    ):
        if field not in data:
            continue
        value = escape(data[field])
        if prop == "N":
            value = ";" + value + ";;;"
        for index, line in enumerate(lines):
            if key(line) == prop:
                lines[index] = line.partition(":")[0] + ":" + value
                break
        else:
            additions.append(prop + ":" + value)


def merge_inbound(field: str, previous: list[Row], incoming: list[Row]) -> list[Row]:
    """Retain local-only values and stable formatting of equivalent addresses."""

    def identity(item: Row) -> str:
        value = item["value"].strip()
        if field == "phones":
            return re.sub(r"[\s().-]", "", value)
        if field == "addresses":
            if item.get("vcard_value"):
                return str(item["vcard_value"])
            keys = (
                "poBox",
                "extendedAddress",
                "streetAddress",
                "city",
                "region",
                "postalCode",
                "country",
            )
            if any(item.get(k) for k in keys):
                return json.dumps([item.get(k) for k in keys])
        return value.casefold()

    remaining = [row for row in previous if row.get("value")]
    merged = []
    for item in incoming:
        prior = next((r for r in remaining if identity(r) == identity(item)), None)
        if not prior and field == "addresses":
            # The editor and newly created contacts only have display strings.
            prior = next(
                (
                    r
                    for r in remaining
                    if identity(r) == r["value"].strip().casefold()
                    and r["value"].strip().casefold() == item["value"].strip().casefold()
                ),
                None,
            )
        if prior:
            remaining.remove(prior)
            if field == "addresses":
                item = {**prior, **item, "value": prior["value"]}
        merged.append({**item, "provider_value": True})
    # On a later replacement only retain values not supplied by that account.
    return merged + [item for item in remaining if not item.get("provider_value")]


def identity_keys(row: Row) -> set[tuple[str, str]]:
    """Use every named channel before any import or suppression filter."""
    name = " ".join((row.get("name") or "").casefold().split())
    if not name or name == "unknown":
        return set()
    keys = {
        (name, item["value"].strip().casefold())
        for item in entries(row, "emails")
        if "@" in item["value"]
    }
    for item in entries(row, "phones"):
        digits = re.sub(r"[().\s-]", "", item["value"])
        if re.fullmatch(r"\+?\d{7,15}", digits):
            keys.add((name, digits))
    return keys


class RemoteInventory:
    """Provider identities, including hidden contacts and all secondary values."""

    def __init__(self, rows: list[Row]):
        self.by_key: dict[tuple[str, str], set[str]] = {}
        for row in rows:
            if not row.get("remote_id"):
                raise ValueError("Incomplete provider inventory")
            self.add(row["remote_id"], row)

    def add(self, rid: str, row: Row) -> None:
        for key in identity_keys(row):
            self.by_key.setdefault(key, set()).add(rid)

    def matches(self, row: Row) -> set[str]:
        return {rid for key in identity_keys(row) for rid in self.by_key.get(key, set())}


def legacy_match(local: Row, remote: Row) -> bool:
    """An unowned resource ID can occur in two accounts, even for namesakes."""

    # Do not infer identity from display order or an individual shared channel.
    # A legacy resource may follow a rename only when its entire email set
    # agrees and no other comparable channel contradicts it.
    def channels(row: Row, field: str) -> set[str]:
        values = {v["value"].strip().casefold() for v in entries(row, field)}
        if field == "emails":
            return {v for v in values if "@" in v and v != "no-email@placeholder.local"}
        numbers = {re.sub(r"[^0-9]", "", v) for v in values}
        return {n for n in numbers if len(n) >= 7}

    old_mail, new_mail = channels(local, "emails"), channels(remote, "emails")
    old_tel, new_tel = channels(local, "phones"), channels(remote, "phones")
    if old_tel and new_tel and old_tel != new_tel:
        return False
    if old_mail and new_mail:
        return old_mail == new_mail
    return bool(
        old_tel and old_tel == new_tel and local.get("name") and local["name"] == remote.get("name")
    )

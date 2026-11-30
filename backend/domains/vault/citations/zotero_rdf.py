"""Read metadata and collection membership from an offline Zotero RDF export."""
from __future__ import annotations

from collections import defaultdict
from urllib.parse import urlsplit
from xml.etree.ElementTree import Element, ParseError

from defusedxml.ElementTree import fromstring
from defusedxml.common import DefusedXmlException

from backend.domains.vault.citations.export_contracts import Metadata
from backend.services.zotero_to_recursos_mapper import zotero_item_to_recursos

RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
DC = "{http://purl.org/dc/elements/1.1/}"
TERMS = "{http://purl.org/dc/terms/}"
BIB = "{http://purl.org/net/biblio#}"
Z = "{http://www.zotero.org/namespaces/export#}"
FOAF = "{http://xmlns.com/foaf/0.1/}"
PRISM = "{http://prismstandard.org/namespaces/1.2/basic/}"
VCARD = "{http://nwalsh.com/rdf/vCard#}"

ZOTERO_RDF_MAX_BYTES = 20 * 1024 * 1024


def _text(node: Element, tag: str) -> str:
    return (node.findtext(tag) or "").strip()


def _subject(node: Element) -> str:
    return node.get(RDF + "about") or node.get(RDF + "nodeID") or ""


def _target(relation: Element, nodes: dict[str, Element]) -> Element | None:
    identity = relation.get(RDF + "resource") or relation.get(RDF + "nodeID")
    return nodes.get(identity) if identity else next(iter(relation), None)


def _is_collection(node: Element) -> bool:
    return node.tag == Z + "Collection" or any(
        link.get(RDF + "resource") == "http://www.zotero.org/namespaces/export#Collection"
        for link in node.findall(RDF + "type")
    )


def _collection_paths(nodes: dict[str, Element]) -> dict[str, list[list[str]]]:
    collections = {key: node for key, node in nodes.items() if _is_collection(node)}
    parents: dict[str, str] = {}
    memberships: dict[str, list[str]] = defaultdict(list)
    for key, collection in collections.items():
        for link in collection.findall(TERMS + "hasPart"):
            target = _target(link, nodes)
            if target is None:
                continue
            child = _subject(target)
            if child in collections:
                if child in parents and parents[child] != key:
                    raise ValueError("The Zotero RDF contains a collection with multiple parents.")
                parents[child] = key
            elif child:
                memberships[child].append(key)

    paths: dict[str, list[str]] = {}
    for key in collections:
        if key in paths:
            continue
        chain: list[str] = []
        seen: set[str] = set()
        current = key
        while current and current not in paths:
            if current in seen or len(chain) >= 64:
                raise ValueError("The Zotero RDF contains an invalid collection hierarchy.")
            seen.add(current)
            chain.append(current)
            current = parents.get(current, "")
        path = paths.get(current, [])
        for member in reversed(chain):
            title = _text(collections[member], DC + "title")
            path = [*path, title] if title else path
            paths[member] = path
    return {
        key: [list(path) for path in sorted({tuple(paths[collection]) for collection in memberships[key]}) if path]
        for key in memberships
    }


def _creators(node: Element, nodes: dict[str, Element]) -> list[dict[str, str]]:
    creators = []
    for relation in node:
        if not relation.tag.startswith((BIB, Z)) or not relation.tag.endswith("s"):
            continue
        role = relation.tag.split("}", 1)[-1][:-1]
        sequence = _target(relation, nodes)
        if sequence is None or sequence.tag != RDF + "Seq":
            continue
        for member in sequence:
            person = _target(member, nodes)
            if person is None:
                continue
            last = _text(person, FOAF + "surname")
            first = _text(person, FOAF + "givenName")
            if last or first:
                creators.append({"creatorType": role, "lastName": last, "firstName": first})
    return creators


def _is_web_url(value: object) -> bool:
    if not isinstance(value, str):
        return False
    try:
        parts = urlsplit(value)
        return parts.scheme in {"http", "https"} and bool(parts.hostname) and not parts.username
    except ValueError:
        return False


def _merge_containers(item: Metadata, node: Element, nodes: dict[str, Element]) -> None:
    targets = [node]
    for relation in node.findall(TERMS + "isPartOf"):
        if (target := _target(relation, nodes)) is not None:
            targets.append(target)
            if target.tag == BIB + "Part":
                targets.extend(
                    section for link in target.findall(TERMS + "isPartOf")
                    if (section := _target(link, nodes)) is not None
                )
    for target in targets:
        if target is not node and target.tag != BIB + "Part":
            item.setdefault("publicationTitle", _text(target, DC + "title"))
        for field, tag in {"volume": PRISM + "volume", "issue": PRISM + "number"}.items():
            if value := _text(target, tag):
                item.setdefault(field, value)
        for identifier in target.findall(DC + "identifier"):
            kind, _, literal = (identifier.text or "").strip().partition(" ")
            match = _target(identifier, nodes)
            if kind in {"DOI", "ISBN", "ISSN"} and literal:
                item.setdefault(kind, literal)
            elif match is not None and match.tag == TERMS + "URI":
                url = _text(match, RDF + "value")
                if _is_web_url(url):
                    item.setdefault("url", url)


def _bibliography(node: Element, nodes: dict[str, Element]) -> Metadata:
    item: Metadata = {
        tag.tag.removeprefix(Z): tag.text.strip()
        for tag in node
        if tag.tag.startswith(Z) and tag.text and not len(tag)
    }
    item["title"] = _text(node, DC + "title") or item.pop("displayTitle", "")
    item["creators"] = _creators(node, nodes)
    for field, tag in {
        "date": DC + "date", "abstractNote": TERMS + "abstract", "pages": BIB + "pages",
        "rights": DC + "rights", "edition": PRISM + "edition", "extra": DC + "description",
    }.items():
        if value := _text(node, tag):
            item[field] = value

    _merge_containers(item, node, nodes)
    publisher = node.find(DC + "publisher")
    organization = _target(publisher, nodes) if publisher is not None else None
    if organization is not None:
        item.setdefault("publisher", _text(organization, FOAF + "name"))
        address = organization.find(VCARD + "adr")
        place = _target(address, nodes) if address is not None else None
        if place is not None:
            item.setdefault("place", _text(place, VCARD + "locality"))
    if not _is_web_url(item.get("url", "")):
        item.pop("url", None)
    return item


def parse_zotero_rdf(data: bytes) -> list[Metadata]:
    if len(data) > ZOTERO_RDF_MAX_BYTES:
        raise ValueError("The Zotero RDF export exceeds 20 MiB.")
    try:
        root = fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (ParseError, DefusedXmlException, ValueError) as exc:
        raise ValueError("The file is not a valid Zotero RDF export.") from exc
    if root.tag != RDF + "RDF":
        raise ValueError("The file is not a Zotero RDF export.")
    # A property such as <dc:publisher rdf:nodeID="b1"/> only points to a
    # subject. Keep the declaration with its properties even if it came first.
    nodes = {
        subject: node
        for node in root.iter()
        if (node.get(RDF + "about") or len(node)) and (subject := _subject(node))
    }
    if not any(_is_collection(node) or node.find(Z + "itemType") is not None for node in nodes.values()):
        raise ValueError("The file does not contain Zotero references or collections.")

    memberships = _collection_paths(nodes)
    entries: list[Metadata] = []
    for key, node in nodes.items():
        if _text(node, Z + "itemType") in {"", "attachment", "note", "annotation"}:
            continue
        item = _bibliography(node, nodes)
        if not item["title"]:
            continue
        metadata = zotero_item_to_recursos(item)
        if key in memberships:
            metadata.setdefault("Zotero Extras", {})["collectionPaths"] = memberships[key]
        entries.append(metadata)
    return entries

"""Read licensed article bodies from Europe PMC's open-access REST endpoint."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, cast
from xml.etree.ElementTree import Element, ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from fastapi import HTTPException

from backend.domains.literature.storage import literature_dir
from backend.domains.literature.connectors.transport import ConnectorError, safe_get_bytes
from backend.services.literature_models import normalize_pmcid
from backend.utils.safe_io import safe_write_json


MAX_BODY_LENGTH = 48_000
LICENSE = re.compile(r"https?://creativecommons\.org/(?:licenses/(?:by|by-sa)/[234]\.0|publicdomain/zero/1\.0)/?")


def _snapshot_path(review_id: object, candidate_id: object, work: dict[str, Any]) -> Path | None:
    pmcid = normalize_pmcid((work.get("identifiers") or {}).get("pmcid"))
    if not pmcid or not review_id or not candidate_id:
        return None
    key = hashlib.sha256(f"{review_id}\0{candidate_id}\0{pmcid}".encode()).hexdigest()
    return literature_dir(create=False) / "open-text" / f"{key}.json"


def read_snapshot(review_id: object, candidate_id: object, work: dict[str, Any]) -> dict[str, Any] | None:
    path = _snapshot_path(review_id, candidate_id, work)
    if path is None:
        return None
    try:
        return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None


def write_snapshot(review_id: str, candidate_id: str, work: dict[str, Any], text: dict[str, Any]) -> None:
    path = _snapshot_path(review_id, candidate_id, work)
    if path is None:
        raise HTTPException(422, "The study does not have a valid source identifier.")
    path.parent.mkdir(parents=True, exist_ok=True)
    safe_write_json(path, text)


def parse_article(body: bytes, pmcid: str) -> dict[str, Any]:
    try:
        root = ElementTree.fromstring(body)
    except (ParseError, DefusedXmlException) as exc:
        raise HTTPException(502, "Europe PMC returned an invalid article document.") from exc

    def local(element: Element) -> str:
        return element.tag.rsplit("}", 1)[-1]

    article = root if local(root) == "article" else next(
        (child for child in root if local(child) == "article"), None
    )
    if article is None:
        raise HTTPException(404, "The open article body is unavailable.")
    front = next((child for child in article if local(child) == "front"), None)
    metadata = next((child for child in front if local(child) == "article-meta"), None) if front is not None else None
    if metadata is None:
        raise HTTPException(404, "The article metadata is unavailable.")
    ids = {
        str(element.text or "").strip().upper()
        for element in metadata
        if local(element) == "article-id" and element.get("pub-id-type") in {"pmc", "pmcid"}
    }
    if pmcid not in ids and pmcid.removeprefix("PMC") not in ids:
        raise HTTPException(502, "The returned article does not match the requested identifier.")
    licenses = {
        value for permissions in metadata if local(permissions) == "permissions"
        for element in permissions if local(element) == "license"
        for key, value in element.attrib.items() if key.rsplit("}", 1)[-1] == "href"
    }
    if len(licenses) != 1 or not LICENSE.fullmatch(license_url := next(iter(licenses))):
        raise HTTPException(422, "This article does not advertise a supported reuse licence.")
    article_body = next((child for child in article if local(child) == "body"), None)
    if article_body is None:
        raise HTTPException(404, "The open article body is unavailable.")
    paragraphs = [
        " ".join("".join(element.itertext()).split())
        for element in article_body.iter() if local(element) in {"title", "p"}
    ]
    text = "\n\n".join(filter(None, paragraphs))
    if not text:
        raise HTTPException(404, "No readable paragraphs were found in this article.")
    return {
        "text": text[:MAX_BODY_LENGTH], "truncated": len(text) > MAX_BODY_LENGTH,
        "url": f"https://europepmc.org/articles/{pmcid}", "license": license_url,
    }


async def retrieve(work: dict[str, Any]) -> dict[str, Any]:
    pmcid = normalize_pmcid((work.get("identifiers") or {}).get("pmcid"))
    if not pmcid:
        raise HTTPException(422, "This study does not have a PubMed Central identifier.")
    try:
        body, _, _ = await safe_get_bytes(
            f"https://www.ebi.ac.uk/europepmc/webservices/rest/{pmcid}/fullTextXML",
            accepted_types=("application/xml", "text/xml"),
        )
    except ConnectorError as exc:
        raise HTTPException(404, "Europe PMC could not provide open full text for this study.") from exc
    return parse_article(body, pmcid)

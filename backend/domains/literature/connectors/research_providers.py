"""Adapters for the official Consensus and Connected Papers APIs."""

from __future__ import annotations

import asyncio
import math
import re
from datetime import date
from typing import Any
from urllib.parse import quote

from backend.domains.literature.connectors.graphs import _semantic_scholar_identifier
from backend.domains.literature.connectors.normalization import _authors, _location, _occurrence
from backend.domains.literature.connectors.runtime import current_runtime
from backend.domains.literature.connectors.transport import ConnectorError

_CONSENSUS_URL = "https://api.consensus.app/v1/search"
_CONNECTED_PAPERS_URL = "https://rest.prod.connectedpapers.com/papers-api/graph/0"
_SEMANTIC_SCHOLAR_URL = "https://api.semanticscholar.org/graph/v1/paper"
_GRAPH_PAPER_ID = re.compile(r"[0-9a-fA-F]{40}")

_CONSENSUS_STUDY_DESIGNS = {
    "rct": "randomized-controlled-trial",
    "cohort study": "observational-study",
    "case-control study": "observational-study",
    "cross-sectional study": "observational-study",
    "longitudinal / panel data study": "observational-study",
    "non-rct observational study": "observational-study",
    "case report": "case-report",
    "systematic review": "systematic-review",
    "meta-analysis": "meta-analysis",
}
_CONSENSUS_FILTER_DESIGNS = {
    "randomized-controlled-trial": ["rct"],
    "observational-study": [
        design for design, slug in _CONSENSUS_STUDY_DESIGNS.items() if slug == "observational-study"
    ],
    "case-report": ["case report"],
    "systematic-review": ["systematic review"],
    "meta-analysis": ["meta-analysis"],
}


async def _get_json(url: str, credential: str, **kwargs: Any) -> dict[str, Any]:
    data, _, _ = await current_runtime().safe_get_json(
        url, headers={"x-api-key": credential}, allow_redirects=False, **kwargs
    )
    if not isinstance(data, dict):
        raise ConnectorError("The research provider returned an invalid response.")
    return data


def _consensus_work(
    paper: dict[str, Any], *, open_access_only: bool, peer_reviewed_only: bool
) -> dict[str, Any]:
    source = "consensus"
    url = paper.get("url")
    is_oa = True if open_access_only else None
    locations = _location(url, is_oa=is_oa)
    paper_id = paper["paper_id"]
    is_preprint = paper.get("is_preprint")
    design = _CONSENSUS_STUDY_DESIGNS.get(str(paper.get("study_type") or "").lower())
    population = {
        "human": "humans", "humans": "humans", "animal": "animals", "animals": "animals",
    }.get(str(paper.get("population_type") or "").lower())
    citations = paper.get("citation_count")
    return current_runtime().canonical_work(
        source,
        paper_id,
        title=paper["title"],
        authors=_authors(paper.get("authors")),
        dates={"issued": paper.get("publish_date") or ""},
        year=paper.get("publish_year"),
        abstract=paper.get("abstract"),
        type="preprint" if is_preprint is True else (
            "journal-article" if paper.get("journal_name") else "other"
        ),
        peer_reviewed=False if is_preprint is True else (True if peer_reviewed_only else None),
        is_preprint=is_preprint,
        study_designs=[design] if design else [],
        study_populations=[population] if population else [],
        sample_size=paper.get("sample_size"),
        study_duration_days=paper.get("study_duration_days"),
        study_countries=paper.get("countries_of_study"),
        journal_quartile=paper.get("sjr_best_quartile"),
        publication={
            "container_title": paper.get("journal_name") or "",
            "publisher": paper.get("publisher_name") or "",
            "volume": paper.get("volume") or "",
            "pages": paper.get("pages") or "",
        },
        identifiers={"doi": paper.get("doi"), "provider": {}},
        open_access={"is_oa": is_oa, "license": "", "best_location": locations[0] if locations else None},
        locations=locations,
        sources=_occurrence(source, paper_id, url, score=paper.get("semantic_score"), citations=citations),
        metrics={"citations": {source: citations} if type(citations) is int and citations >= 0 else {}},
    )


async def search_consensus(
    query: str, filters: dict[str, Any], limit: int, credential: str = ""
) -> list[dict[str, Any]]:
    """Search Consensus once, respecting the account's per-request result cap."""
    if not credential:
        raise ConnectorError("Configure a Consensus API key before selecting Consensus.")
    open_access_only = filters.get("open_access") is True
    peer_reviewed_only = filters.get("peer_reviewed") is True
    params: dict[str, Any] = {
        "query": query,
        "page_size": max(1, min(100, limit)),
        "include_full_text_chunks": False,
        "include_semantic_score": True,
    }
    if open_access_only:
        params["open_access"] = True
    if peer_reviewed_only or filters.get("exclude_preprints") is True:
        params["exclude_preprints"] = True
    for filter_key, suffix in (("date_from", "min"), ("date_to", "max")):
        date_filter = str(filters.get(filter_key) or "")
        year = date_filter[:4]
        if year.isascii() and year.isdigit() and int(year) > 0:
            params[f"year_{suffix}"] = int(year)
            try:
                parsed = date.fromisoformat(date_filter)
            except ValueError:
                continue
            params[f"month_{suffix}"] = parsed.month
    for filter_key, name, minimum, maximum in (
        ("min_citations", "citation_min", 0, None),
        ("min_sample_size", "sample_size_min", 1, None),
        ("max_study_duration_days", "duration_max", 0, None),
        ("journal_quartile", "sjr_max", 1, 4),
    ):
        value = filters.get(filter_key)
        if type(value) is int and value >= minimum and (maximum is None or value <= maximum):
            params[name] = value
            if filter_key == "journal_quartile":
                params["sjr_min"] = value
    if designs := _CONSENSUS_FILTER_DESIGNS.get(str(filters.get("study_design") or "")):
        params["study_types"] = designs
    if filters.get("study_population") == "humans":
        params["human"] = True
    country = str(filters.get("study_country") or "").strip()
    if re.fullmatch(r"[a-zA-Z]{2}", country):
        params["country"] = country.lower()

    data = await _get_json(_CONSENSUS_URL, credential, params=params)
    papers = data.get("results")
    if not isinstance(papers, list):
        raise ConnectorError("Consensus did not return a list of papers.")
    return [
        _consensus_work(
            paper, open_access_only=open_access_only, peer_reviewed_only=peer_reviewed_only
        )
        for paper in papers[:params["page_size"]]
        if isinstance(paper, dict) and paper.get("title") and paper.get("paper_id")
    ]


def _connected_paper(paper_id: str, paper: dict[str, Any]) -> dict[str, Any]:
    source = "connected-papers"
    raw_external = paper.get("externalIds")
    external = raw_external if isinstance(raw_external, dict) else {}
    pdf_urls = paper.get("pdfUrls")
    pdf = next((url for url in pdf_urls if isinstance(url, str) and url), "") if isinstance(pdf_urls, list) else ""
    is_oa = paper.get("isOpenAccess")
    is_oa = is_oa if isinstance(is_oa, bool) else None
    url = current_runtime().clean_text(paper.get("url"), 4_000) or f"https://www.semanticscholar.org/paper/{paper_id}"
    locations = _location(url, pdf_url=pdf, is_oa=is_oa)
    return current_runtime().canonical_work(
        source,
        paper_id,
        title=paper.get("title"),
        authors=_authors(paper.get("authors")),
        dates={"issued": paper.get("publicationDate") or ""},
        year=paper.get("year"),
        abstract=paper.get("abstract"),
        type="journal-article" if paper.get("journalName") else "other",
        publication={
            "container_title": paper.get("journalName") or paper.get("venue") or "",
            "pages": paper.get("journalPages") or "",
            "volume": paper.get("journalVolume") or "",
        },
        identifiers={
            "doi": paper.get("doi") or external.get("DOI"),
            "pmid": paper.get("pmid") or external.get("PubMed"),
            "pmcid": external.get("PubMedCentral"),
            "arxiv": paper.get("arxivId") or external.get("ArXiv"),
            "provider": {"semantic-scholar": paper_id},
        },
        open_access={"is_oa": is_oa, "license": "", "best_location": locations[0]},
        locations=locations,
        sources=_occurrence(source, paper_id, url),
    )


async def resolve_connected_papers_id(seed: dict[str, Any], semantic_key: str = "") -> str:
    identifier = _semantic_scholar_identifier(seed)
    if _GRAPH_PAPER_ID.fullmatch(identifier):
        return identifier.lower()
    if identifier and semantic_key:
        data = await _get_json(
            f"{_SEMANTIC_SCHOLAR_URL}/{quote(identifier, safe='')}", semantic_key,
            params={"fields": "paperId"},
        )
        paper_id = str(data.get("paperId") or "")
        if _GRAPH_PAPER_ID.fullmatch(paper_id):
            return paper_id.lower()
    return ""


def _connected_graph(graph: dict[str, Any], origin: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    nodes = graph.get("nodes")
    if not isinstance(nodes, dict) or not isinstance(nodes.get(origin), dict):
        raise ConnectorError("Connected Papers did not return the requested origin paper.")
    rows = [(origin, nodes[origin]), *list(nodes.items())[:100]]
    papers = {
        paper_id: _connected_paper(paper_id, row)
        for paper_id, row in rows
        if _GRAPH_PAPER_ID.fullmatch(paper_id) and isinstance(row, dict) and row.get("title")
    }
    if origin not in papers:
        raise ConnectorError("Connected Papers did not identify the origin paper.")

    edges = graph.get("edges")
    similarity = []
    seen_edges = set()
    for edge in edges[:400] if isinstance(edges, list) else []:
        if not isinstance(edge, list) or len(edge) != 3:
            continue
        source, target, weight = edge
        if (
            isinstance(source, str) and isinstance(target, str)
            and source != target and source in papers and target in papers
            and type(weight) in {int, float} and 0 <= weight <= 1_000_000 and math.isfinite(weight)
        ):
            pair = tuple(sorted((source, target)))
            if pair in seen_edges:
                continue
            seen_edges.add(pair)
            similarity.append({
                "source": source, "target": target, "weight": weight,
                "shared_references": None, "shared_citers": None,
            })

    def ranked(field: str, relation: str) -> list[dict[str, Any]]:
        entries = graph.get(field)
        if not isinstance(entries, list):
            return []
        result: list[tuple[int, dict[str, Any]]] = []
        seen = set(papers)
        for row in entries[:100]:
            if not isinstance(row, dict) or not row.get("title"):
                continue
            paper_id = str(row.get("paper_id") or row.get("paperId") or row.get("id") or "")
            if paper_id in seen or not _GRAPH_PAPER_ID.fullmatch(paper_id):
                continue
            links = row.get(relation)
            if not isinstance(links, list):
                continue
            count = len({item for item in links if isinstance(item, str) and item in papers})
            if count:
                result.append((count, _connected_paper(paper_id, row)))
                seen.add(paper_id)
        return [
            {"work": work, "count": count}
            for count, work in sorted(result, key=lambda item: -item[0])[:25]
        ]

    prior = ranked("common_references", "local_citations")
    derivative = ranked("common_citations", "local_references")
    works = [paper for paper_id, paper in papers.items() if paper_id != origin]
    works.extend(item["work"] for item in prior + derivative)
    return works, {
        "papers": [
            {"key": paper_id, "work": paper, "origin": paper_id == origin}
            for paper_id, paper in papers.items()
        ],
        "citations": [],
        "similarity": similarity,
        "prior": prior,
        "derivative": derivative,
    }


async def fetch_connected_papers(
    paper_id: str, credential: str,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Fetch a cached or newly computed provider graph with a bounded poll."""
    if not _GRAPH_PAPER_ID.fullmatch(paper_id):
        raise ConnectorError("Connected Papers requires a Semantic Scholar paper ID.")
    if not credential:
        raise ConnectorError("Configure a Connected Papers API key before using its graph.")
    try:
        async with asyncio.timeout(55):
            while True:
                data = await _get_json(f"{_CONNECTED_PAPERS_URL}/{paper_id.lower()}", credential)
                status, graph = data.get("status"), data.get("graph_json")
                if status in {"FRESH_GRAPH", "OLD_GRAPH"} and isinstance(graph, dict):
                    return _connected_graph(graph, paper_id.lower())
                if status not in {"IN_PROGRESS", "QUEUED"}:
                    messages = {
                        "BAD_TOKEN": "Connected Papers rejected the configured API key.",
                        "OUT_OF_REQUESTS": "The Connected Papers request allowance is exhausted.",
                        "NOT_IN_DB": "Connected Papers does not have this paper.",
                        "OVERLOADED": "Connected Papers is busy. Try again later.",
                    }
                    raise ConnectorError(messages.get(str(status), "Connected Papers did not return a graph."))
                await asyncio.sleep(1)
    except TimeoutError as exc:
        raise ConnectorError("Connected Papers is still building this graph. Try again shortly.") from exc

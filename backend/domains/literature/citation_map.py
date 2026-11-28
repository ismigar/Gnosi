"""Summarize a bounded set of observed citation relations."""

from collections.abc import Awaitable, Callable
from typing import Any

from collections import Counter, defaultdict
from itertools import combinations

from backend.services.literature_models import deterministic_key, normalize_arxiv, normalize_doi, normalize_pmcid, normalize_pmid


Work = dict[str, Any]
Citation = tuple[str, str]
Discover = Callable[[list[Work], str, int, str], Awaitable[list[Work]]]


def aliases(work: Work) -> list[str]:
    identifiers = work.get("identifiers") or {}
    providers = identifiers.get("provider") or {}
    keys = [
        f"provider:{name}:{str(value).rsplit('/', 1)[-1]}"
        for name, value in providers.items() if name and value
    ]
    for name, normalize in (
        ("doi", normalize_doi), ("pmid", normalize_pmid),
        ("pmcid", normalize_pmcid), ("arxiv", normalize_arxiv),
    ):
        if value := normalize(identifiers.get(name)):
            keys.append(f"{name}:{value}")
    return [*keys, *filter(None, (deterministic_key(work), str(work.get("id") or "")))]


def build_map(works: dict[str, Work], mapped: set[str], origins: set[str], edges: set[Citation]) -> dict[str, Any]:
    prior: Counter[str] = Counter()
    derivative: Counter[str] = Counter()
    citing: dict[str, set[str]] = defaultdict(set)
    cited: dict[str, set[str]] = defaultdict(set)
    for source, target in edges:
        citing[target].add(source)
        cited[source].add(target)
        if source in mapped and target not in mapped:
            prior[target] += 1
        if target in mapped and source not in mapped:
            derivative[source] += 1

    def ranked(counts: Counter[str]) -> list[dict[str, Any]]:
        return [
            {"work": works[key], "count": count}
            for key, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:25]
        ]

    similarity = []
    for left, right in combinations(sorted(mapped), 2):
        shared_references = len(cited[left] & cited[right])
        shared_citers = len(citing[left] & citing[right])
        if shared_references or shared_citers:
            similarity.append({
                "source": left, "target": right,
                "shared_references": shared_references, "shared_citers": shared_citers,
            })
    return {
        "papers": [{"key": key, "origin": key in origins, "work": works[key]} for key in sorted(mapped)],
        "citations": [
            {"source": a, "target": b} for a, b in sorted(edges) if a in mapped and b in mapped
        ],
        "similarity": similarity,
        "prior": ranked(prior),
        "derivative": ranked(derivative),
    }


async def fetch_map(seeds: list[Work], discover: Discover, key: str, limit: int) -> tuple[list[Work], dict[str, Any]]:
    works: dict[str, Work] = {}
    identities: dict[str, str] = {}

    redirects: dict[str, str] = {}

    def resolve(identity: str) -> str:
        while identity in redirects:
            identity = redirects[identity]
        return identity

    def register(work: Work) -> str:
        keys = aliases(work)
        if not keys:
            return ""
        known = list(dict.fromkeys(resolve(identities[key]) for key in keys if key in identities))
        identity = known[0] if known else keys[0]
        for duplicate in known[1:]:
            redirects[duplicate] = identity
        works.setdefault(identity, work)
        identities.update({key: identity for key in keys})
        return identity

    def normalized_edges(edges: set[Citation]) -> set[Citation]:
        return {
            (source, target) for left, right in edges
            if (source := resolve(left)) != (target := resolve(right))
        }

    origins = {identity for seed in seeds if (identity := register(seed))}
    edges: set[tuple[str, str]] = set()

    async def expand(seed: str) -> None:
        work = works[seed]
        for direction in ("backward", "forward"):
            for neighbor in await discover([work], direction, limit, key):
                other = register(neighbor)
                if other and other != seed:
                    edges.add((seed, other) if direction == "backward" else (other, seed))

    for seed in sorted(origins):
        await expand(seed)
    origins = {resolve(seed) for seed in origins}
    edges = normalized_edges(edges)
    frequency = Counter(a if b in origins else b for a, b in edges if (a in origins) != (b in origins))
    related = sorted(frequency, key=lambda item: (-frequency[item], -(works[item].get("year") or 0), item))[:10]
    for item in related:
        await expand(item)
    origins = {resolve(seed) for seed in origins}
    mapped = origins | {resolve(item) for item in related}
    neighbors = [
        work for identity, work in works.items()
        if resolve(identity) == identity and identity not in origins
    ]
    return neighbors, build_map(works, mapped, origins, normalized_edges(edges))

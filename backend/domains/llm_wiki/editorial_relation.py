"""Conservative source/draft/note comparisons. Diagnostic only, never an approval."""
from __future__ import annotations

from decimal import Decimal
import re
import unicodedata

from .editorial_correspondence import correspondence
from .editorial_evidence import Row
from .reading_identity import canonical_hash

_NEG = {"no", "not", "never", "mai", "nunca"}
_NUM = re.compile(r"[+-]?\d+(?:[.,]\d+)?%?")
_WORD = re.compile(r"[+-]?\d+(?:[.,]\d+)?%?|[^\W\d_]+|[<>=±]", re.UNICODE)
_MARKER = re.compile(r"(?:\(\d+(?:, *\d+)*\)|\[\d+(?:, *\d+)*\])")
_REVIEWED = {"reformulation", "omission", "contradiction", "draft_error", "ambiguous"}


def _tokens(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFC", text).casefold())


def _opposition(left: list[str], right: list[str]) -> str:
    """Require the same proposition, not just a changed count of negatives."""
    # Normalize personal articles only around a directed, active verb.
    def actors(words: list[str]) -> list[str]:
        return [w for w in words if w not in {"la", "el", "en", "na", "va", "van"}]

    a_roles, b_roles = actors(left), actors(right)
    if (len(a_roles) == 3 and a_roles[0] != a_roles[2] and a_roles == b_roles[::-1]
            and a_roles[1] in {"helped", "ajuda", "ajudà", "ajudar", "ayudó", "precedeix", "precedes"}):
        return "roles"
    if len(left) != len(right):
        short, long = sorted((left, right), key=len)
        if len(short) >= 2 and not (_NEG | {"només", "sols", "only", "solo", "tots", "all"}).intersection(short):
            for i, word in enumerate(long):
                if word in _NEG and long[:i] + long[i+1:] == short:
                    return "polarity"
        return ""
    changes = [(a, b) for a, b in zip(left, right) if a != b]
    if (len(changes) == 1 and len(left) >= 3 and not
            {"més", "menys", "more", "less", "mínim", "màxim", "least", "most", "fins", ">", "<",
             "aproximadament", "about", "entre", "between", "over", "under"}.intersection(left)):
        a, b = changes[0]
        if _NUM.fullmatch(a) and _NUM.fullmatch(b) and a.endswith("%") == b.endswith("%"):
            if Decimal(a.rstrip("%").replace(",", ".")) != Decimal(b.rstrip("%").replace(",", ".")):
                return "quantity"
    return ""


def _canonical(words: list[str]) -> list[str]:
    # Only interchangeable phrases with the same argument order and polarity.
    text = " ".join(words)
    for pattern, replacement in (
        (r"\b(?:a causa de|per raó de)\b", "a causa de"),
        (r"\b(?:per exemple|a tall d exemple)\b", "per exemple"),
        (r"\b(?:és a dir|en altres paraules)\b", "és a dir"),
        (r"\b(?:due to|because of)\b", "due to"),
        (r"\b(?:for instance|for example)\b", "for example"),
        (r"\b(?:por ejemplo|a modo de ejemplo)\b", "por ejemplo"),
    ):
        text = re.sub(pattern, replacement, text)
    return text.split()


def _alignment(words: list[str]) -> list[str]:
    # Compare local Spanish/Catalan phrase boundaries, retaining word order.
    return ["i" if w == "y" else "".join(ch for ch in unicodedata.normalize("NFD", w)
                                         if not unicodedata.combining(ch)) for w in words]


def _negated_phrase(left: list[str], right: list[str], source: list[list[str]]) -> str:
    """Check both alternatives around a single inserted 'no', even in a longer source."""
    short, long = sorted((left, right), key=len)
    if len(long) != len(short) + 1:
        return ""
    for i in range(2, len(long) - 1):
        if long[i] != "no" or long[:i] + long[i+1:] != short:
            continue
        def found(words: list[str]) -> bool:
            phrase = _alignment(words)
            return any(line[j:j+len(phrase)] == phrase for line in map(_alignment, source)
                       for j in range(len(line) - len(phrase) + 1))
        if short[i] in {"només", "sols", "only", "solo"} or len(short[i]) < 4:
            continue
        positive = found(short[i-2:i+1])
        negative = found(long[i-2:i+2])
        if positive != negative:
            return "draft_error" if negative == (right is long) else "contradiction"
    return ""


def _result(kind: str, reason: str) -> Row:
    return dict(kind=kind, reason=reason, origin="local")


def _coverage_relation(target: str, anchor: str, quotes: list[str], left: list[str], right: list[str],
                       coverage: str, context: str | None) -> Row:
    if _canonical(left) == _canonical(right) and min(len(left), len(right)) >= 2:
        return _result("reformulation", "equivalent_wording")
    if coverage in {"missing", "partial"}:
        return _result("omission", coverage)
    match = (correspondence(target, anchor, quotes) if context is None else
             correspondence(target, anchor, [context], quote=quotes[0]))
    if match:
        return _result(*match)
    if coverage == "present":
        return _result("possible_reformulation", "model_coverage")
    # A translated term inside an otherwise unchanged sentence is a
    # reformulation candidate only. Do not waive numerical or modal changes.
    if len(left) >= 10 and len(right) >= 10:
        prefix = 0
        while prefix < min(len(left), len(right)) and left[prefix] == right[prefix]:
            prefix += 1
        suffix = 0
        while suffix < min(len(left), len(right)) - prefix and left[-1-suffix] == right[-1-suffix]:
            suffix += 1
        changed = left[prefix:len(left)-suffix] + right[prefix:len(right)-suffix]
        if (prefix and suffix and prefix + suffix >= max(len(left), len(right)) - 3
                and all(w.isalpha() for w in changed)
                and not (_NEG | {"pot", "podria", "sempre", "només", "sense", "may", "might", "always"}
                         ).intersection(changed)
                and re.search(r'[“«"][^”»"]+[”»"]', target)):
            return _result("possible_reformulation", "term_in_context")
    if len(right) >= 2 and left[:len(right)] == right and len(left) > len(right):
        return _result("possible_omission", "shorter_excerpt")
    # A model's opposition label without even one shared content stem
    # warrants a search for missing evidence, never automatic clearance.
    if coverage == "contradiction":
        def stems(words: list[str]) -> set[str]:
            return {w[:5] for w in _alignment(words) if len(w) >= 5}
        if len(stems(left)) >= 3 and not stems(left).intersection(stems(right)):
            return _result("possible_omission", "different_subject")
    if not set(left).intersection(right):
        return _result("possible_omission", "unrelated_excerpt")
    return _result("ambiguous", "no_demonstrated_opposition")


def relation(target: str, anchor: str, quotes: list[str], *, coverage: str = "", support: str = "",
             context: str | None = None) -> Row:
    """Keep uncertainty explicit when a selected excerpt cannot settle the relation."""
    if _MARKER.fullmatch(target.strip()):
        return _result("marker", "standalone_index")
    if support and support != "supported":
        return _result("unverified", "source_" + support)
    left, right = _tokens(target), _tokens(anchor)
    if not left or not quotes:
        return _result("unverified", "no_source")
    if not right:
        return _result("omission" if coverage == "missing" else "unverified", "no_excerpt")
    source = [_tokens(s) for q in quotes for s in re.split(r"(?<=[.!?])\s+", q)]
    if target.strip() == anchor.strip():
        return _result("literal", "exact")
    if re.search(r"[?¿≤≥≠≈<>±=−/]|\b(?:at least|at most|com a mínim|com a màxim)\b",
                 target + " " + anchor, re.I):
        # A partial excerpt remains incomplete even when it contains a
        # fraction, bound or question. It cannot prove opposition.
        if coverage in {"missing", "partial"} and support == "supported":
            return _result("omission", coverage)
        return _result("ambiguous", "question_or_bound")
    if side := _negated_phrase(left, right, source):
        return _result(side, "source_polarity")
    opposed = _opposition(left, right)
    if opposed:
        if (left in source) != (right in source):
            return _result("contradiction" if left in source else "draft_error", opposed)
        if (support == "supported" and coverage == "contradiction"
                and left not in source and right not in source):
            return _result("contradiction", "source_checked_" + opposed)
        return _result("ambiguous", "unresolved_" + opposed)
    return _coverage_relation(target, anchor, quotes, left, right, coverage, context)


def adjudicate(target: str, note: str, anchor: str, quote: str, context: str,
               coverage: str, support: str, reviewed: dict[str, Row]) -> Row:
    """Reuse an editorial finding only for an identical, source-bound comparison."""
    if not quote.strip() or quote not in context or anchor not in note:
        raise ValueError("Unbound evidence")
    key = canonical_hash([target, note, anchor, quote, context, coverage, support])
    finding = reviewed.get(key)
    if finding is None:
        return relation(target, anchor, [quote], coverage=coverage, support=support, context=context)
    if finding["kind"] not in _REVIEWED or not str(finding["reason"]).strip():
        raise ValueError("Invalid editorial finding")
    return dict(kind=finding["kind"], reason=finding["reason"], origin="reviewed", key=key)

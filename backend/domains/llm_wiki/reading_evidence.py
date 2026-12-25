"""Source-local constraints shared by the reader and offline evidence replay."""

import re
import unicodedata


def symbolic(text: str, line: str) -> bool:
    # A tilde can interrupt a scanned word. Require the complete stem
    # independently in the claim; never transform numerical expressions.
    if not any(ch.isnumeric() for ch in line + text) and "~" not in line:

        def joined(m: re.Match[str]) -> str:
            word = m[1] + m[2]
            if re.search(r"\b" + re.escape(word[:-1]) + r"[a-zà-ÿ]\b", line, re.I):
                return word
            return m[0]

        text = re.sub(r"\b([a-zà-ÿ]{3,})~ +([a-zà-ÿ]{4,})\b", joined, text)

    return any(unicodedata.category(c) == "Sm" for c in unicodedata.normalize("NFKC", text))


def age_pairs(text: str) -> list[tuple[str | None, ...]]:
    """Keep ordered endpoints and the associated percentage together."""
    pairs = []
    for hit in re.finditer(r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*%", text):
        rest = text[hit.end() :].split("%", 1)[0][:90]
        group = re.match(
            r"\s*(?:de (?:les persones|los comprendidos|los que tienen)|dels|de los que tienen)\s+(?:(?:entre|de) (\d+) (?:a|y|i) (\d+)|(?:majors de|más de) (\d+)) (?:anys|años)\b",
            rest,
        )
        if group:
            pairs.append((hit[1].replace(",", "."), *group.groups()))
    return pairs


def evidence_conflict(claim: str, quotes: list[str]) -> bool:
    """Never infer equivalent operators or reassign a rate to a different cohort."""
    if not quotes or claim in quotes:
        return False
    pairs = age_pairs(claim)
    if pairs:
        available = {pair for quote in quotes for pair in age_pairs(quote)}
        if any(pair not in available for pair in pairs):
            return True
    # Compare complete mathematical statements. Ignore prose-only decoration.
    for part in re.split(r"(?<=[.!?])\s+|\n+", claim):
        if not any(c.isnumeric() for c in part) or not symbolic(part, part):
            continue
        if not re.search(
            r"[<>=≤≥≠≪≫≦≧]|[\u223c-\u22bf\u22d0-\u22ed\u2a66-\u2aff]", unicodedata.normalize("NFKC", part)
        ):
            continue
        text = part.strip()
        if text.startswith("“") and text.endswith("”"):
            text = text[1:-1]
        elif text.startswith("“") and text.endswith("”."):
            text = text[1:-2] + "."
        if not any(text in re.split(r"(?<=[.!?])\s+|\n+", q) for q in quotes):
            return True
    return False


def search_text(text: str) -> str:
    """Search only. Quotes, positions and mathematical exponents stay original."""
    text = re.sub(
        r"([A-Z])/([a-z]\.sc/)+(?:[a-z]\.sc)",
        lambda m: m[1] + "".join(re.findall(r"/([a-z])\.sc", m[0])),
        text,
    )
    text = re.sub(r"(?<=[a-zà-ÿ])(?:\s*-\s+|\xad\s*|\x02|~\s+)(?=[a-zà-ÿ])", "", text)
    return " ".join(
        "".join(
            unicodedata.normalize("NFKC", c) if c in "ﬀﬁﬂﬃﬄ" else c if c != "\0" else " "
            for c in text
        ).split()
    )

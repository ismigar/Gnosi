"""Lossless evidence lookup for private offline reading trials."""

from itertools import chain
import re
import unicodedata


from context37 import quantities, relevance
from claim_recovery37 import keys, overlap
from draft_recovery import supported
from editorial_recovery import has_explanation
from backend.domains.llm_wiki.note_language import mismatched_fields


def normal(text):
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


def split_units(lines, ids):
    """Only parse complete, distributed citation sets. Never infer a missing ID."""
    pattern = r"(?<=[.!?])\s+\((\d+(?:,\s*\d+)*)\)(?=\s|$)"
    matches = list(re.finditer(pattern, " ".join(lines)))
    if (
        len(set(ids)) < 3
        or len(matches) < 3
        or {int(n) for m in matches for n in re.findall(r"\d+", m[1])} != set(ids)
    ):
        return lines
    parts = []
    for line in lines:
        cursor = 0
        for match in re.finditer(pattern, line):
            parts.append(line[cursor : match.start()].strip())
            cursor = match.end()
        if line[cursor:].strip():
            parts.append(line[cursor:].strip())
    return parts


def ranked(line, links):
    def score(c):
        return relevance(normal(line), normal(c["quote"]))

    return sorted(links, key=score, reverse=True)


def pieces(edit, lines, neighbours):
    (page,) = edit["pages"]
    links = edit["citations"]
    body = edit["body_md"]
    for line in lines:
        for c in ranked(line, links)[:3]:
            q = c["quote"]
            if q[:-1] in body or "\0" in q or len(q) > 900:
                continue
            if not q.endswith("."):
                continue
            if len(overlap(keys(normal(line)), keys(normal(q)))) < 2:
                continue
            yield line, c
    for line in lines:
        for _, c in adjacent(edit, neighbours, line):
            if c["quote"].endswith(".") and c["quote"][:-1] not in body:
                yield line, c


def drafts(edit, lines, neighbours):
    body = edit["body_md"]
    for line, c in pieces(edit, lines, neighbours):
        text = c["quote"]
        if "“" in text or "”" in text or not text[0].isupper():
            continue
        quote = "“" + text + "”"
        for addition in [quote, line.rstrip(".") + ": " + quote, "“" + text[:-1] + "”."]:
            if (
                addition.startswith(line.rstrip(".") + ": ")
                and c != ranked(line, edit["citations"])[0]
            ):
                continue
            yield body + " " + addition, c, addition, ""
            for m in re.finditer(r"(?:^|(?<= ))“[^“”]+”\.?((?= )|$)", body):
                old = m[0]
                if "\0" not in old and (
                    len(body) + len(addition) < 1250 or len(old) < len(addition) + len(body) - 1250
                ):
                    continue
                # Keep independent quotations, even if a model would discard them.
                if old.strip("“”.") in addition or body.count(old) > 1:
                    yield body.replace(old, addition, 1), c, addition, old
    for m in re.finditer(r"“([^“”]+)”\.", body):
        if not any(c["quote"] == m[1] + "." for c in edit["citations"]):
            continue
        if any(relevance(line, m[1]) >= 3 for line in lines):
            if not m.start():
                yield body[m.end() :].strip() + " " + m[0], None, m[0], ""
                continue
            yield (
                m[0] + " " + (body[: m.start()] + body[m.end() :]).strip().replace("  ", " "),
                None,
                m[0],
                "",
            )


def proposals(edit, lines, neighbours, segments):
    seen = set()
    for body, c, addition, removed in chain(
        continuations(edit, lines, segments), drafts(edit, lines, neighbours)
    ):
        if body in seen or len(body) > 1250 or "\0" in body or body == edit["body_md"]:
            continue
        seen.add(body)
        links = edit["citations"][:]
        if c and c not in links:
            links.append(c)
        if c and c["page"] not in edit["pages"]:
            for extra, link in supplements(lines, edit, addition):
                body = body + " " + extra
                addition = addition + " " + extra
                links.append(link)
        if len(body) > 1250:
            continue
        new = dict(edit, body_md=body, citations=links, reason="Restore documented idea unit")
        if (
            has_explanation(body, links)
            and not mismatched_fields(new, "ca")
            and supported(body, links)
        ):
            yield new, addition, removed


def numeric_proof(line, links):
    """Match one span, preserving quantities, role, powers and numerical bounds."""
    context = quantities(line, [], links)
    if context["possible_references"] or re.search(r"\(\d+(?:(?:,\s*|[-–])\d+)*\)", line):
        return []

    # Do not infer symbolic equivalence, including swapped operands or bounds.
    # Require identical notation and context whenever either span is relational.
    def symbolic(text):
        # A tilde can interrupt a scanned word. Require the complete stem
        # independently in the claim; never transform numerical expressions.
        if not any(ch.isnumeric() for ch in line + text) and "~" not in line:

            def joined(m):
                word = m[1] + m[2]
                if re.search(r"\b" + re.escape(word[:-1]) + r"[a-zà-ÿ]\b", line, re.I):
                    return word
                return m[0]

            text = re.sub(r"\b([a-zà-ÿ]{3,})~ +([a-zà-ÿ]{4,})\b", joined, text)

        return any(unicodedata.category(c) == "Sm" for c in unicodedata.normalize("NFKC", text))

    def literal(text):
        text = text.strip()
        if text.startswith("“") and text.endswith("”"):
            return text[1:-1]
        if text.startswith("“") and text.endswith("”."):
            return text[1:-2] + "."
        return text

    if symbolic(line):
        return [i for i, c in enumerate(links, 1) if literal(line) == literal(c["quote"])]
    if not any(c.isnumeric() for c in line):
        return [i for i, c in enumerate(links, 1) if not symbolic(c["quote"])]

    def formulas(text):
        return re.findall(r"\d+\s*/\s*\d+(?:\s*\+\s*ε)?|\w+[⁰¹²³⁴⁵⁶⁷⁸⁹]+|\d+\s*%", text)

    def tokens(text):
        return [re.sub(r"\s", "", v) for v in formulas(text)]

    return [
        i
        for i in context["matches"]
        if not symbolic(links[i - 1]["quote"])
        and all(v in tokens(links[i - 1]["quote"]) for v in tokens(line))
        and all(pair in age_pairs(links[i - 1]["quote"]) for pair in age_pairs(line))
        and (not re.search(r"[⁰¹²³⁴⁵⁶⁷⁸⁹ε]", line) or line in links[i - 1]["quote"])
    ]


def bilingual(line, edit, ask):
    """Check individual quoted thoughts in both directions, independently of whole-note review."""
    from local_editor import request, AUDIT
    from coverage_review import compare

    for link in ranked(line, edit["citations"]):
        if link["page"] not in edit["pages"]:
            continue
        quote = link["quote"]
        if (
            not quote
            or (
                ("“" + quote.rstrip(".") + "”.") not in edit["body_md"]
                and ("“" + quote + "”") not in edit["body_md"]
            )
            or not numeric_proof(line, [link])
        ):
            continue
        if relevance(line, quote) < 2:
            continue
        if (
            ask(request(AUDIT, [[1, quote]], line)).strip() == "YES"
            and ask(compare(line, normal(quote))).strip() == "YES"
        ):
            return link
    return None


def continuations(edit, lines, segments):
    """Join only exact contiguous page edges. Keep the two physical citations."""
    (page,) = edit["pages"]
    following = segments.get(page + 1, "").lstrip()
    match = re.match(r"[a-zà-ÿ][^.!?]{1,360}[.!?](?=\s|$)", following)
    if not match:
        return
    tail = match[0]
    for c in edit["citations"]:
        q = c["quote"]
        if (
            c["page"] != page
            or not q
            or not q[0].isupper()
            or q[-1] in ".!?"
            or not segments[page].rstrip().endswith(q)
            or following.count(tail) != 1
            or not any(relevance(line, q) >= 2 for line in lines)
        ):
            continue
        if any(c.isnumeric() or c in "“”\0" for c in q + tail):
            continue
        addition = "“" + q + " " + tail.rstrip(".") + "”."
        yield edit["body_md"] + " " + addition, dict(page=page + 1, quote=tail), addition, ""


def age_pairs(text):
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


def alignment(line, links):
    """Diagnostic only. Partial matches never replace the numerical gate."""
    expected = age_pairs(line)
    if expected and len(expected) == line.count("%"):
        return [
            i
            for i, c in enumerate(links, 1)
            if all(pair in age_pairs(c["quote"]) for pair in expected)
        ]
    return numeric_proof(line, links)


def adjacent(edit, others, line):
    """Require the same two named entities on a neighbour before review."""
    names = set(re.findall(r"\b[A-ZÀ-Þ][a-zà-ÿ]{4,}", line))
    if len(names) < 2:
        return
    for other in others:
        if abs(other["pages"][0] - edit["pages"][0]) == 1:
            for c in other["citations"]:
                if c["page"] == other["pages"][0] and all(
                    n.casefold()[:-1] in "".join(c["quote"].split()).casefold() for n in names
                ):
                    yield other, c


def supplements(lines, edit, addition):
    """Recover coordinated predicates omitted from a page-edge quotation.

    Retain the whole evidence link and add explicit ellipses on both sides.
    Never abbreviate numbers or contrasts.
    """
    for line in lines:
        if "," not in line or relevance(line, addition) < 2:
            continue
        lead = line.split(",", 1)[0]
        if relevance(lead, addition) or relevance(lead, edit["body_md"]):
            continue
        for c in ranked(lead, edit["citations"]):
            q = c["quote"]
            if not relevance(lead, q):
                continue
            if re.search(
                r"\b(?:no obstante|pero|sin embargo|excepto|salvo|sino|però|but|unless)\b", q, re.I
            ):
                return
            match = re.search(
                r", (?:ya que|porque|perquè|because) ([^,.;:!?“”]{20,130}?) (?:y|i|and) ", q
            )
            if not match or not relevance(lead, match[1]) or any(t.isnumeric() for t in match[1]):
                return
            yield "“[…] " + match[1] + " […]”.", dict(c, quote=match[1])
            return

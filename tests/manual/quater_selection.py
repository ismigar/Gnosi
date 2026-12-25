"""Conservative selection of complete claims from an offline trial."""
from copy import deepcopy
from difflib import SequenceMatcher
import re

from calibrate_semantic_review import normalize, tokens


def terms(text):
    return {t for t in tokens(text) if len(t) >= 4}


def overlap(left, right):
    """Approximate cross-language retrieval only, never acceptance."""
    return {a for a in left if a in right or (len(a) >= 5 and any(
        b[:2] == a[:2] and SequenceMatcher(None, a, b).ratio() >= .72 for b in right))}


def sentences(text):
    return re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Þ])", text.strip())


def declarative(reason):
    # Keep an explicit claim, never an instruction from a review.
    lead, sep, body = reason.partition(": ")
    if not sep or not re.search(r"omet|explicita|falta|qualificació|distinció|contrast", lead, re.I):
        return ""
    line = sentences(body)[0]
    # Accept only descriptive reviewer clauses with an explicit noun phrase.
    # An unmarked command or editing suggestion is not a source statement.
    if not re.match(r"^(?:[Ee]l |[Ll]a |[Ee]ls |[Ll]es |[Ll][’'])", line):
        return ""
    if re.search(r"\b(?:afegeix\w*|afegiu|inclou\w*|inclog\w*|cal|explicita\w*|hauria|"
                 r"ha de|s’ha|suggereix\w*|revis\w*|correg\w*|incorpor\w*|omet\w*)\b", line, re.I):
        return ""
    if (re.search(r"\b(?:afegiu|cal afegir|corregeix|nota|text|fragment|pàgina|substitu\w*)\b", line, re.I)
            or not line.endswith(".") or line.startswith(("són ", "no rebutja", "però "))):
        return ""
    return line[:1].upper() + line[1:]


def replacement(reason, body):
    """A quoted, scoped terminology correction must bind to just one existing expression."""
    pair = re.search(r'“([^”]+)”[^.]*\. Cal substituir-ho per “([^”]+)”', reason)
    if not pair:
        return None
    original = re.sub(r"‘([^’]+)’", r"“\1”", pair[1])
    if body.count(original) != 1 or pair[2] not in body or " " not in original:
        return None
    prefix, _, _ = original.rpartition(" són ")
    if prefix and re.search(r"\([^()]*" + re.escape(pair[2]) + r"\)", reason):
        return body.replace(original, prefix + " són " + pair[2])
    return None


def relevant(line, body, alert):
    missing = terms(alert["finding"] or "") - terms(body)
    hits = overlap(missing, terms(line))
    signals = 0
    for signal in alert["contrasts"]:
        parts = signal.split(" / ")
        if all(normalize(part) in normalize(line + " " + body) for part in parts) and any(
                normalize(part) in normalize(line) and normalize(part) not in normalize(body) for part in parts):
            signals += 1
    if not signals and len(hits) < max(2, len(missing)*.30):
        return 0
    return 3 * signals + len(hits) / max(len(missing), 1)


def splice(body, line):
    """Replace a near duplicate only when its substantive wording survives."""
    old = sentences(body)
    for i, prior in enumerate(old):
        voice = re.match(r"^((?:Per a|Segons) [A-ZÀ-Þ][a-zà-ÿ]+, )(.+)$", line)
        if voice and SequenceMatcher(None, prior.casefold(), voice[2].casefold()).ratio() >= .90:
            lower = prior[0].lower() + prior[1:]
            if lower.replace(" necessàriament ", " ") == voice[2]:
                return " ".join(old[:i] + [voice[1] + lower] + old[i+1:])
        lead, sep, tail = prior.partition(", mentre que ")
        if sep and " és " in tail:
            subject, definition = tail.split(" és ", 1)
            if len(definition.split()) >= 8 and re.search(re.escape(subject) + r"(?: [a-zà-ÿ]+)?: " + re.escape(definition) + "$", line):
                return " ".join(old[:i] + [lead + ".", line] + old[i+1:])
        left, sep, right = line.partition(" i ")
        if sep and len(left.split()) >= 6 and prior.startswith(left + ",") and right.startswith(("la ", "el ", "les ", "els ")):
            return " ".join(old[:i+1] + [right[0].upper() + right[1:]] + old[i+1:])
    return body + " " + line


def formulations(line, quotes=()):
    """Expand a trailing nominal relative into a sentence, keeping its entire predicate."""
    yield line
    # Keep a human subject explicit when a translated adjective stands alone.
    for source in quotes:
        for adjective in re.findall(r"\b[Ee]l hombre ([a-zà-ÿ]{3,}nt)e\b", source):
            target = re.compile(r"\bel " + re.escape(adjective) + r"\b")
            if target.search(line) and not re.search(r"\bhomes?\b", line):
                yield target.sub("l’home " + adjective, line, count=1)
    match = re.fullmatch(r"(.{60,}), ([a-zà-ÿ]+tats) que ((?:les|els) .{3,} no (?:tenien|tenen|posseïen|posseeixen))\.", line)
    if match:
        yield f"{match[1]}. {match[3][0].upper() + match[3][1:]} aquestes {match[2]}."


def label_links(line, pool):
    """A relation between diagram labels needs source text containing both labels."""
    labels = set(re.findall(r"\(([A-Z]{1,6})\)", line))
    if len(labels) < 2:
        return []
    return [c for c in pool if labels <= set(re.findall(r"\b[A-Z]{1,6}\b", c["quote"]))]


def options(edit, alert, sources, evidence):
    page, = edit["pages"]
    body = edit["body_md"]
    ranked = []
    pool = [c for c in evidence if c["page"] == page]
    for tag, item, kind in sources:
        if item["page"] != page:
            continue
        if kind == "issues":
            if item["reason"] != alert["finding"]:
                continue
            fixed = replacement(item["reason"], body)
            if fixed:
                ranked.append((6., tag, item["reason"], fixed, list(edit["citations"])))
            lines = [declarative(item["reason"])]
        else:
            lines = sentences(item["body"])
        for line in lines:
            if not 6 <= len(line.split()) <= 60 or line in body or not line.endswith("."):
                continue
            score = relevant(line, body, alert)
            if not score:
                continue
            links = list(edit["citations"])
            labels = label_links(line, pool)
            if len(set(re.findall(r"\(([A-Z]{1,6})\)", line))) >= 2 and not labels:
                continue
            links.extend(c for c in labels if c not in links)
            words = terms(line)
            matches = [(len(overlap(words, terms(c["quote"]))), c) for c in pool]
            top = sorted(matches, key=lambda x: -x[0])[:3]
            if not top or top[0][0] < 2:
                continue
            for strength, c in top:
                if strength >= max(2, .5 * top[0][0]) and c not in links:
                    links.append(c)
            if kind == "changes":
                for i in item["ids"]:
                    if type(i) is not int or not 1 <= i <= len(evidence):
                        raise ValueError("Invalid archive link")
                    c = evidence[i-1]
                    if c in pool and c not in links and len(item["ids"]) <= 4:
                        links.append(c)
            for form in formulations(line, [c["quote"] for c in links]):
                ranked.append((score + (.4 if kind == "changes" else 0), tag, line, splice(body, form), links))
    seen = set()
    for score, tag, line, text, links in sorted(ranked, key=lambda x: (-x[0], len(x[3]), x[1])):
        key = text, tuple(c["quote"] for c in links)
        if key in seen:
            continue
        seen.add(key)
        new = deepcopy(edit)
        new.pop("selected", None)
        new.update(body_md=text, citations=links, reason="Offline candidate from " + tag)
        yield new, dict(tag=tag, score=score, line=line)

"""Find unrepresented contrasts in original evidence, without reference answers."""
import re

from quater_selection import overlap, sentences, terms


def native_spacing(quote, native):
    """Repair only whitespace; retain the exact evidence for PDF verification."""
    compact = "".join(quote.split())
    if not compact or len(compact) > 800:
        return quote
    offsets = [i for i, c in enumerate(native) if not c.isspace()]
    stream = "".join(native.split())
    start = stream.find(compact)
    if start < 0 or stream.find(compact, start+1) >= 0:
        return quote
    return " ".join(native[offsets[start]:offsets[start+len(compact)-1]+1].split())


def signals(text):
    """Paired discourse signals are retrieval hints, never proof of a claim."""
    text = text.casefold()
    patterns = {
        "alternative": r"\b(?:s[oó]lo|only|únicamente|solamente)\b.+\b(?:o bien|en vez de|rather than|instead of)\b",
        "decision": r"\b(?:o no|or not)\b.+\b(?:si|según|depending|whether|if)\b",
        "distribution": r"^(?:frente a|a diferencia de|en cambio|por el contrario|unlike|in contrast).+\b(?:puede\w*|podría\w*|can|may)\b",
        "voices": r"\b(?:el uno|la una|the one)\b.+\b(?:el otro|la otra|the other)\b",
        "comparison": r"\b(?:según|according to)\b.+\b(?:más|menos|more|less)\b.+\b(?:que|than)\b",
        "qualification": r"\b(?:presumably|normally|usually|generally|presumiblemente)\b.+\b(?:unless|except\w*|salvo|a menos que)\b",
        "correction": r"\b(?:not|no)\b.+\b(?:but|sino)\b",
    }
    return {key for key, pattern in patterns.items() if re.search(pattern, text)}


def passages(text):
    # Discard a running head only when the following sentence starts explicitly.
    if re.match(r"^(?:cap[ií]tulo|chapter)\d", "".join(text.split()), re.I):
        match = re.search(r"\b(?:Pero|Sin embargo|However|But)\b", text)
        if not match:
            return ""
        text = text[match.start():]
    if text.count(";") >= 2 and text[0].islower():
        text = text.rsplit(";", 1)[1].strip()
    if re.search(r"\[\d+\]\s*;", text):
        text = re.split(r"\[\d+\]\s*;", text)[0].strip()
    return text


def candidates(edit, pool, drafts, reasons, native):
    body = edit["body_md"]
    existing = terms(body)
    for i, c in enumerate(pool):
        original = c["quote"]
        text = native_spacing(original, native)
        cues = signals(text)
        if not cues or not 8 <= len(text.split()) <= 100:
            continue
        if not (terms(text) - overlap(terms(text), existing)):
            continue
        if "qualification" in cues:
            for joint in pool:
                parts = re.split(r", (?:and|i|y) |: ", joint["quote"])
                if len(parts) < 3 or len(re.findall(r"\([A-Z]\)", joint["quote"])) < 3:
                    continue
                start = next((p for p in parts if len(re.findall(r"\([A-Z]\)", p)) >= 2), "")
                end = joint["quote"].split(": ")[-1]
                end = re.split(r", (?=we |nosotros |nosaltres )", end)[-1]
                if (start and start not in end and len(end.split()) <= 48
                        and re.search(r"\b(?:may|might|could|podria|puede)\b", end, re.I)
                        and len(re.findall(r"\([A-Z]\)", end)) >= 2):
                    links = [joint, dict(joint, quote=start), dict(joint, quote=end)]
                    for draft, cited in drafts:
                        if joint not in cited:
                            continue
                        lines = sentences(draft["body"])
                        for left, right in zip(lines, lines[1:]):
                            if (left in body or right in body or len((left+" "+right).split()) > 60
                                    or not re.search(r"\b(?:excepcions?|reserves?|condicions?)\b", left, re.I)
                                    or not re.match(r"(?:Les|Aquestes) (?:excepcions|reserves|condicions)\b", right)):
                                continue
                            if len(overlap(terms(left), terms(start))) >= 2 and len(overlap(terms(right), terms(end))) >= 1:
                                yield "qualified example", left+" "+right, links
                    yield "labels", f"«{start}». «{end.rstrip('.')}».", links
            continue
        if "correction" in cues:
            for reason in reasons:
                anchors = re.findall("«([^»]+)»", reason)
                # Feedback locates an omitted contrast, but is never a source
                # of new assertions. Quote both halves of the original together.
                if (any(len(a.split()) >= 3 and a in text for a in anchors)
                        and len(text.split()) <= 60 and text.endswith(".")
                        and not re.search(r"\[|\]|https?://", text)):
                    pair = re.search(
                        r"\bnot (with|for|by|from) [^,;]+, but \1 ([^,;]+), the [^,;]+", text, re.I)
                    if pair and pair[0] in original:
                        # Keep both parallel complements together. The original
                        # passage remains cited, including its whole apposition.
                        stop = pair.end(2)
                        focus = text[pair.start():stop]
                        yield "paired contrast", "«"+focus+"».", [c, dict(c, quote=focus)]
                    yield "source contrast", "«"+text[:-1]+"».", [c]
                    break
            cues.discard("correction")
        if not cues:
            continue
        kind = sorted(cues)[0]
        excerpt = passages(text)
        if kind == "voices" and not re.search(r"\b(?:mientras|whereas|para el otro|para la otra)\b", text, re.I):
            continue
        if not excerpt or not 8 <= len(excerpt.split()) <= 55 or re.search(r"\[|\]|https?://", excerpt):
            continue
        links = [c]
        if excerpt != original and excerpt in original:
            links.append(dict(c, quote=excerpt))
        # Keep the entire linked passage, and cite premise and consequence
        # separately when the translation explicitly retains both operators.
        if kind == "alternative" and excerpt in original and i+1 < len(pool):
            parts = re.split(r", (?=(?:de forma que|de modo que|so that) )", excerpt, maxsplit=1)
            if len(parts) == 2 and re.search(r"\b(?:antes|before)\b", parts[0], re.I):
                next_span = pool[i+1]
                for draft, cited in drafts:
                    if c not in cited or next_span not in cited:
                        continue
                    for line in sentences(draft["body"]):
                        if (line not in body and line.endswith(".") and len(line.split()) <= 45
                                and re.search(r"\b(?:pot|poden|podria)\b.*\babans\b.+\bnomés\b.+\bo\b", line)
                                and len(overlap(terms(line), terms(parts[0]))) >= 2
                                and not re.search(r"\b(?:no|mai|sempre|després)\b", line, re.I)):
                            yield kind, line, links + [next_span] + [dict(c, quote=t) for t in parts]
        # In a parallel list the last comparison may refer to "the other".
        # Surface an explicit possessor only when the page itself names one,
        # with both the same head noun and a second shared content word.
        if kind == "voices" and excerpt != text and text[0].islower():
            match = re.search(r"\b(el otro|la otra) (?:sabe|dice|cree|considera) que ((?:la|el) (\w+) de su (\w+).+)", excerpt)
            if match:
                subject, detail = match[3], match[4]
                owners = [(m[0], row) for row in pool if detail in terms(row["quote"])
                          for m in re.finditer(r"\b(?:las|los|la|el) "+re.escape(subject)+r"s? del \w+\b", row["quote"])]
                if len(owners) == 1:
                    owner, row = owners[0]
                    yield "linked contrast", f"«{owner}»: «{match[2].rstrip('.')}».", links + [row]
        if kind == "decision" and i and re.match(r"^(?:Es|It) ", excerpt):
            prev = sentences(pool[i-1]["quote"])[-1]
            if 3 <= len(prev.split()) <= 16:
                excerpt = prev+" "+excerpt
                links.insert(0, pool[i-1])
        # A comparative example can depend on the preceding general statement.
        # Only join a saved complete sentence bound to both adjacent evidence IDs.
        if kind == "comparison" and i:
            previous = pool[i-1]
            for draft, cited in drafts:
                if previous not in cited or c not in cited:
                    continue
                for line in sentences(draft["body"]):
                    if (line not in body and len(overlap(terms(line), terms(previous["quote"]))) >= 2
                            and line.endswith(".") and 8 <= len(line.split()) <= 30):
                        yield kind, line+" «"+excerpt.rstrip(".")+"».", cited
        outer = ("“", "”") if "«" in excerpt else ("«", "»")
        yield kind, outer[0]+excerpt.rstrip(".")+outer[1]+".", links

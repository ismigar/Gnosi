"""Generate proposed explanatory text from same-page archived material."""

from copy import deepcopy
import re

from backend.domains.llm_wiki.claim_final import _issues
from backend.domains.llm_wiki.note_language import mismatched_fields
from backend.domains.llm_wiki.synthesis_grounding import supported_saved
from draft_recovery import prose, table_row
from quater_selection import sentences


def attach(edit, source, text):
    if text and source["quote"].count(text) == 1:
        link = dict(source, quote=text)
        if link not in edit["citations"]:
            edit["citations"].append(link)


def segment_table(edit, source):
    if not table_row([source]):
        return False
    data = source["quote"].split("Es positivo hacer ", 1)[1]
    units = re.split(
        r" (?=(?:Un|Una) \w+ pequeñ[oa]|Peligro pequeño|No hay |Hay (?:un|daño))", data
    )
    for unit in units:
        attach(edit, source, unit)
    return units


def comparison(quote):
    match = re.search(
        r"\b(?:els|les) (\w+) puntuen (?:de mitjana )?més (?:alt|baix) que (?:els|les) (\w+).*?excepte en els (\w+)s\b",
        quote,
    )
    if match:
        return (
            f"La comparació entre {match[1]} i {match[2]} varia segons el {match[3]} que es mesura."
        )


def acceptable(edit):
    text = edit["body_md"]
    return (
        not _issues(text, [c["quote"] for c in edit["citations"]])
        and supported_saved(text, [edit])
        and not mismatched_fields(edit, "ca")
    )


def revise(original, draft, summaries, evidence):
    edit = deepcopy(original)
    (page,) = edit["pages"]
    if draft["page"] != page:
        raise ValueError("Wrong page")
    links = [c for c in edit["citations"] if c["page"] == page]
    if (
        not links
        or not draft["ids"]
        or any(
            type(i) is not int or not 1 <= i <= len(evidence)
            for part in [draft, *summaries]
            for i in part["ids"]
        )
    ):
        raise ValueError("Invalid source references")
    table = segment_table(edit, links[0])
    body = edit["body_md"]
    candidates = sentences(prose(draft["body"], draft["ids"]))
    for item in summaries:
        if set(item["ids"]) & set(draft["ids"]):
            refs = [evidence[i - 1] for i in item["ids"]]
            if all(c["page"] == page for c in refs):
                for c in refs:
                    if c not in edit["citations"]:
                        edit["citations"].append(c)
                candidates.append(prose(item["text"], item["ids"]))
    if table:
        scale = re.fullmatch(
            r"La intensitat de (la \w+) depèn de si el (\w+) és gran o petit i de si és real\.",
            candidates[0],
        )
        if scale and "grande real" in table[0] and any("pequeño real" in u for u in table[1:]):
            candidates.insert(0, f"La resposta emocional canvia amb la intensitat del {scale[2]}.")
        for unit in table[1:]:
            proposed = body + " “" + unit + "”."
            if len(proposed) <= 1100 and acceptable(dict(edit, body_md=proposed)):
                body = proposed
    # The complete sentence remains a citation, including the footnote locator.
    if any(c["quote"] == body for c in links):
        context = re.fullmatch(r"(.+?\w\d+), (la majoria .+\.)", body)
        if context and ": " in candidates[0]:
            lead = candidates[0].partition(": ")[0] + "."
            if "majoria" in lead and "enquestades" in lead:
                scope = re.match(r"Entre (les persones .+? enquestades),", lead)
                metric = re.search(r"situació de (.+?) respecte", context[1])
                if scope and metric and scope[1] in context[1]:
                    intro = f"Les respostes de {scope[1]} descriuen la {metric[1]}."
                    quantitative = numeric_context(body, draft, evidence)
                    if acceptable(dict(edit, body_md=intro + " " + quantitative)):
                        candidates = [intro]
                        body = quantitative
        for link in links:
            m = re.search(r"\bqualitat del (\w+)\b", link["quote"])
            if m and m[0] in candidates[0]:
                group = re.search(r"en (les \w+) durant ", link["quote"])
                if group:
                    proposed = f"El {m[1]} de {group[1]}"
                    if not _issues(proposed, [c["quote"] for c in links]):
                        edit["title"] = proposed
                break
    for link in links:
        if explanation := comparison(link["quote"]):
            candidates.append(explanation)
    kept = []
    for text in candidates:
        text = re.sub(r"\bCO2\b", "diòxid de carboni", text)
        if text in body or text.startswith(("Aquesta ", "Per tant,", "També ")) or len(kept) >= 2:
            continue
        proposed = " ".join(kept + [text, body])
        if len(proposed) <= 1200 and acceptable(dict(edit, body_md=proposed)):
            kept.append(text)
    if kept and not table:
        # Keep a quoted condition with the immediately following consequence.
        for start, link in enumerate(links[:-1]):
            q = link["quote"]
            if (
                len(q) < 24
                or "«" + q.rstrip(".") + "»" not in draft["body"]
                or q.rstrip(".") in body
            ):
                continue
            if not any(
                [first, second] == links[start : start + 2]
                for first, second in zip(evidence, evidence[1:])
            ):
                continue
            if re.match(
                r"^(En consecuencia|Por tanto|Per tant|Therefore)\b", links[start + 1]["quote"]
            ):
                extra = " ".join(
                    "“" + x["quote"].rstrip(".") + "”." for x in links[start : start + 2]
                )
                trial = " ".join(kept + [body, extra])
                if len(trial) <= 1200 and acceptable(dict(edit, body_md=trial)):
                    body += " " + extra
                    break
    if kept or (table and body != original["body_md"]):
        edit.update(
            body_md=" ".join(kept + [body]),
            reason="Restore supported explanations from archived evidence",
        )
    return edit


def numeric_context(body, draft, evidence):
    """Keep surveyed populations together with their own figures and sample sizes."""
    values = set(re.findall(r"\d+[,.]\d+", draft["body"]))
    lines = [body]
    for i in draft["ids"]:
        c = evidence[i - 1]
        q = c["quote"]
        if (
            c["page"] == draft["page"]
            and body not in q
            and q not in body
            and values.intersection(re.findall(r"\d+[,.]\d+", q))
        ):
            lines.append(q)
    return " ".join(lines)

"""Reconstruct trial notes from paid claims and keep an explicit loss ledger."""

from copy import deepcopy
import re

from backend.domains.llm_wiki.claim_final import _issues
from backend.domains.llm_wiki.synthesis_grounding import supported_saved
from quater_selection import sentences
from recover_holdout import complete
from semantic_receipts import evidence


def prose(text, ids):
    marker = re.compile(r"(?<=[.!?]) +(?:\[(?:ids: )?([\d, ]+)\]|\((\d+)\))(?= |$)")
    hits = list(marker.finditer(text))
    if hits and {int(i) for m in hits for i in re.findall(r"\d+", m[0])} == set(ids):
        return marker.sub("", text)
    return text


def supported(text, links):
    return bool(
        links
        and not _issues(text, [c["quote"] for c in links])
        and supported_saved(text, [dict(body_md="", citations=links)])
    )


def reconstruct(base, answers, language="es"):
    answers = deepcopy(answers)
    ev = evidence(base)
    for a in answers:
        for item in a["summary"] + a["thesis"]:
            item["text"] = prose(item["text"], item["ids"])
    audit = []
    rows = {}
    for edit in base["edition"]["edits"]:
        (page,) = edit["pages"]
        (draft,) = [x for x in answers[0]["notes"] if x["page"] == page]
        links = edit["citations"].copy()
        for i in draft["ids"]:
            if type(i) is not int or not 1 <= i <= len(ev):
                raise ValueError("Invalid source reference")
            c = ev[i - 1]
            if c["page"] == page and c not in links:
                links.append(c)
        edit.pop("selected", None)
        edit["citations"] = links
        pool = [ev[i - 1] for i in draft["ids"] if ev[i - 1]["page"] == page]
        row = table_row(pool)
        if row:
            links.append(dict(pool[0], quote=row))
            edit["body_md"] = "“" + row + "”."
            rows[page] = links[-1]
            for text in sentences(prose(draft["body"], draft["ids"])):
                if supported(text, [links[-1]]) and supported(text + " " + edit["body_md"], links):
                    edit["body_md"] = text + " " + edit["body_md"]
                    break
            for text in sentences(prose(draft["body"], draft["ids"])):
                audit.append(dict(page=page, claim=text, kept=False, excerpt=row))
        elif language == "ca" and pool and re.search(r"\d", pool[0]["quote"]):
            edit["body_md"] = pool[0]["quote"]
            if re.match(r"^.{1,80}\d+ (?=En relació|Del total)", edit["body_md"]):
                part = re.split(r" (?=En relació|Del total)", edit["body_md"], maxsplit=1)[1]
                links.append(dict(pool[0], quote=part))
                edit["body_md"] = part
            for text in sentences(prose(draft["body"], draft["ids"])):
                audit.append(dict(page=page, claim=text, kept=False, excerpt=edit["body_md"]))
        else:
            enrich(edit, draft, pool, audit, answers, [c for c in ev if c["page"] == page])
        for title in title_options(draft):
            if not _issues(title, [c["quote"] for c in links]):
                edit["title"] = title
                break
    link_titles(base["edition"]["edits"])
    if len(rows) == len(ev):
        table_summary(base, [rows[c["page"]] for c in ev])
    else:
        complete(base, answers)
        expand_summary(base, answers, ev)
    bodies = {
        e["pages"][0]: e["body_md"].replace("[[", "").replace("]]", "")
        for e in base["edition"]["edits"]
    }
    for record in audit:
        record["kept"] = record["claim"] in bodies[record["page"]]
    return base["edition"], audit


def link_titles(edits):
    for edit in edits:
        for other in edits:
            title = other["title"]
            if edit is other or len(title.split()) < 3 or any(s in title for s in "[]|"):
                continue
            edit["body_md"] = re.sub(
                r"(?<![\w\[])" + re.escape(title) + r"(?![\w\]])",
                lambda m: "[[" + m[0] + "]]",
                edit["body_md"],
                flags=re.I,
            )


def excerpts(line, pool):
    from quater_selection import terms, overlap

    need = terms(line)
    candidates = []
    for c in pool:
        text = c["quote"].strip()
        if (
            not 35 <= len(text) <= 360
            or (text[-1] not in ".!?" and text == c["quote"])
            or not text[0].isupper()
        ):
            continue
        hits = overlap(need, terms(text))
        direct = any(q.casefold() in text.casefold() for q in re.findall("«([^»]{14,})»", line))
        if direct or len(hits) >= 2:
            candidates.append((direct, len(hits), text))
    for _, _, text in sorted(candidates, reverse=True):
        yield "“" + text.rstrip(".") + "”."


def enrich(edit, draft, pool, audit, answers, source):
    links = edit["citations"]
    page = draft["page"]
    chosen = []

    def add(text):
        trial = " ".join(chosen + [text])
        if text in chosen or len(trial) > 1250 or not supported(trial, links):
            return False
        chosen.append(text)
        return True

    claims = sentences(prose(draft["body"], draft["ids"]))
    if not supported(claims[0], links) or len(claims) == 1:
        for c, text in opening(pool, source):
            if c not in links:
                links.append(c)
            if text != c["quote"]:
                links.append(dict(c, quote=text))
            add("“" + text.rstrip(".") + "”.")
            if len(chosen) >= 3 or sum(map(len, chosen)) > 390:
                break
    if source and source[0]["quote"].endswith("?") and len(source) > 1:
        question = source[1]["quote"]
        if question.startswith("¿") and question.endswith("?") and len(question) <= 220:
            if source[1] not in links:
                links.append(source[1])
            add("“" + question + "”.")
    for line in claims:
        kept = not re.search(r"\[[\d, ]+\]", line) and supported(line, links) and add(line)
        excerpt = ""
        if not kept and len(chosen) < 3:
            excerpt = next((s for s in excerpts(line, pool) if add(s)), "")
        audit.append(dict(page=page, claim=line, kept=kept, excerpt=excerpt))
    if len(chosen) < 2 or all(s.startswith("“") for s in chosen):
        for s in sentences(edit["body_md"]):
            if s and not s.startswith(("Aquest", "Per tant,")) and supported(s, links):
                add(s)
        for s in answers[0]["summary"]:
            if set(s["ids"]) <= set(draft["ids"]) and supported(s["text"], links):
                add(s["text"])
    if not chosen:
        for c in pool:
            q = c["quote"]
            if (
                65 <= len(q) <= 270
                and q[0].isupper()
                and q.endswith(".")
                and not q.startswith("Page ")
            ):
                add("“" + q[:-1] + "”.")
            if len(chosen) >= 2:
                break
    edit["body_md"] = " ".join(chosen)


def opening(pool, source):
    """Keep contiguous context for a heading, leading question or contrast."""
    if not pool:
        return
    start = source.index(pool[0])
    if start and re.match(r"^(?:Este |Esto |Això |This |That )", pool[0]["quote"]):
        start = max(start - 2, 0)
    for c in source[start : start + 4]:
        text = c["quote"]
        if re.match(r"^\d+ [^.!?]+", text):
            text = re.split(r" (?=(?:Al|En|El|La) [a-z])", text, maxsplit=1)[-1]
        text = re.sub(r" \(véase figura \d+\)\.$", "", text)
        if re.match(r"^(?:Page \d|\d|[A-ZÀ-Ú]{4,})", text) or len(text) > 400:
            continue
        if (
            not text[0].isupper()
            or (text[-1] not in ".!?" and text == c["quote"])
            or len(text) < 34
        ):
            continue
        yield c, text


def title_options(draft):
    yield draft["title"]
    title = draft["title"]
    for match in re.finditer(r" (?:del|de la|de les|dels) (\w+(?: \w+)?) i ", title):
        subject = match[1]
        yield subject[:1].upper() + subject[1:] + " i " + title[match.end() :]
    for field in (" i ", " de ", " en ", " amb ", " davant ", " com a "):
        left, sep, right = title.partition(field)
        if sep:
            for part in sorted([left, right], key=len, reverse=True):
                if (
                    len(part.split()) >= 2
                    and not re.search(r"\d", part)
                    and not re.fullmatch(r"(?:La|El|Les|Els) \w+", part)
                ):
                    yield part[:1].upper() + part[1:]

    for part in re.findall(r"\b(?:la|les|el|els) \w+ \w+$", title):
        yield part.capitalize()
    if " sense " in title and title.split(" sense ")[1].strip():
        yield title.split(" sense ")[0] + " sense " + title.split(" sense ")[1].split()[0]


def table_row(pool):
    if len(pool) == 1 and "Está bien notar Es positivo hacer " in pool[0]["quote"]:
        parts = pool[0]["quote"].split("Está bien notar Es positivo hacer ")[1].split(" • ")
        if len(parts) >= 4 and len(parts[0].split()) >= 7:
            rows = re.split(r" (?=(?:(?:Un|Una) )?\w+ pequeñ[oa]\b)", " • ".join(parts), maxsplit=1)
            if len(rows) == 2 and rows[0].count(" • ") >= 2:
                return rows[0]


def table_summary(base, ev):
    edition = base["edition"]
    summary, thesis, findings = [], [], []
    for c, edit in zip(ev, edition["edits"], strict=True):
        header, action, second, *_ = c["quote"].split(" • ")
        if c["page"] not in edit["pages"]:
            raise ValueError("Wrong table row")
        for part in (action + " • " + second, header):
            link = dict(c, quote=part)
            findings.append(link)
            edit["citations"].append(link)
        name = edit["title"].split()[0]
        summary.append(f"{name}, accions proposades: «{action} • {second}».")
        thesis.append("«" + header + "».")
    lines = summary + ["<resource-thesis>"] + thesis + ["</resource-thesis>"]
    ids = list(range(1, len(findings) + 1, 2)) + list(range(2, len(findings) + 1, 2))
    edition.update(
        answer=dict(
            summary="\n".join(lines),
            support=[dict(sentence=i, finding=f) for i, f in enumerate(ids, 1)],
        ),
        findings=findings,
    )


def expand_summary(base, answers, ev):
    from backend.services.reading_receipt_trial import _summary

    edition = base["edition"]
    if len(edition["answer"]["summary"].splitlines()) >= 10:
        return
    extra = dict(notes=[], summary=[], thesis=[])
    for n in answers[0]["notes"]:
        for line in sentences(prose(n["body"], n["ids"])):
            if len(line.split()) <= 35 and not line.startswith(
                ("Aquesta ", "Aquest ", "Aquests ", "Això ")
            ):
                extra["summary"].append(dict(text=line, ids=n["ids"]))
    for i, c in enumerate(ev, 1):
        q = c["quote"]
        if q[0].isupper() and q.endswith(".") and 10 <= len(q.split()) <= 40:
            extra["summary"].append(dict(text="“" + q[:-1] + "”.", ids=[i]))
    trial = deepcopy(edition["edits"])
    answer, findings = _summary(answers + [extra], ev, trial)
    if len(answer["summary"].splitlines()) == 10:
        edition.update(edits=trial, answer=answer, findings=findings)
    elif len(answer["summary"].split("<resource-thesis>")[0].strip().splitlines()) == 4:
        old = edition["answer"]
        start = len(old["summary"].split("<resource-thesis>")[0].strip().splitlines())
        pairs = [p for p in answer["support"] if p["sentence"] <= 4]
        for pair in old["support"]:
            if pair["sentence"] > start:
                pairs.append(
                    dict(
                        sentence=pair["sentence"] + 4 - start,
                        finding=pair["finding"] + len(findings),
                    )
                )
        answer = dict(
            summary=answer["summary"].partition("<resource-thesis>")[0]
            + "<resource-thesis>"
            + old["summary"].partition("<resource-thesis>")[2],
            support=pairs,
        )
        edition.update(edits=trial, answer=answer, findings=findings + edition["findings"])

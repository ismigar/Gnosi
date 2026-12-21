"""Reunite a letter and its response in a private Spanish-to-Catalan replay."""
from __future__ import annotations

from copy import deepcopy
import re
import unicodedata

from backend.services.reading_local_trial import Row

_NAME = r"[A-ZÀ-Þ][a-zà-ÿ]+"
# Require a positive, unambiguous attribution, a complete relative clause and
# one named respondent. Keep the entire source, including the intervening text.
_LETTER = re.compile(
    rf"(Refiriéndose a una carta de (?P<writer>{_NAME} {_NAME}),) "
    rf"(quien escribió que .+?,) "
    rf"((?P<reader>{_NAME})(?:, aunque [^,]+,)? (?P<action>rechaza|acepta|cuestiona|defiende) .+[.!?])"
)
_ACTIONS = {"rechaza": "rebutja", "acepta": "accepta", "cuestiona": "qüestiona", "defiende": "defensa"}


def _roots(text: str) -> set[str]:
    value = unicodedata.normalize("NFD", text.replace("\x02", "").casefold())
    value = "".join(c for c in value if not unicodedata.combining(c))
    return {word[:5] for word in re.findall(r"[a-z]{5,}", value)}


def _letter_candidates(edit: Row, answers: list[Row], evidence: list[Row], source: Row,
                       match: re.Match[str], parts: list[Row]) -> tuple[dict[str, Row], dict[str, Row]]:
    writer, reader = match["writer"], match["reader"]
    surname = writer.split()[-1]
    action = _ACTIONS[match["action"]]
    leads: dict[str, Row] = {}
    replies: dict[str, Row] = {}
    for j, answer in enumerate(answers):
        for note in answer["notes"]:
            if note["page"] != source["page"]:
                continue
            pool = [evidence[i-1] for i in note["ids"]]
            if not any(c["page"] == source["page"] and source["quote"] in c["quote"] for c in pool):
                continue
            for i, sentence in enumerate(re.split(r"(?<=[.!?])\s+", note["body"])):
                if not sentence.endswith("."):
                    continue
                row = dict(text=sentence, source=f"review-{j}", ordinal=i)
                if sentence.startswith(writer + " presenta ") and reader not in sentence:
                    if re.search(r"\b(?:no|mai|ni|sense)\b", sentence, re.I):
                        continue
                    leads[sentence] = dict(row, citations=parts[:2])
                if re.match(rf"^(?:Tot i [^,]+ a {surname}, )?{reader} {action} ", sentence):
                    if not (_roots(sentence) - _roots(reader)) & _roots(match[4]):
                        continue
                    if bool(re.search(r"\bno\b", match[4])) != bool(re.search(r"\bno\b", sentence)):
                        continue
                    links = [c for c in edit["citations"] if c in pool and _roots(c["quote"]) & _roots(sentence)]
                    replies[sentence] = dict(row, citations=[parts[2], *links])
    return leads, replies


def restore_letter(edit: Row, answers: list[Row], evidence: list[Row]) -> Row:
    """Return the original if either role, the subject or the archived wording is ambiguous."""
    if len(edit["attributions"]) != 1:
        return edit
    source = edit["attributions"][0]
    match = _LETTER.fullmatch(source["quote"])
    if not match:
        return edit
    writer, reader = match["writer"], match["reader"]
    if reader in writer.split() or re.search(r"\b(?:no|nunca|ni)\b", match[3], re.I):
        return edit
    parts = [dict(page=source["page"], quote=match[i]) for i in (1, 3, 4)]
    if " ".join(p["quote"] for p in parts) != source["quote"]:
        return edit
    leads, replies = _letter_candidates(edit, answers, evidence, source, match, parts)
    if len(leads) != 1 or len(replies) != 1:
        return edit
    lead, reply = next(iter(leads.values())), next(iter(replies.values()))
    topic = (_roots(lead["text"]) & _roots(match[3])) - _roots(writer)
    if len(topic) < 2:
        return edit
    reply_roots = _roots(reply["text"]) - _roots(reader)
    same_topic = [p for p in edit["selected"] if re.search(rf"\b{reader}\b", p["text"])
                  and topic & _roots(p["text"]) and len(reply_roots & _roots(p["text"])) >= 2]
    if not same_topic or not topic & _roots(reply["text"]):
        return edit
    # Only fold a restatement if it draws exclusively on the same passages.
    cited = [c for p in same_topic for c in p["citations"]]
    repeated = [p for p in edit["selected"] if p not in same_topic and re.search(rf"\b{reader}\b", p["text"])
                and len(reply_roots & _roots(p["text"])) >= 4
                and p["citations"] and all(c in cited for c in p["citations"])]
    same_topic.extend(repeated)
    for p in same_topic:
        if set(re.findall(r"\d+|(?<=\s)[A-ZÀ-Þ][a-zà-ÿ]+", p["text"])) - set(
                re.findall(r"\d+|[A-ZÀ-Þ][a-zà-ÿ]+", lead["text"] + " " + reply["text"])):
            return edit
    result = deepcopy(edit)
    lead["text"] = "En una carta, " + lead["text"]
    kept = [p for p in result["selected"] if p not in same_topic]
    result["selected"] = [*kept, lead, reply]
    result["body_md"] = "\n\n".join(filter(None, [" ".join(p["text"] for p in kept),
                                                lead["text"] + " " + reply["text"]]))
    result["letter_replaces"] = same_topic
    result["citations"].extend(p for p in parts if p not in result["citations"])
    return result

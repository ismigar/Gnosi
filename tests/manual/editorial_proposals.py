"""Generate bounded proposals from archived feedback. Never decide their validity."""
import re

from quater_selection import sentences, terms, overlap, declarative


def capital(text):
    return text[:1].upper() + text[1:]


def proposal(body, finding, source):
    lines = re.split(r"(?<=[.!?]) (?=[A-ZÀ-Þ“«])", body)
    # The reviewer supplies the speaker and a separate interpretation.
    voice = re.fullmatch(r"Atribuïu «([^»]+)» a (.+?) i distingiu .+? de la interpretació (del .+?): és aquest qui (.+)", finding)
    if voice:
        quote, speaker, role, reading = voice.groups()
        matches = [s for s in lines if s.startswith("L’expressió «") and
                   len(overlap(terms(quote), terms(s))) >= 2]
        if not matches or len({s.split("»")[0] for s in matches}) != 1:
            return
        old = matches[0]
        gloss = "El " + role.removeprefix("del ") + " " + reading
        lines = [s for s in lines if s not in matches[1:]]
        lines[lines.index(old)] = f"{speaker} diu «{quote}». {gloss} {old}"
    elif finding.startswith("Limita l’atribució a "):
        limit, claim = re.split(r"(?<=\.) ", finding, maxsplit=1)
        quote = limit.split("«")[-1]
        if body.count("«" + quote[:-1]) != 1 or not claim.startswith("«"):
            return
        before, sep, after = body.partition(quote[:-1] + " i ")
        if sep and "." in after:
            return before + quote + " " + claim.split(", no ")[0].rstrip(".") + "." + after[after.index(".")+1:]
    elif finding.startswith("La frase «") and "…" in finding:
        start = finding.split("«")[1].split("…")[0]
        if body.count("; " + start) != 1:
            return
        before, _, after = body.partition("; " + start)
        return before + ". " + sentences(finding)[1] + after[after.index(".")+1:]
    elif "Preciseu també que " in finding:
        contrast, detail = finding.split(" Preciseu també que ")
        hits = [s for s in lines if " no " in s and ", sinó " in s and terms(s) & terms(contrast)]
        if len(hits) != 1:
            return
        lines[lines.index(hits[0])] = contrast + " " + capital(detail)
    elif finding.startswith("Cal precisar que "):
        lines.append(capital(finding.split(": «")[0].removeprefix("Cal precisar que ")).rstrip(".") + ".")
    elif ": cal dir que " in finding:
        lines.append(capital(finding.split(": cal dir que ")[1]))
    elif "Només en aquest passatge " in finding:
        # Replace a generalization only if the bounded assertion has a unique match.
        scope = sentences(finding)[-1]
        hits = [s for s in lines if len(terms(s) & terms(scope)) >= 2]
        if len(hits) != 1:
            return
        matches = anchors(scope, source)
        if not matches:
            return
        text = min((dict(source)[i] for i in matches), key=len)
        first = anchors(finding.removesuffix(scope).strip(), source)
        if not first:
            return
        example = re.sub(r"\s*\[\d+\]\s*\.?$", "", dict(source)[first[0]])
        lines[lines.index(hits[0])] = "“" + example.rstrip(".") + "”. “" + text.rstrip(".") + "”."
    elif re.match(r"^L[’'].+ no són només .+: ", finding):
        lines.append(finding)
    elif declarative(finding):
        lines.append(declarative(finding))
    else:
        return
    return " ".join(lines)


def anchors(finding, source):
    scored = [(len(overlap(terms(finding), terms(line))), i) for i, line in source]
    ranked = [i for score, i in sorted(scored, reverse=True)[:3] if score >= 2]
    for part in sentences(finding):
        if part != finding:
            for i in anchors(part, source):
                if i not in ranked:
                    ranked.append(i)
    return ranked

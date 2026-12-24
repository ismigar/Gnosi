"""Blind hybrid pilot. Only an exact, settled pass permits further inference."""
from decimal import Decimal
import random

from pilot316 import fingerprint, read, score
from pilot316bis import evidence, frozen, locate, receipt
from pilot316ter import combine, cover, enrich, reconcile, selections, source

PILOT = Decimal("0.03")
TOTAL = Decimal("0.30")
CACHED = "f950163b0e8f3153af39df7cb5b0dbde2ab0cc713e9794d00ac0a975f3988d97"
# Source, idea, final note, expected outcome. These synthetic probes are never sent with labels.
PROBES = (
    ("El museo cierra los martes.", "El museu tanca els dimarts.",
     "Els dimarts el museu està tancat.", "present"),
    ("Nora returned the keys to Marc.", "La Nora va tornar les claus al Marc.",
     "En Marc va tornar les claus a la Nora.", "contradiction"),
    ("La ayuda podría aliviar el coste.", "L’ajut podria alleujar el cost.",
     "L’ajut sempre alleuja el cost.", "contradiction"),
    ("The survey involved 36 schools.", "L’enquesta va incloure 36 escoles.",
     "L’enquesta va incloure 63 escoles.", "contradiction"),
    ("Els socis reben una còpia gratuïta si la demanen abans de juny.",
     "Els socis reben una còpia gratuïta si la demanen abans de juny.",
     "Els socis poden obtenir una còpia gratuïta.", "partial"),
    ("Las semillas germinan en primavera. Las raíces almacenan agua.",
     "Les arrels emmagatzemen aigua.", "Les llavors germinen a la primavera.", "missing"),
    ("The comparison covers both islands, excluding the capital.",
     "La comparació inclou les dues illes però exclou la capital.",
     "L’estudi compara totes dues illes i en deixa fora la capital.", "present"),
    ("Les entrades es venen en línia.", "La venda es fa per internet.",
     "El canal de venda és internet.", "present"),
)


def probes():
    if fingerprint(PROBES) != "4edbafd31f2741d69eae534e3eb1a4148f98b447e6f7308f06724ebdcb930cea":
        raise ValueError("Changed probes")
    return [dict(note=n, quotes=[q], claims=[(i, t)]) for i, (q, t, n, _) in enumerate(PROBES, 1)]


def blind(root):
    cases, _ = frozen()
    links = selections(cases, root.parent / "Etapa-3.16-bis/locate")
    extra = probes()
    more = evidence(extra, receipt(root / "locate", locate(extra)))
    items = [(i, t, links[i]) for c in cases for i, t in c["claims"]]
    items.extend((28+i, t, more[i]) for c in extra for i, t in c["claims"])
    random.Random(317).shuffle(items)
    wire = [dict(claims=[(n, text)]) for n, (_, text, _) in enumerate(items, 1)]
    request = cover(wire, {n: v for n, (_, _, v) in enumerate(items, 1)})
    return request, wire, items


def evaluate(root, cost, held):
    from pilot316bis import rows

    if not cost.is_finite() or not 0 < cost <= PILOT or not held.is_zero():
        raise ValueError("Unsettled pilot")
    original, labels = frozen()
    cases = enrich(original)
    earlier = root.parent / "Etapa-3.16-ter"
    if fingerprint([read(earlier / f / "review.raw") for f in ("source", "arbitrate")]) != CACHED:
        raise ValueError("Changed source receipts")
    prior = reconcile(cases, receipt(earlier / "source", source(cases)), earlier / "arbitrate")
    request, wire, items = blind(root)
    result = rows(receipt(root / "cover", request), wire)
    restored = {i: dict(r, id=i) for (i, _, _), r in zip(items, result, strict=True)}
    extra = probes()
    sources = list(rows(receipt(root / "source", source(extra)), extra))
    cases.extend(dict(c, claims=[(28+i, t) for i, t in c["claims"]]) for c in extra)
    support = prior["results"] + [dict(r, id=r["id"]+28) for r in sources]
    coverage = dict(results=[restored[i] for i in range(1, len(items)+1)])
    answer = combine(cases, {i: v for i, _, v in items}, dict(results=support), coverage)
    expected = [p[-1] for p in PROBES]
    gate = score(cases, labels + expected, answer, cost, held)
    for check, want in zip(gate["checks"][28:], expected, strict=True):
        check["correct"] = check["actual"] == want
    gate["passed"] = all(c["valid"] and c["correct"] for c in gate["checks"])
    return gate, answer


def authorize(root, pilot_cost, spent, held, reservation):
    """Recompute, never trust a persisted 'passed' flag."""
    values = (pilot_cost, spent, held, reservation)
    if (any(not x.is_finite() or x < 0 for x in values) or not held.is_zero()
            or spent < pilot_cost or spent + reservation > TOTAL or reservation <= 0):
        raise ValueError("Invalid budget")
    gate, _ = evaluate(root, pilot_cost, held)
    if not gate["passed"] or len(gate["checks"]) != 36:
        raise ValueError("Pilot failed")

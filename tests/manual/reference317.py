"""Offline amendment layer for the frozen reference inventory, never an approval."""
from collections import defaultdict

from batch317 import dossiers, fingerprint, read

FINDINGS = "df655f93f550c05fa312b089c8537edc7a672f6048a502b3b92e848578da986d"
ARBITRATION = "9dc9f36e8c7c1aa8dfb6501d0c3b08366df44e16e96f15c6c930bc458e0ece9a"


def amend(text, patch, citations):
    if (patch["before"] != fingerprint(text) or not patch["after"].strip()
            or patch["after"].strip() == text.strip() or not patch["evidence"]
            or any(not q.strip() or q not in citations for q in patch["evidence"])):
        raise ValueError("Unbound correction")
    return patch["after"]


def audit(root, changes):
    findings = read(root / "findings.json")
    decisions = read(root / "arbitration.json")
    if fingerprint(findings) != FINDINGS or fingerprint(decisions) != ARBITRATION:
        raise ValueError("Changed evidence")
    groups = defaultdict(list)
    for r in findings:
        groups[r["reading"], r["idea"]].append(r)
    required = {r["idea"] for r in findings if r["verdict"] == "contradiction"
                and decisions[r["warning"]]["verdict"] == "idea_error"}
    if set(changes) != required or len(required) != 3:
        raise ValueError("Incomplete arbitration")
    inventory = {}
    for (key, uid), group in groups.items():
        text, = {r["text"] for r in group}
        support = {r["verdict"] for r in group}
        status = "insufficient" if support & {"marker", "uncertain", "unsupported"} else "source_supported"
        if uid in changes:
            row, = [r for r in group if r["verdict"] == "contradiction"]
            packet = read(root / "Revalidated" / (key + ".json"))
            note = packet["checks"]["notes"][row["pos"]]
            text = amend(text, changes[uid], [q["quote"] for q in note["citations"]])
            status = "corrected"
        inventory[key, uid] = dict(text=text, status=status, previous=fingerprint(group[0]["text"]))
    cases = dossiers(root)
    for case in cases:
        case["claims"] = [(pair, inventory[pair]["text"]) for pair, _ in case["claims"]]
        case["invalidate"] = any(inventory[pair]["status"] == "corrected" for pair, _ in case["claims"])
    return inventory, cases

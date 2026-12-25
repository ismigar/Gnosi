"""Reconcile the frozen private phase 3 benchmark. Read-only, no execution queue.

Run from the private phase root: python /path/to/plan39.py > decisions.json
Forecasts are the original planning figures. No prices or receipts are refreshed.
"""

from collections import Counter
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

# Scope is deliberately fixed: a changed design needs a new editorial decision.
FROZEN = {
    "Pla.json": "d7836084f8cc14797d9dd85f9834f939891daaa865abeb1547f83bdc92ff8a1d",
    "Etapa-3.1/Pla-pendent.json": "4d0cd62d0824691f693f2730c511cb4de8023b0f04f7823731afc8afd18d365e",
    "Etapa-3.1/Simulacio.txt": "90c4c6b08010ed2f994a4f70b982a5cd679c2d07fa07442d9ce3c7036f6b400c",
    "Etapa-3.8/Validated/freeze.json": "518aa00741dc61ba9cd9f53f9f4b47c900dd64b6a2590b3f271f0492d578c4b0",
    "Etapa-3.8/Prev/reg8/freeze.json": "1b6630ae8afa395336be97db68b256de67c2bed9b6066e6b558286184c783e4e",
    "Previsio-A.json": "78e90bbb770b04589426a7be43cab057bf120f02c68110418893f3f12af88b9f",
    "Previsio-B.json": "8ee8596a90858c00d5a18355521cda1a08aaa6e10febcc8200a588a930122eb9",
}
# Preserve whole pairs and the prespecified order. These are known examples.
PDF = {
    "L03": ("reserve", "Long philosophical prose and attribution"),
    "L04": ("reserve", "Institutional scope and qualifications"),
    "L05": ("reserve", "Procedural detail and collection growth"),
    "L06": ("paired", "Positive control: causal direction and two retained ideas"),
    "L09": ("reserve", "Separate OCR quality from generation cost"),
    "L10": ("reserve", "Technical distinction and historical constraints"),
    "L11": ("paired", "English narrative, ages and speaker attribution"),
    "L12": ("paired", "Two-page layout, quotations and author stance"),
}
HTML = {
    "A-short": ("simulation", "Baseline grouping and parent of both A insertions"),
    "B-short": ("optional", "Control for B-pilot on identical short prose"),
    "B-pilot": ("optional", "Measure grouping quality only if enabling this HTML mode"),
}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def read(path):
    raw = Path(path).read_bytes()
    if path in FROZEN:
        require(sha256(raw).hexdigest() == FROZEN[path], path)
    return json.loads(raw)


def digest(value):
    return sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def decision(row):
    if row["source"] in PDF:
        return PDF[row["source"]]
    if row["parent"]:
        return "simulation", "Check active annotation bindings on a separate copy of " + row[
            "parent"
        ]
    return HTML[row["run"]]


def reconcile():
    design = read("Pla.json")
    require(sha256(Path("Banc-validat.json").read_bytes()).hexdigest() == design["bank"], "bank")
    stages = read("Etapa-3.1/Pla-pendent.json")["stages"]
    planned = {row["run"]: row for row in design["schedule"]}
    started = {p.name for p in Path("runs").iterdir() if p.is_dir()}
    require(
        started == {a + "-" + k for a in "AB" for k in ("L01", "L02", "L07", "L08")},
        "check attempt inventory",
    )
    for key in started:
        require(read(f"runs/{key}/semantic-state.json").get("engine"), key)
    pending = stages["3.3"]["schedule"] + stages["3.4"]["schedule"]
    require(
        Counter(r["run"] for r in pending) == Counter(set(planned) - started), "unpaired inventory"
    )
    inputs = read("Etapa-3.4/inputs.json")
    replay = read("Etapa-3.8/Prev/reg8/freeze.json")
    require(set(inputs) == set(replay) == set(PDF), "single-pass sample set")
    for key, h in replay.items():
        path = f"Etapa-3.1/Fonts/{key}.json"
        sample = read(f"Etapa-3.8/Prev/reg8/{key}.json")
        require(
            inputs[key]["origin"] == path
            and inputs[key]["sha256"] == sample["edition"]["pdf_sha256"]
            and digest(sample) == h
            and read(f"Etapa-3.4/{key}.raw")["text"].strip(),
            key,
        )
    latest = read("Etapa-3.8/Validated/freeze.json")["results"]
    open_pages = losses = passed = 0
    for key, h in latest.items():
        sample = read(f"Etapa-3.8/Validated/{key}.json")
        require(
            digest(sample) == h
            and not sample["checks"]["issues"]
            and not sample["summary_requires_review"],
            key,
        )
        open_pages += len(sample["review_pages"])
        losses += sum(len(r["losses"]) for r in sample["revisions"])
        passed += not sample["review_pages"]
    simulation = "Etapa-3.1/Simulacio.txt"
    require(sha256(Path(simulation).read_bytes()).hexdigest() == FROZEN[simulation], simulation)
    forecasts = {**read("Previsio-A.json"), **read("Previsio-B.json")}
    rows = []
    for row in pending:
        key = row["run"]
        require(
            row == planned[key]
            and digest(read("Etapa-3.1/Fonts/" + row["source"] + ".json")) == row["digest"],
            key,
        )
        group, reason = decision(row)
        f = forecasts[key]
        require(f["priced"] and f["planned_calls"] > 0, key)
        if row["source"] in PDF:
            peer = forecasts["A-" + row["source"]]
            require(
                f["cost_usd"] == peer["cost_usd"] and f["phase_calls"] == peer["phase_calls"], key
            )
        rows.append(
            dict(
                id=key,
                group=group,
                reason=reason,
                parent=row["parent"],
                forecast_usd=str(f["cost_usd"]),
                calls=f["planned_calls"],
            )
        )
    totals = {}
    for group in ("paired", "reserve", "optional", "simulation", "all"):
        block = [r for r in rows if group == "all" or r["group"] == group]
        totals[group] = dict(
            count=len(block),
            forecast_usd=str(sum(Decimal(r["forecast_usd"]) for r in block)),
            calls=sum(r["calls"] for r in block),
        )
    return dict(
        dispatch=False,
        authorized_usd=0,
        attempted=sorted(started),
        original_pending=len(rows),
        latest=dict(passed=passed, total=len(latest), reviews=open_pages, claims=losses),
        historical_estimates=totals,
        decisions=rows,
    )


if __name__ == "__main__":
    print(json.dumps(reconcile(), indent=2))

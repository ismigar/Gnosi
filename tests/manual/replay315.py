"""Offline-only. Run from the private phase root after replaying the source plans."""
from collections import Counter
import json
from pathlib import Path
import sys

from backend.domains.llm_wiki.editorial_agent import review
from backend.services.reading_local_model import offline
from calibrate_semantic_review import fingerprint, read
from replay312 import adjudication
from trace315 import match_claims, remove_sentence
from retention315 import load_votes, receipts

ROOT = Path("Etapa-3.15")
FREEZES = {
    "Prev/reg6": "bc85bb90cbd9ad3a65555954037712fe80a1eb9bbbf5af053721e2b8e9271389",
    "Prev/reg8": "5d823b0c32f672b9a781ae0db40e476ffbd29664a8b8280a59d3f4353985c410",
    "Prev/reg35": "a18b3d5104ba88cba97996d80fdcc0896a77ae69e1300aacdf519150ef1ee7cc",
    "Prev/reg36": "c9e8c6905dcbb1f4a11c95dc8ad5cc7c2dfb22f6e05f805a2f94b9bf91fc2de5",
    "Validated": "a28f7ed9647668e8fd636fa8b6c554830eacd6c206aa504260d2d9932d5fe85e",
}


def main(out):
    sys.addaudithook(offline)
    out.mkdir(mode=0o700)
    inputs = {k: v for stage in ("2-ter", "4", "5", "6", "7")
              for k, v in read(Path(f"Etapa-3.{stage}/inputs.json")).items()}
    votes = load_votes(Path("."))
    targets = adjudication()
    historic_base = Path("Etapa-3.12/Validated")
    manifest12 = read(historic_base / "freeze.json")
    if fingerprint(manifest12) != "63f7d3a37f67f9a8259403549169f44c122db3a41bbf9da2a7fdfb16b31e53d0":
        raise ValueError("Changed historical manifest")
    results, historic = {}, {}
    findings = []
    deletions = 0
    counts = Counter()
    for folder, digest in FREEZES.items():
        base = ROOT / folder
        manifest = read(base / "freeze.json")
        if fingerprint(manifest) != digest:
            raise ValueError("Changed inputs")
        for key, expected in manifest.get("results", manifest).items():
            data = read(base / (key + ".json"))
            if key in results or fingerprint(data) != expected or data["checks"]["issues"]:
                raise ValueError("Unverified result")
            edition = data["edition"]
            origin = read(Path(inputs[key]["origin"]))
            if fingerprint(origin) != edition["origin_hash"]:
                origin = read(ROOT / "Sources" / (edition["origin_hash"] + ".json"))
            plan = read(ROOT / "Plans" / (edition["plan_hash"] + ".json"))
            if fingerprint(plan) != edition["plan_hash"] or fingerprint(origin) != edition["origin_hash"]:
                raise ValueError("Changed plan or source")
            notes = data["checks"]["notes"]
            deletions += remove_sentence(notes)
            report = review([origin], plan["notes"], notes, "ca", receipts=receipts(origin, plan, data, votes))
            if report["automatic_approval"] or report["provider_usd"] != "0":
                raise ValueError("Expected offline inspection")
            if any(row["unsupported"] for row in report["reverse"]):
                from backend.domains.llm_wiki.running_head import verified_heading
                from backend.domains.llm_wiki.parallel_contrast import bilingual_trial
                from backend.domains.llm_wiki.synthesis_grounding import supported_note
                source = dict(origin, _annotation_pdf_path=inputs[key]["pdf"], _annotation_pdf_sha256=edition["pdf_sha256"])
                for row in report["reverse"]:
                    note = notes[row["note"]]
                    if row["unsupported"] and (heading := verified_heading(note, [source])):
                        with bilingual_trial([heading]):
                            if supported_note(note["body_md"], [note], "ca"):
                                row["confirmed_heading"] = heading
                report["seal"] = fingerprint({k: v for k, v in report.items() if k != "seal"})
            counts.update(c["code"] for c in report["cases"])
            results[key] = report["seal"]
            (out / (key + ".json")).write_text(json.dumps(report, ensure_ascii=False))
            if data.get("assisted_editorial"):
                prior = read(Path("Etapa-3.12/Validated") / (key + ".json"))
                if fingerprint(prior) != manifest12["results"][key] or prior["edition"]["plan_hash"] != edition["plan_hash"]:
                    raise ValueError("Changed historical comparison")
                original = prior["checks"]["notes"]
                baseline = review([origin], plan["notes"], original, "ca", receipts=receipts(origin, plan, prior, votes))
                for i, record in enumerate(prior["revisions"]):
                    if record["pending"]:
                        name = f'{key}-{record["page"]}'
                        case, reference = targets[name]
                        if original[i]["body_md"] != case["draft"]:
                            raise ValueError("Changed earlier draft")
                        draft, = prior["edition"]["edits"][i]["replaces"]
                        findings.extend(match_claims(case, reference, baseline, i, draft-1))
                        historic[name] = next((c["code"] for c in baseline["cases"] if c["note"] == i), "miss")
    if len(results) != 42 or set(historic) != set(targets) or set(historic.values()) != {"coverage"}:
        raise ValueError("Incomplete regression")
    if sorted(r["id"] for r in findings) != list(range(1, 17)):
        raise ValueError("Incomplete individual evaluation")
    (out / "claims.json").write_text(json.dumps(findings, indent=2))
    if any(not r["flagged"] for r in findings if r["label"] == "missing"):
        raise ValueError("Missed known omission")
    (out / "index.json").write_text(json.dumps(dict(results=results, earlier=historic, counts=counts, deletions=deletions), indent=2))
    print(len(results), counts, historic)


if __name__ == "__main__":
    main(Path(sys.argv[1]))

"""Private reference controls must never enter a paired reading input."""
from copy import deepcopy
import hashlib
import socket

import pytest

from backend.domains.llm_wiki.reading_identity import canonical_hash
from backend.services.reading_comparison import prepare
from backend.services.reading_trial_preflight import preflight
from backend.tests.test_llm_wiki_pdf_annotations import _demo_pdf
from backend.tests.test_reading_comparison import bank, freeze


@pytest.fixture
def trial(tmp_path, monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", lambda *args: pytest.fail("Network access"))
    pdf = _demo_pdf(tmp_path)
    sample = bank()
    for code in ("L03", "L04"):
        sample["books"].append(dict(deepcopy(sample["books"][0]), code=code))
    originals, overrides = {}, {}
    for book in sample["books"]:
        code = book["code"]
        originals[code] = pdf
        book.update(sha=hashlib.sha256(pdf.read_bytes()).hexdigest(),
                    pages={"1": "Persistent citation highlights span multiple lines in this portable PDF fixture. citation"})
        book["expected"][0].update(id=code, page=1, anchor="citation")
        overrides[code] = "Persistent citation highlights"
    raw, digest = freeze(sample)
    runs, _ = prepare(raw, digest)
    quotes = {r["run"]: dict(cost_usd=0.1, planned_calls=2, priced=True) for r in runs}
    return dict(raw=raw, digest=digest, originals=originals, overrides=overrides,
                forecasts=quotes, plan=dict(bank=digest, schedule=runs),
                retired={"L01"}, initial={"L02"}, holdouts={"L03"})


def test_blind_schedule_and_held_pairs(trial):
    report, sources = preflight(**trial)
    assert not report["dispatch"] and "SECRET" not in repr(sources) and "L01" not in sources
    first, later, html = report["stages"].values()
    assert [r["run"] for r in first["schedule"]] == ["B-L02", "A-L02"]
    assert [r["source"] for r in later["schedule"]] == ["L04", "L04", "L03", "L03"]
    assert html["forecast_calls"] == 14 and html["forecast_usd"] == "0.7"
    for stage in (first, later, html):
        previous = set()
        for row in stage["schedule"]:
            assert row["digest"] == canonical_hash(sources[row["source"]])
            assert not row["parent"] or row["parent"] in previous
            previous.add(row["run"])


@pytest.mark.parametrize("change", ["ambiguous", "unrelated", "overlap", "plan", "pdf", "cost"])
def test_fail_closed(trial, change):
    if change == "ambiguous":
        trial["overrides"].clear()
    elif change == "unrelated":
        trial["overrides"]["L02"] = "multiple lines"
    elif change == "overlap":
        trial["initial"].add("L03")
    elif change == "plan":
        trial["plan"]["schedule"][-1]["parent"] = "other"
    elif change == "pdf":
        trial["originals"]["L02"].write_bytes(b"changed")
    else:
        trial["forecasts"]["A-L02"]["cost_usd"] = "NaN"
    with pytest.raises(ValueError):
        preflight(**trial)

"""Cross-phase safeguards for reading costs and evidence."""
from copy import deepcopy
import json

import pytest

from backend.domains.llm_wiki.reading_units import _suspect_omission
from backend.domains.llm_wiki.reading_wire import compact
from backend.services.reading_calibration import history
from backend.services.reading_checkpoint_codec import pack, unpack
from backend.services.reading_progress import forecast
from scripts.reading_fidelity import compare, reference


def test_passage_omitted_as_navigation():
    assert _suspect_omission("navigation", {"text": "Water from the northern canal contains lead."})
    assert not _suspect_omission("navigation", {"text": "Contents"})
    assert not _suspect_omission("navigation", {"text": "Next page"})


def test_comparison_requires_matching_scope_and_literal_locations():
    a = dict(reference(), settled_usd=1)
    b = dict(deepcopy(a), settled_usd=0.1)
    assert compare(a, b)["net_saving_usd"] == pytest.approx(0.9)
    for changes in (dict(usage_complete=False), dict(language="es"), dict(reviewed=False), dict(warnings=["issue"])):
        assert compare(a, dict(b, **changes))["net_saving_usd"] is None
    b["notes"][0]["citations"][0]["locator"] = {"page": 99}
    assert not compare(a, b)["candidate"]["book_validated"]


def test_warning_history_preserves_risk_only(tmp_path):
    for i in range(3):
        data = dict(job_id=str(i), source_table_id="t", resource_id=str(i), phase="done",
                    published_with_warnings=True, reading_calibration=dict(profile="p", risk=True, loss=True, final=True))
        (tmp_path / f"{i}.json").write_text(json.dumps(data))
    assert history(tmp_path, dict(source_table_id="t", resource_id="new"), "p") == [dict(risk=True, loss=None)] * 3


def test_wire_preserves_distinct_ids_and_homonyms():
    literal = "A repeated table footnote." * 12
    data = dict(instruction="", source_quotes=[[i, i, 1, i, [[i, literal]]] for i in range(1, 5)],
                section_paths=[[dict(key=str(i), title="Safety", identity="x"*64, order=i)] for i in range(1, 5)])
    text = json.dumps(data, separators=(",", ":"))
    result = json.loads(compact(text))
    assert len({p[0]["path_node"][0] for p in result["section_paths"]}) == 4
    for i, row in enumerate(result["source_quotes"], 1):
        key, ref = row[4][0]
        assert key == row[1] == i
        assert result["literal_table"][ref["literal"]] == literal


def test_actual_routing_adjusts_projection_without_new_authorization():
    plan = dict(quoted_usd=2, before_usd=0, joint_calls=2, joint_usd=2)
    budget = dict(spent_usd=0, remaining_usd=3)
    result = forecast(dict(initial_specialist_windows=5), budget, plan)
    assert result["forecast_total_usd"] == 5 and result["forecast_warning"]
    assert budget == dict(spent_usd=0, remaining_usd=3)


def test_checkpoint_pool_roundtrip_corruption_and_legacy():
    for length in (4, 20000):
        data = dict(plans={"a": dict(evidence_segments=[{"text": "a" * length}])})
        block = pack(data)
        assert unpack(deepcopy(block)) == data
        if length > 10000:
            assert len(json.dumps(block)) < length / 2
            block["_source_pool"]["length"] -= 1
        else:
            block["_source_pool"]["sources"][0]["text"] = "bad"
        with pytest.raises(ValueError):
            unpack(block)


@pytest.mark.parametrize("flag", [dict(pending_review_titles=["x"]), dict(settled=False), dict(coverage={"completed": False})])
def test_pending_work_disallows_savings(flag):
    a = dict(reference(), settled_usd=1)
    for candidate in (dict(a, **flag), dict(a, plan=dict(notes=a["notes"], **flag))):
        assert compare(a, dict(candidate, settled_usd=0.1))["net_saving_usd"] is None


@pytest.mark.parametrize("q,c", [("A is greater than B.", "A is less than B."), ("Maria loves Joan.", "Joan estima Maria.")])
def test_final_polarity_and_arguments(q, c):
    from backend.domains.llm_wiki.claim_final import check_final_notes
    from backend.domains.llm_wiki.claim_predicates import translation_changed
    from backend.domains.llm_wiki.synthesis_grounding import supported_saved
    note = dict(title="Data", body_md=c, citations=[{"quote": q}])
    check_final_notes([note], [])
    assert note["review_status"] == "pending" and not supported_saved(c, [note]) and translation_changed(q, c)


def test_omission_remains_visible_without_a_note():
    from backend.domains.llm_wiki.reading_units import missing_claims
    for text in ("Lead kills", "Water contains lead.", "Water from the northern canal contains lead"):
        coverage = [dict(segment_id="s", reason="navigation")]
        chunks = [dict(segments=[dict(id="s", text=text)])]
        assert missing_claims(coverage, [], chunks)
        assert not missing_claims(coverage, [dict(citations=[dict(segment_id="s")])], chunks)


def test_faithful_reciprocal_and_comparative_translations():
    from backend.domains.llm_wiki.claim_predicates import translation_changed
    assert not translation_changed("More work with less effort.", "Més feina amb menys esforç.")
    assert not translation_changed("Maria loves Joan and Joan loves Maria.", "Maria estima Joan i Joan estima Maria.")
    assert translation_changed("Maria loves Joan and Joan helps Maria.", "Joan estima Maria i Maria ajuda Joan.")
    assert translation_changed("Maria loves Joan and Joan loves Maria.", "Maria estima Joan i Maria estima Joan.")
    assert not translation_changed("Maria loves Joan and Joan helps Maria.", "Maria estima Joan i Joan ajuda Maria.")
    original = "Maria loves Joan and Joan supports Maria."
    assert not translation_changed(original, "Maria estima Joan i Joan dona suport a Maria.")
    assert not translation_changed(original, "Maria estima Joan i Joan fa costat a Maria.")
    assert translation_changed(original, "Maria estima Joan i Maria dona suport a Joan.")
    assert translation_changed(original, "Maria admira Joan i Joan fa costat a Maria.")
    assert translation_changed(original, "Maria estima Joan i Maria estima Joan.")

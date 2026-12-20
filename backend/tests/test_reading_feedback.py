"""Synthetic regressions for retrieval, window costs and post-publication feedback."""
from collections import Counter
import json
from types import SimpleNamespace

import pytest

from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.retrospective_checks import route
from backend.domains.llm_wiki.semantic_context import reading_context, retrieval_terms
from backend.services import reading_calibration as calibration, reading_review_forecast as forecast
from backend.services.consolidation_cost import marginal
from backend.services.reading_estimate import _window_rates
from backend.tests.test_semantic_review_parallel import prepared


def _check(question, source="general", field="questions"):
    chunks = [dict(id=str(i), origin_id="book", segments=[dict(id=str(i), text="general")]) for i in range(240)]
    chunks[10]["segments"][0]["text"] = source
    key = "semantic-extract-" + fingerprint(["120"])[:20]
    return route(chunks, {"observations": {key: {field: [question]}}})


def test_navigation_is_not_invalidation():
    for text in ["Where is the index for the entire book?", "On és l’índex de tot el llibre?",
                 "Où est le sommaire de tout le livre ?", "Où est le sommaire de tout le livre\u202f?",
                 "¿Dónde está el índice de todo el libro?", " Where is the index for the entire book?  "]:
        assert _check(text) == ("local", ["119", "120", "121"])
        assert len(_check(text, field="warnings")[1]) == 240
    assert len(_check("Where is the index for the entire book? Are all chapters false?")[1]) == 240
    assert len(_check("¿Dónde está el índice de todo el libro? ¿Es falso?")[1]) == 240
    assert len(_check("És fals tot el llibre?")[1]) == 240


@pytest.mark.parametrize("word,original", [("pH", "pH"), ("CO₂", "CO2"), ("ARN", "arn"), ("PIB", "PIB"),
                                            ("ADN", "ADN"), ("IA", "IA"), ("H₂O", "H2O")])
def test_remote_short_terms(word, original):
    assert set(_check(f"És correcte el valor del {word}?", original)[1]) == {"9", "10", "11", "119", "120", "121"}
    assert not retrieval_terms("el la de un i en per")


def test_preview_budget_and_late_match():
    chunks = [dict(id="1", segments=[dict(id="a", text="magnetisme")])]
    note = dict(title="Assaig", body_md="Introducció. " * 400 + "Estudi del magnetisme.", metadata="private" * 1000)
    context = reading_context(chunks, chunks, {"x": dict(notes=[note])}, len, 48000)
    preview, = context["related_notes"]
    assert "magnetisme" in preview["body_md"] and "metadata" not in preview
    assert len(preview["body_md"]) <= 321 and len(note["body_md"]) > 5000
    assert context["evidence"][0]["text"] == "magnetisme"


def test_repricing_distinguishes_same_call_count_and_unpriced_groups():
    reviewer = SimpleNamespace(provider="fake", model="fake", input_budget=48000)
    rates = _window_rates(reviewer, dict(cost_in=1, cost_out=3), [], 500, .2, .003)
    assert rates["text_single"] < rates["text_batch"] < rates["image_batch"]
    assert rates["scan_single"] > rates["text_single"]
    assert rates["text_single"] > _window_rates(reviewer, dict(cost_in=1, cost_out=3), [], 500, 0, .003)["text_single"]
    counts = dict(reader=0, specialist=1)
    sample = dict(before=counts, after=counts, mix=[dict(image_batch=1), dict(text_single=1)])
    assert marginal(sample, {"window_rates": rates}) == pytest.approx(rates["image_batch"] - rates["text_single"])
    assert marginal(sample, {"window_rates": {"text_single": 1}}) is None


def test_window_counts_account_for_each_initial_call():
    engine, *_ = prepared(count=5, size=2)
    mix = Counter()
    total, groups = forecast._known(engine.reader, engine.state, "fake", allow_ocr=False, mix=mix)
    assert total == mix.total() == 3 and not groups
    assert mix == dict(reader_single=1, reader_batch=2)


def test_publication_overrides_pilot_and_distinguishes_missing_charges(tmp_path, monkeypatch):
    from backend.services import agent_execution_scope, llm_wiki_storage, reading_book_metrics
    scope = SimpleNamespace(user_id="me", workspace_id="w", vault_path=tmp_path)
    monkeypatch.setattr(agent_execution_scope, "current_scope", lambda: scope)
    monkeypatch.setattr(llm_wiki_storage, "local_root", lambda: tmp_path)
    monkeypatch.setattr(reading_book_metrics, "resolve_data_dir", lambda **_: tmp_path)
    stats = dict(usage=[dict(phase="consolidate", calls=4, settled_usd=.2, unsettled=0)], settled_usd=.2,
                 estimated_net_savings_usd=None, outcomes=dict(audit_changes=1, audit_additions=1))
    def report(path, root, *, scope):
        assert scope == ("me", "w", str(tmp_path))
        return stats
    monkeypatch.setattr(reading_book_metrics, "report", report)
    (tmp_path / "jobs").mkdir()
    data = calibration.receipt(dict(completed=True, calibration=dict(profile="a"),
                                    consolidation_economics=dict(attempts=4, merged=0, pilot_net_usd=1)))
    assert data["reading_calibration"]["loss"] is None
    (tmp_path / "jobs/j.json").write_text(json.dumps(dict(job_id="j", **data)))
    publication = dict(review_completed=True, reviewed=True, quality_status="validated", managed_keys=["a", "b"], pages_touched=1)
    def read():
        return calibration.publication("j", publication)["reading_calibration"]
    result = read()
    assert result["loss"] and result["estimated_net_usd"] == -.2 and result["usd_per_published"] == .1
    assert result["risk"] and result["omissions"] == 1 and result["published"] == 2
    assert "managed_keys" not in result
    stats["usage"][0]["unsettled"] = 1
    assert read()["loss"] is None and read()["settled_usd"] is None
    stats["usage"][0]["unsettled"] = 0
    pending = calibration.publication("j", dict(publication, pending_notes=1))["reading_calibration"]
    assert pending["risk"] and pending["loss"] is None and pending["estimated_net_usd"] is None

"""Replayed semantic evidence can lower triage noise, never approve publication."""
from copy import deepcopy
from dataclasses import replace

from backend.domains.llm_wiki.editorial_agent import review
from backend.domains.llm_wiki.editorial_calibration import Retention, binding
from backend.domains.llm_wiki.editorial_evidence import Evidence, inventory
from backend.tests.test_editorial_agent import sample


def example():
    origins, drafts, notes = sample()
    notes[0]["body_md"] += " The lake has great depth."
    idea = inventory(drafts, notes)[1]
    key = binding(Evidence(origins), drafts[0], notes[0], idea, "en")
    return origins, drafts, notes, Retention(key, True, "a" * 64)


def test_one_exact_comparison_only_and_cache_invalidation():
    origins, drafts, notes, yes = example()
    old = review(origins, drafts, notes, "en")
    assert old["cases"][0]["code"] == "coverage"
    new = review(origins, drafts, notes, "en", receipts=(yes,), previous=old)
    assert new["inventory"][1]["status"] == "prior_review"
    assert new["cases"][0]["code"] == "sample" and not new["automatic_approval"]
    for votes in ((), (yes, replace(yes, retained=False)), (replace(yes, prompt=""),)):
        changed = review(origins, drafts, notes, "en", receipts=votes, previous=new)
        assert changed["cases"][0]["code"] == "coverage"
    for patch in ("title", "body_md", "source", "draft", "language"):
        src, raw, final = deepcopy((origins, drafts, notes))
        if patch == "source":
            src[0]["segments"][1]["text"] += " Context."
        elif patch == "draft":
            raw[0]["title"] += " changed"
        elif patch != "language":
            final[0][patch] += " changed"
        report = review(src, raw, final, "ca" if patch == "language" else "en", receipts=(yes,))
        assert report["cases"][0]["code"] == "coverage"


def test_positive_vote_never_masks_changed_amount_or_source():
    origins, drafts, notes, _ = example()
    drafts[0]["body_md"] = "The river flows south. The lake is 40 metres deep."
    notes[0]["body_md"] = "The river flows south. The lake is 4 metres deep."
    idea = inventory(drafts, notes)[1]
    vote = Retention(binding(Evidence(origins), drafts[0], notes[0], idea, "en"), True, "b" * 64)
    report = review(origins, drafts, notes, "en", receipts=(vote,))
    assert report["inventory"][1]["conflict"]
    assert report["cases"][0]["code"] == "coverage"
    origins[0]["segments"][0]["text"] = "Different source."
    assert review(origins, drafts, notes, "en", receipts=(vote,))["cases"][0]["severity"] == "block"


def test_whitespace_is_not_a_licence_to_drop_conditions():
    origins, drafts, notes = sample()
    notes[0]["body_md"] += " The lake is   deep."
    result = review(origins, drafts, notes, "en")
    assert result["inventory"][1]["status"] == "formatting"
    notes[0]["body_md"] += " Additional text."
    drafts[0]["body_md"] += " Only in spring."
    assert review(origins, drafts, notes, "en")["cases"][0]["code"] == "coverage"

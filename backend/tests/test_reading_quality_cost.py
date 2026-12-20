"""Reading quality and cost must remain comparable across representations and sessions."""
from copy import deepcopy
import os
import subprocess
import sys

import pytest

from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.retrospective_checks import route
from backend.domains.llm_wiki.semantic_context import reading_context
from scripts.reading_fidelity import compare, evaluate, reference


def test_price_per_supported_idea_counts_a_valid_copy_once():
    baseline = reference(True)
    baseline["settled_usd"] = 1.
    attempt = deepcopy(baseline)
    attempt["notes"][0]["title"] = "Unrelated heading"
    score = evaluate(attempt, True)
    assert score["usd_per_correct_idea"] == pytest.approx(1/12)
    assert score["usd_per_recovered_idea"] == pytest.approx(1/13)
    assert not score["book_validated"]
    attempt["notes"].append(baseline["notes"][0])
    score = evaluate(attempt, True)
    assert len(score["validated"]) == 13 and not score["book_validated"]
    assert compare(attempt, baseline, library=True)["net_saving_usd"] is None
    limited = deepcopy(baseline)
    limited["notes"][1]["source_limitations"] = ["uncertain"]
    assert len(evaluate(limited, True)["validated"]) == 12
    summary = evaluate(dict(baseline, summary="Unsupported thesis."), True)
    assert len(summary["validated"]) == 13 and not summary["book_validated"]


def test_repeated_previews_keep_distinct_documents_and_full_claims():
    chunks = [dict(id=str(i), origin_id="first" if i < 10 else "other",
                   segments=[dict(id=str(i), text="temperature calibration")]) for i in range(12)]
    plans = {c["id"]: dict(notes=[dict(title="Temperature", body_md="Calibration is required.")]) for c in chunks[:-1]}
    plans["9"]["notes"][0]["body_md"] += " Only in spring."
    old = deepcopy(plans)
    related = reading_context(chunks, chunks[-1:], plans, len, 48000)["related_notes"]
    assert len(related) == 3 and old == plans
    repeated, = [n for n in related if n.get("occurrences")]
    assert repeated["occurrences"] == 9 and repeated["source_chunk_numbers"] == list(range(1, 10))
    assert any("spring" in n["body_md"] for n in related)


def test_generic_questions_preserve_explicit_risks_and_specific_questions():
    chunks = [dict(id=str(i), origin_id="b", segments=[dict(id=str(i), text="A landscape.")]) for i in range(240)]
    questions = ["Què significa aquest concepte en aquest context?", "What is the meaning of this term?",
                 "¿Qué significa este concepto?", "Que signifie ce terme ?"]
    observations = {"semantic-extract-" + fingerprint([str(i)])[:20]:
                    dict(questions=[questions[i % 4]], review_passages=[]) for i in range(240)}
    state = dict(observations=observations)
    _, sample = route(chunks, state)
    assert 0 < len(sample) < 70
    targets = [int(c["id"]) for c in chunks if c["id"] not in sample][::20][:5]
    for i, text in zip(targets[:3], ["No growth.", "Only during summer.", "Rainfall is 7 mm."], strict=True):
        chunks[i]["segments"][0]["text"] = text
    list(observations.values())[targets[3]]["questions"] = ["Why did evaporation stop here?"]
    list(observations.values())[targets[4]]["warnings"] = ["Review the local speaker."]
    assert set(map(str, targets)) <= set(route(chunks, state)[1])


def test_equal_relevance_has_the_same_winner_after_restart():
    script = """
from backend.domains.llm_wiki.semantic_context import relevant
from backend.domains.llm_wiki.chunking import encoded
rows = [dict(text='alpha bravo charlie',id='A'), dict(text='delta echo foxtrot',id='B')]
query = 'alpha bravo charlie delta echo foxtrot'
for n in range(2,20):
    values = rows + [dict(text='alpha delta')]*(n//2) + [dict(text='bravo echo')]*(n//3) + [dict(text='other')]*n
    assert relevant(values,query,len,len(encoded(rows[:1])))[0]['id'] == 'A'
"""
    for seed in ("1", "2"):
        subprocess.run([sys.executable, "-c", script], check=True, env={**os.environ, "PYTHONHASHSEED": seed}, timeout=30)

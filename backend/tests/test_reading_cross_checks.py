"""Cross-stage fidelity, cost and sampling regressions."""
from copy import deepcopy

import pytest

from backend.domains.llm_wiki.contextual_reading import fingerprint
from backend.domains.llm_wiki.documents import extract_html
from backend.domains.llm_wiki.retrospective_checks import route
from backend.domains.llm_wiki.review_selection import sample_passages
from backend.domains.llm_wiki.semantic_review_evidence import retrieve
from scripts.reading_fidelity import compare, reference, corpus


def test_savings_require_matching_components_and_complete_supported_claims():
    baseline = reference(True)
    first, second = [n["body_md"] for n in baseline["notes"][:2]]
    baseline.update(summary=first, thesis=second, settled_usd=1.)
    candidate = dict(baseline, settled_usd=.5, summary=first + " " + second)
    assert compare(baseline, {"plan": candidate, "settled_usd": .5}, library=True)["net_saving_usd"] == .5
    for field in ("summary", "thesis"):
        lost = candidate.copy()
        del lost[field]
        result = compare(baseline, lost, library=True)
        assert field in result["missing_metadata"] and result["net_saving_usd"] is None
        for change in ("", "Unverified.", first + " " + corpus(True)[1][1]["errors"][0]):
            assert not compare(baseline, {**candidate, field: change}, library=True)["quality_passed"]
    assert compare(reference(), reference())["quality_passed"]


def test_tagged_thesis_cannot_disappear():
    baseline = reference(True)
    statements = [n["body_md"] for n in baseline["notes"][:4]]
    baseline["summary"] = statements[0] + "\n<resource-thesis>\n" + "\n".join(statements) + "\n</resource-thesis>"
    assert compare(baseline, baseline, library=True)["quality_passed"]
    after = dict(baseline, summary=statements[0])
    assert "thesis" in compare(baseline, after, library=True)["missing_metadata"]


def _book(heading):
    rows = extract_html("".join(f"<h1>{heading} {i}</h1><p>Descripció general del paisatge.</p>" for i in range(240)))
    return [dict(id=str(i), origin_id="one", segments=[dict(s, id=str(i))]) for i, s in enumerate(rows)]


def test_repeated_layout_does_not_override_real_chapters_or_document_boundaries():
    book = _book("Tema")
    assert len(sample_passages(book, granularity="balanced")) == 14
    assert len(sample_passages(book, granularity="exhaustive")) == 240
    assert len(sample_passages(_book("Capítol"), granularity="balanced")) == 240
    for i, c in enumerate(book):
        c["origin_id"] = str(i // 10)
    assert len(sample_passages(book, granularity="balanced")) == 240


def test_recurring_question_keeps_local_exceptions_and_specialist_flags():
    book = _book("Tema")
    observations = {"semantic-extract-" + fingerprint([str(j) for j in range(i, i + 4)])[:20]:
                    dict(questions=["Què vol dir paisatge?"], review_passages=[]) for i in range(0, 240, 4)}
    before = deepcopy(observations)
    _, selected = route(book, dict(observations=observations))
    assert len(selected) < 120 and observations == before
    target = next(i for i in range(40, 100) if str(i) not in selected)
    book[target]["segments"][0]["text"] = "La regla no és universal."
    last = list(observations.values())[-1]
    last.update(review_passages=["16"], warnings=["Missing chapter"])
    _, selected = route(book, dict(observations=observations))
    assert {str(target), "16", "239"} <= set(selected)
    last.update(contradictions=["Conclusió incompatible"])
    assert len(route(book, dict(observations=observations))[1]) == 240


def test_explicit_pages_win_in_either_request_order():
    sources = [dict(id=str(i), origin_label="Book", text="magnetisme " + "a"*3000, locator=dict(page=i)) for i in (1, 2)]
    search = dict(document="Book", pages=[], query="magnetisme")
    page = dict(document="Book", pages=[2], query="")
    for requests in ([search, page], [page, search]):
        selected, reports = retrieve(sources, requests, [], len, 4000)
        assert selected == [sources[1]]
        assert [r["request"] for r in reports] == requests
        assert retrieve(sources, requests, [sources[1]], len, 4000)[0] == [sources[0]]
    with pytest.raises(RuntimeError, match="complete pages"):
        retrieve(sources, [page, dict(page, pages=[1])], [], len, 4000)


def test_unresolved_baseline_cannot_credit_savings():
    baseline = reference(True)
    first = baseline["notes"][0]["body_md"]
    baseline.update(summary=first + " Aquesta és una paràfrasi pendent.", settled_usd=1.)
    candidate = dict(baseline, summary=first, settled_usd=.5)
    assert compare(baseline, candidate, library=True)["net_saving_usd"] is None


def test_math_does_not_merge_neighbouring_digits():
    text = "<p>2<math><mfrac><mn>1</mn><mn>2</mn></mfrac></math>mg.</p>"
    assert extract_html(text)[0]["text"] == "2 1/2 mg."
    assert extract_html("<p><span><math><mn>2</mn></math></span>3 mg.</p>")[0]["text"] == "2 3 mg."

"""Offline estimate, execution and recovery for small independent entries."""
from copy import deepcopy

import pytest

from backend.domains.llm_wiki.documents import extract_html
from backend.domains.llm_wiki.reading_batch_recovery import IncompleteReadingBatch
from backend.domains.llm_wiki.semantic_context import extraction_groups
from backend.services.reading_semantic_estimate import phase_estimate
from backend.tests.test_resource_reading_improvements import (
    SemanticReader, setup, finalize_origin, reading_chunks, attach_reviewer, _audit,
)
from backend.tests.test_semantic_reading import response


def _reader(n, generate=response, level=1):
    reader, calls, _ = setup(count=1, generate=generate)
    markup = ("<h1>Overview</h1>" if level == 2 else "") + "".join(
        f"<h{level}>Tema {i}</h{level}><p>The common rule applies to the winter season in region {i}.</p>"
        for i in range(n))
    origin = finalize_origin(dict(kind="html", label="Book", input_order=0, segments=extract_html(markup)))
    reader.origins = [origin]
    reader.chunks = reading_chunks([origin], budget=1500, count=reader.dependencies.count_tokens)
    reader.dependencies.instructions = "test"
    attach_reviewer(reader, _audit)
    return reader, calls


@pytest.mark.parametrize("level", [1, 2])
def test_estimated_short_groups_cover_every_source_once(level):
    reader, calls = _reader(16, level=level)
    estimate = phase_estimate(
        reader.dependencies, reader.chunks, reader.chunks, [], {}, 4)
    engine = SemanticReader(reader)
    engine.extract(engine.overview())
    requests = [r for r in calls if r["phase"] == "interpret"]
    assert estimate["phase_calls"]["interpretation"] == len(requests) == 2
    # Independent requests may start in either order. Assert order within both groups.
    source = [s["text"] for s in reader.origins[0]["segments"]]
    requests.sort(key=lambda r: source.index(r["primary_passages"][0]["text"]))
    assert [s["text"] for r in requests for s in r["primary_passages"]] == [
        s["text"] for s in reader.origins[0]["segments"]]
    assert len(engine.state["plans"]) == 16


def test_reduced_caps_and_difficult_content_keep_original_safeguards():
    reader, _ = _reader(8)
    def sizes(chunks, cap=4, budget=48000):
        return [len(group) for group in extraction_groups(chunks, chunks, reader.dependencies.count_tokens, budget, cap)]
    assert sizes(reader.chunks) == [8]
    assert sizes(reader.chunks, 2) == [2] * 4
    assert max(sizes(reader.chunks, budget=4500)) <= 4
    for changes in ({"text": "The two claims contradict one another."}, {"text": "The weight is 15 mg."},
                    {"text": "Example " * 100 + "."}, {"text": "The dose applies only if the conditions hold."}):
        chunks = deepcopy(reader.chunks)
        chunks[6]["segments"][0].update(changes)
        assert sizes(chunks) == [4, 4]
    for key in ("origin_id", "kind"):
        chunks = deepcopy(reader.chunks)
        chunks[6][key] = "pdf"
        assert sizes(chunks) == [4, 4]
    reader.chunks[0]["segments"][0]["locator"]["block"] = "table"
    assert sizes(reader.chunks) == [4, 4]


def test_short_delivery_exhaustion_preserves_all_sources_on_retry():
    sizes = []
    def answer(request):
        if request["phase"] == "interpret":
            sizes.append(len(request["primary_passages"]))
            if len(sizes) == 1:
                raise IncompleteReadingBatch()
        return response(request)
    reader, _ = _reader(8, answer)
    engine = SemanticReader(reader)
    engine.extract(engine.overview())
    assert sizes[0] == 8 and max(sizes[1:]) <= 3
    assert len(engine.state["plans"]) == sum(sizes[1:]) == 8

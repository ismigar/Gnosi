"""An extraction rejection reaches the independent reviewer before any chunk is accepted."""

import json
from types import SimpleNamespace
from threading import Barrier, Event

import pytest

from backend.domains.llm_wiki.chunking import encoded
from backend.domains.llm_wiki.reading_batch_recovery import PendingPassagesRemaining
from backend.domains.llm_wiki.semantic_quote_selection import quote_selection
from backend.services import reading_budget
from backend.tests.test_semantic_reading import finding_proofs, findings_note, response, setup


def rejected_drafts(request):
    answer = response(request)
    if request["phase"] == "interpret":
        for primary, passage in zip(request["primary_passages"], answer["passages"], strict=True):
            if primary["text"].startswith(("Argument 4:", "Argument 5:")):
                passage["reason"] = "El fragmento está truncado."
    return answer


def correction(request):
    original = request["primary_passages"][0]["text"]
    note = {"title": "The objection and its qualification", "body_md": original, "quotes": [original], "properties": {}}
    note = findings_note(request, note, original, 1)
    answer = {"passages": [{"reason": "The author qualifies the objection by appealing to experience.", "notes": [note]}],
              "unresolved_issues": [], "evidence_quote": original,
              **finding_proofs(request, lambda _: original)}
    if request.get("retained_notes"):
        answer["amendments"] = [{"retained_note": 1, "replacement_note": 1, "reason": "Make the author's qualification explicit.",
                                 "evidence_quote": original}]
    return answer


def attach_reviewer(reader, generate):
    reader.dependencies.citation_issues = None
    reader.dependencies.reviewer = SimpleNamespace(identity="reviewer-sol-medium", input_budget=48000,
                                                   count_tokens=len, generate_structured=generate)


def test_early_repair_preserves_reader_work_and_uses_same_budget_on_resume(tmp_path, monkeypatch):
    monkeypatch.setenv("GNOSI_DATA_DIR", str(tmp_path))
    budget = reading_budget.configure(0.25)
    repairs = []
    phases = []
    first_started = Event()
    paused = False
    def reviewer(prompt, validate, timeout):
        nonlocal paused
        request = json.loads(prompt)
        phases.append(request["phase"])
        assert reading_budget.active()
        if request["phase"] == "source-repair":
            original, = request["primary_passages"]
            repairs.append(original["text"].split(":")[0])
            assert "truncado" in request["rejected_draft"]["reason"]
            assert "source-grounded" in request["validation_error"]
            assert len(request["neighbours"]) == 2
            assert "brain_notes" not in request
            if original["text"].startswith("Argument 4:"):
                first_started.set()
            if original["text"].startswith("Argument 5:") and not paused:
                assert first_started.wait(5)
                paused = True
                raise reading_budget.ReadingBudgetError("reading_budget_exhausted")
            result = correction(request)
        elif request["phase"] == "source-audit":
            result = {"assessment": "The original supports the retained claims.", "evidence_quote": request["original"]["text"],
                      "changes": [], "unresolved_issues": []}
        else:
            result = {"summary": "The claims were checked against the originals."}
        validate(result)
        return encoded(result), "reviewer-model"

    reader, _, checkpoints = setup(count=8, generate=rejected_drafts)
    attach_reviewer(reader, reviewer)
    with reading_budget.session(budget), pytest.raises(reading_budget.ReadingBudgetError):
        reader.run()
    saved = checkpoints["new", "semantic-state"]
    assert list(saved["plans"]) == [f"chunk-{i}" for i in range(1, 5)]
    assert phases == ["source-repair", "source-repair"]

    resumed, calls, _ = setup(count=8, generate=rejected_drafts, checkpoints=checkpoints, resume="new")
    resumed.job_id = "resumed"
    attach_reviewer(resumed, reviewer)
    discovered = []
    def discover(evidence, origins, retained):
        discovered.append(evidence[0]["text"].split(":")[0])
        return {}
    resumed.dependencies.pdf_quote_excerpts = discover
    with reading_budget.session(budget):
        result, models = resumed.run()
    assert "interpret" not in [call["phase"] for call in calls]
    assert sorted(repairs[:2]) == ["Argument 4", "Argument 5"] and repairs[2:] == ["Argument 5"]
    assert discovered == ["Argument 5"]
    assert "reviewer-model" in models and phases[-1] == "source-synthesis"
    assert len(result["coverage"]) == len(result["notes"]) == 8
    assert sum(n["title"] == "The objection and its qualification" for n in result["notes"]) == 2
    assert checkpoints["resumed", "semantic-state"]["plans"]["chunk-1"] == saved["plans"]["chunk-1"]


def test_reviewer_must_resolve_the_defect_and_ground_its_answer_in_the_primary():
    reader, _, checkpoints = setup(count=5, generate=rejected_drafts)
    def reviewer(prompt, validate, timeout):
        request = json.loads(prompt)
        valid = correction(request)
        with pytest.raises(ValueError, match="resolve"):
            validate({**valid, "unresolved_issues": ["Attribution remains uncertain"]})
        with pytest.raises(ValueError, match="exact quotation"):
            validate({**valid, "evidence_quote": "Invented evidence"})
        with pytest.raises(ValueError, match="source-grounded review"):
            validate({**valid, "amendments": [], "passages": [{"reason": "A truncated passage.", "notes": []}]})
        original = request["primary_passages"][0]["text"]
        quote = quote_selection(request)
        assert quote is not None
        wire = json.loads(quote.input)
        assert wire["phase"] == "source-repair"
        value = {"passages": {"passage_1": {"reason": valid["passages"][0]["reason"], "notes": [{
            "title": "A grounded idea", "body_md": original, "properties": {}, "primary_quote_ids": [1], "context_quote_ids": []}]}},
            "evidence_quote": original, "unresolved_issues": [], "amendments": valid["amendments"]}
        validate(json.loads(quote.restore(encoded(value))))
        neighbour = wire["source_quotes"][1]["quotes"][0]["quote_id"]
        value["passages"]["passage_1"]["notes"][0]["primary_quote_ids"] = [neighbour]
        with pytest.raises(ValueError):
            quote.restore(encoded(value))
        validate({**valid, "passages": [{"reason": "Grounded.", "notes": [
            {**valid["passages"][0]["notes"][0], "quotes": ["A quotation absent from the original"]}]}]})
        pytest.fail("An ungrounded correction must not pass validation")
    attach_reviewer(reader, reviewer)
    with pytest.raises(PendingPassagesRemaining):
        reader.run()
    state = checkpoints["new", "semantic-state"]
    assert len(state["plans"]) == 4
    draft, = state["review_drafts"].values()
    issue, = draft["issues"].values()
    assert "verbatim" in issue["reason"]


@pytest.mark.parametrize("kind", ["text", "epub", "docx", "html"])
@pytest.mark.parametrize("draft_kind", ["empty", "paraphrase", "absent_quote"])
def test_a_rejected_draft_can_be_reconstructed_on_resume_from_its_original(kind, draft_kind):
    def drafts(request):
        result = response(request)
        if request["phase"] == "interpret" and request["primary_passages"][0]["text"].startswith("Argument 0:"):
            passage = result["passages"][0]
            passage["reason"] = "The passage is truncated."
            if draft_kind == "paraphrase":
                passage["notes"][0].update(title="The opponent's position", body_md="Experience enters the argument.")
            elif draft_kind == "absent_quote":
                passage["notes"][0]["quotes"] = ["This quote never appears in the source."]
            else:
                passage["notes"] = []
        return result

    def reader_for(previous="", checkpoints=None):
        book, calls, checkpoints = setup(count=3, generate=drafts, resume=previous, checkpoints=checkpoints)
        book.chunks = [{**chunk, "kind": kind} for chunk in book.chunks]
        book.origins[0]["kind"] = kind
        return book, calls, checkpoints

    book, _, checkpoints = reader_for()
    def initial(prompt, validate, timeout):
        request = json.loads(prompt)
        answer = correction(request)
        finding = ("note_1: The draft quote is absent from the source." if draft_kind == "absent_quote"
                   else "The draft omitted the author's objection.")
        answer["unresolved_issues"] = [finding]
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(book, initial)
    with pytest.raises(PendingPassagesRemaining):
        book.run()
    initial_plans = checkpoints["new", "semantic-state"]["plans"]

    resumed, calls, _ = reader_for("new", checkpoints)
    resumed.job_id = "resumed"
    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        if request["phase"] == "source-repair":
            answer = correction(request)
            note, = answer["passages"][0]["notes"]
            note["title"] = "“The opponent claims innate knowledge”"
            original = note["body_md"]
            note["body_md"] += " This extra claim does not occur in the source."
            with pytest.raises(ValueError, match="Substantiate"):
                validate(answer)
            note["body_md"] = original
        elif request["phase"] == "source-audit":
            answer = {"assessment": "The original supports the argument.", "changes": [],
                      "evidence_quote": request["original"]["text"], "unresolved_issues": []}
        else:
            answer = {"summary": "The claims have been checked."}
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(resumed, review)
    result, _ = resumed.run()
    assert result["reviewed"] and len(result["coverage"]) == 3
    assert not any(request["phase"] == "interpret" for request in calls)
    final = checkpoints["resumed", "semantic-state"]
    assert final["completed"] and not final["review_drafts"]
    assert all(final["plans"][key] == value for key, value in initial_plans.items())


@pytest.mark.parametrize("old_draft", ["partial_quote", "literal_title", "second_note", "first_note_finding"])
def test_reconstruction_honours_the_explicit_amendment_and_previous_evidence(old_draft):
    from backend.domains.llm_wiki.passage_repair import bind_reviewed_interpretation
    from backend.tests.test_reading_pdf_page_context import chunk, segment

    primary = segment("test-s1-a", 1, 1, "The estimate holds for the first group.")
    adjacent = segment("test-s2-a", 1, 2, "The estimate assumes equivalent calibration.")
    gap = segment("test-s3-a", 1, 3, "The samples came from one district.")
    qualification = "The cooling unit remained switched off."
    other = segment("test-s4-a", 1, 4, f"Temperatures are in degrees Celsius. {qualification}")
    chunks = [chunk("test", s, kind="text") for s in (primary, adjacent, gap, other)]

    def note(title, body, quotes):
        return {"title": title, "body_md": body, "quotes": quotes, "properties": {}}

    first = note("An estimate for the first group", "The experiment compares one group.", [primary["text"]])
    second = note("Calibration", "The equipment was identically calibrated.", [primary["text"], adjacent["text"]])
    partial_quote = old_draft in {"partial_quote", "literal_title"}
    multiple_notes = old_draft in {"second_note", "first_note_finding"}
    if partial_quote:
        first["body_md"] += f" {qualification}"
        first["quotes"].append(qualification)
        if old_draft == "literal_title":
            first["title"] = primary["text"]
    retained = [first, second] if multiple_notes else [first]
    original = {"reason": "The passage is truncated.", "notes": retained, "needs_specialist": True}
    draft = {"passages": [original], "questions": [], "warnings": [], "themes": [], "contradictions": []}
    book, _, _ = setup()
    book.chunks = chunks

    def review(prompt, validate, timeout):
        original_text, qualifier = primary["text"], adjacent["text"]
        title = first["title"] if old_draft == "literal_title" else "“the first group”"
        proposed = note(title, f"{original_text} {qualifier}", [original_text, qualifier])
        answer = {"evidence_quote": original_text, "unresolved_issues": [],
                  "passages": [{"reason": "The estimate assumes equivalent calibration.", "notes": [proposed]}],
                  "amendments": [{"retained_note": 1, "replacement_note": 1, "reason": "Include the condition.",
                                  "evidence_quote": original_text}],
                  "resolution_proofs": {"issue_1": {"note": len(retained), "reason": "Include the condition.",
                                                    "evidence_quote": original_text}}}
        if partial_quote:
            with pytest.raises(ValueError, match="Substantiate"):
                validate(answer)
            proposed["body_md"] += "\n\n" + other["text"]
            proposed["quotes"].append(other["text"])
        if old_draft == "first_note_finding":
            answer["amendments"][0]["retained_note"] = 2
            with pytest.raises(ValueError, match="Substantiate"):
                validate(answer)
            answer["amendments"][0]["retained_note"] = 1
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(book, review)
    selected = chunks[0]
    finding = "The draft omitted the calibration condition."
    if old_draft == "first_note_finding":
        finding = f"note_1: {finding}"
    plans, _ = bind_reviewed_interpretation(
        book, book.dependencies.reviewer, [selected], [primary, other], draft,
        prior_issues={(selected["id"], primary["id"]): finding},
    )
    saved = plans[selected["id"]]["notes"]
    if multiple_notes:
        assert len(saved) == 2 and saved[0]["body_md"] == second["body_md"]
    else:
        assert qualification in saved[0]["body_md"]
        assert any(c["segment_id"] == other["id"] for c in saved[0]["citations"])


@pytest.mark.parametrize("original_kind", ["retained_sibling", "absent_quote", "unlocatable_quote"])
@pytest.mark.parametrize("prior_finding", [False, True])
def test_repair_preserves_grounded_draft_evidence(original_kind, prior_finding):
    from backend.domains.llm_wiki.passage_repair import bind_reviewed_interpretation
    from backend.tests.test_reading_pdf_page_context import chunk, segment

    primary = segment("alpha-s1-a", 1, 1, "The estimate depends on calibration.")
    neighbour = segment("alpha-s2-b", 1, 2, "The original applies to matching instruments.")
    bridge = segment("alpha-s3-c", 1, 3, "All samples were read the same day.")
    cooling = segment("alpha-s4-d", 1, 4, "The cooling unit remained switched off.")
    book, _, _ = setup()
    book.chunks = [chunk("alpha", item, kind="text") for item in (primary, neighbour, bridge, cooling)]

    def note(title, body, quotes):
        return {"title": title, "body_md": body, "quotes": quotes, "properties": {}}

    retained_sibling = original_kind == "retained_sibling"
    equipment = note("Cooling", cooling["text"], [primary["text"], cooling["text"]])
    if retained_sibling:
        original = [note("Estimate", "Calibration affects the reading.", [primary["text"]]), equipment]
    else:
        original = [equipment]
        invalid = bridge["text"] if original_kind == "unlocatable_quote" else "This quotation does not occur in the originals."
        equipment["quotes"].append(invalid)
    draft = {"passages": [{"reason": "The passage is truncated.", "notes": original, "needs_specialist": True}],
             "questions": [], "warnings": [], "themes": [], "contradictions": []}

    def review(prompt, validate, timeout):
        text, condition = primary["text"], neighbour["text"]
        amended = note("“matching instruments”", f"{text} {condition}", [text, condition])
        answer = {"evidence_quote": text, "unresolved_issues": [],
                  "passages": [{"reason": "The measurements assume matching equipment.", "notes": [amended]}]}
        if prior_finding:
            answer["resolution_proofs"] = {"issue_1": {"note": 1, "reason": "State the condition.", "evidence_quote": text}}
        if retained_sibling:
            answer["amendments"] = [{"retained_note": i, "replacement_note": i, "reason": "Review the equipment.",
                                     "evidence_quote": text} for i in (1, 2)]
            answer["passages"][0]["notes"].append({**amended, "title": "Calibration"})
            with pytest.raises(ValueError, match="previous source evidence"):
                validate(answer)
            answer["amendments"].pop()
            answer["passages"][0]["notes"].pop()
            if prior_finding:
                answer["resolution_proofs"]["issue_1"]["note"] = 2
        else:
            with pytest.raises(ValueError, match="previous source evidence"):
                validate(answer)
            amended["body_md"] += "\n\n" + cooling["text"]
            amended["quotes"].append(cooling["text"])
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(book, review)
    if original_kind == "unlocatable_quote":
        def citation_issues(notes, origins):
            return [["This quote cannot be located on the page."] if any(c["quote"] == bridge["text"] for c in n["citations"])
                    else [] for n in notes]

        book.dependencies.citation_issues = citation_issues
    selected = book.chunks[0]
    findings = {(selected["id"], primary["id"]): "note_1: The draft omitted the calibration condition."} if prior_finding else {}
    plans, _ = bind_reviewed_interpretation(book, book.dependencies.reviewer, [selected], [primary, bridge, cooling], draft,
        prior_issues=findings)
    assert any(c["segment_id"] == cooling["id"] for n in plans[selected["id"]]["notes"] for c in n["citations"])


@pytest.mark.parametrize(("next_page", "retained_title", "punctuated"),
                         [(2, False, False), (2, True, False), (2, True, True), (3, False, False)])
def test_reconstruction_needs_the_printed_page_and_a_qualified_title(next_page, retained_title, punctuated):
    from backend.domains.llm_wiki.passage_repair import bind_reviewed_interpretation
    from backend.tests.test_reading_pdf_page_context import chunk, segment

    left = segment("test-s1-a", 1, 1, "The estimate is always valid." if punctuated else "The estimate is always valid")
    condition = "The previous claim applies only if" if punctuated else "only if"
    right = segment("test-s2-a", next_page, 1, f"{condition} both temperatures are equal.")
    chunks = [chunk("test", left), chunk("test", right)]
    book, _, _ = setup()
    book.chunks = chunks
    old = [{"title": left["text"], "body_md": "There is a general estimate.", "quotes": [left["text"]],
            "properties": {}}] if retained_title else []
    draft = {"passages": [{"reason": "The passage is truncated.", "notes": old, "needs_specialist": True}],
             "questions": [], "warnings": [], "themes": [], "contradictions": []}

    def review(prompt, validate, timeout):
        note = {"title": left["text"], "body_md": f'{left["text"]} {right["text"]}',
                "quotes": [left["text"], right["text"]], "properties": {}}
        answer = {"evidence_quote": left["text"], "unresolved_issues": [],
                  "passages": [{"reason": "The estimate is conditional on equal temperatures.", "notes": [note]}],
                  "resolution_proofs": {"issue_1": {"note": 1, "reason": "Keep the condition.",
                                                    "evidence_quote": left["text"]}}}
        if retained_title:
            answer["amendments"] = [{"retained_note": 1, "replacement_note": 1,
                                    "reason": "Keep the condition.", "evidence_quote": left["text"]}]
        with pytest.raises(ValueError, match="Substantiate"):
            validate(answer)
        note["title"] = "“both temperatures are equal”"
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(book, review)
    selected = chunks[0]
    arguments = dict(prior_issues={(selected["id"], left["id"]): "The draft omitted the condition."})
    if next_page == 3:
        with pytest.raises(ValueError, match="Substantiate"):
            bind_reviewed_interpretation(book, book.dependencies.reviewer, [selected], [left], draft, **arguments)
    else:
        plans, _ = bind_reviewed_interpretation(book, book.dependencies.reviewer, [selected], [left], draft, **arguments)
        assert "only if" in plans[selected["id"]]["notes"][0]["body_md"]


@pytest.mark.parametrize("scoped", [False, True])
def test_reconstruction_only_joins_physically_consecutive_pdf_pages(scoped):
    from backend.domains.llm_wiki.passage_repair import bind_reviewed_interpretation
    from backend.tests.test_reading_pdf_page_context import chunk, segment

    first = segment("gap-s1-a", 1, 1, "The first group showed a stable reading.")
    second = segment("gap-s2-b", 2, 1, "The next measurement is valid")
    fourth = segment("gap-s3-c", 4, 1, "only if both temperatures are equal.")
    book, _, _ = setup()
    book.chunks = [chunk("gap", source) for source in (first, second, fourth)]
    prefix = "Background on the measurement.\n\n" if scoped else ""
    target = "The readings stayed identical."
    body = f"{prefix}{target} {fourth['text']}" if scoped else "The first measurement was consistent."
    original = {"title": first["text"], "body_md": body,
                "quotes": [first["text"], fourth["text"]], "properties": {}}
    draft = {"passages": [{"reason": "The passage is truncated.", "notes": [original], "needs_specialist": True}],
             "questions": [], "warnings": [], "themes": [], "contradictions": []}

    def review(prompt, validate, timeout):
        title = first["text"] if scoped else "“stable reading”"
        note = {"title": title, "body_md": prefix + " ".join(s["text"] for s in (first, second, fourth)),
                "quotes": [s["text"] for s in (first, second, fourth)], "properties": {}}
        answer = {"evidence_quote": first["text"], "unresolved_issues": [],
                  "passages": [{"reason": "The original reports a stable reading.", "notes": [note]}],
                  "amendments": [{"retained_note": 1, "replacement_note": 1,
                                  "reason": "Retain the original observation.", "evidence_quote": first["text"]}],
                  "resolution_proofs": {"issue_1": {"note": 1, "reason": "Keep the observation grounded.",
                                                    "evidence_quote": first["text"]}}}
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(book, review)
    selected = book.chunks[0]
    finding = f'Body: "{target}"' if scoped else "The previous draft needs its original context."
    with pytest.raises(ValueError, match="Substantiate"):
        bind_reviewed_interpretation(book, book.dependencies.reviewer, [selected], [first, fourth], draft,
            prior_issues={(selected["id"], first["id"]): finding})


def test_an_independent_complete_pdf_statement_can_be_recovered_despite_a_missing_neighbour():
    from backend.domains.llm_wiki.passage_repair import bind_reviewed_interpretation
    from backend.tests.test_reading_pdf_page_context import chunk, segment

    first = segment("gap-s1-a", 1, 1, "The first group showed a stable reading.")
    third = segment("gap-s2-b", 3, 1, "The second apparatus was repaired the next day.")
    book, _, _ = setup()
    book.chunks = [chunk("gap", first), chunk("gap", third)]
    draft = {"passages": [{"reason": "The passage is truncated.", "notes": [], "needs_specialist": True}],
             "questions": [], "warnings": [], "themes": [], "contradictions": []}

    def review(prompt, validate, timeout):
        text = first["text"]
        answer = {"evidence_quote": text, "unresolved_issues": [],
                  "passages": [{"reason": "The first group produced stable measurements.", "notes": [
                      {"title": text, "body_md": text, "quotes": [text], "properties": {}}]}],
                  "resolution_proofs": {"issue_1": {"note": 1, "reason": "Observe the complete first statement.",
                                                    "evidence_quote": text}}}
        validate(answer)
        return encoded(answer), "reviewer"

    attach_reviewer(book, review)
    selected = book.chunks[0]
    plans, _ = bind_reviewed_interpretation(book, book.dependencies.reviewer, [selected], [first], draft,
        prior_issues={(selected["id"], first["id"]): "The draft did not account for the original finding."})
    assert plans[selected["id"]]["notes"][0]["body_md"] == first["text"]


def test_oversized_correction_is_rejected_before_caching_and_retried_alone():
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.services.llm_wiki_reading_runtime import token_bound

    def draft(request):
        result = response(request)
        result["passages"][0]["reason"] = "The passage is truncated."
        return result

    attempts = []
    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        attempts.append(request["phase"])
        answer = correction(request)
        if len(attempts) == 1:
            answer["passages"][0]["notes"][0]["body_md"] = "The author disagrees with the objection. " * 104
        validate(answer)
        return encoded(answer), "reviewer-model"

    def engine(book):
        attach_reviewer(book, review)
        book.dependencies.reviewer.input_budget = 4700
        book.dependencies.reviewer.count_tokens = token_bound
        return SemanticReader(book)

    book, _, checkpoints = setup(count=3, generate=draft)
    with pytest.raises(PendingPassagesRemaining):
        engine(book).extract("Argument")
    pending, = checkpoints["new", "semantic-state"]["review_drafts"].values()
    issue, = pending["issues"].values()
    assert "exceed the reviewer's context" in issue["reason"]
    assert not any(key.startswith("passage-repair-") for _, key in checkpoints)
    resumed, reader_calls, _ = setup(count=3, checkpoints=checkpoints, resume="new", generate=draft)
    resumed.job_id = "resumed"
    active = engine(resumed)
    active.extract("Argument")
    assert not reader_calls and attempts == ["source-repair", "source-repair"] and len(active.state["plans"]) == 3


def test_boundary_and_oversized_drafts_in_same_batch_are_independently_repaired():
    from backend.domains.llm_wiki.semantic_reading import SemanticReader
    from backend.services.llm_wiki_reading_runtime import token_bound

    def draft(request):
        answer = response(request)
        answer["passages"][0]["reason"] = "El fragmento está truncado."
        answer["passages"][1]["notes"][0]["body_md"] = "The author disagrees with the objection. " * 104
        return answer

    originals = []
    def reviewer(prompt, validate, timeout):
        request = json.loads(prompt)
        originals.append(request["primary_passages"][0]["text"])
        if request["primary_passages"][0]["text"].startswith("Argument 1:"):
            assert "omitted" in request["rejected_draft"]
        answer = correction(request)
        validate(answer)
        return encoded(answer), "reviewer-model"

    book, calls, _ = setup(count=3, generate=draft)
    attach_reviewer(book, reviewer)
    book.dependencies.reviewer.input_budget = 4700
    book.dependencies.reviewer.count_tokens = token_bound
    active = SemanticReader(book)
    active.extract("Argument")
    assert len(calls) == 1 and sorted(originals) == [s["text"] for s in book.origins[0]["segments"][:2]]
    assert len(active.state["plans"]) == 3
    assert active.state["plans"]["chunk-3"]["notes"][0]["title"] != "The objection and its qualification"


def test_specialist_cannot_silently_drop_a_supported_sibling_note():
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

    def draft(request):
        answer = response(request)
        valid, = answer["passages"][0]["notes"]
        valid["title"] = "The editors signed the objections"
        answer["passages"][0]["notes"].append({**valid, "title": "Publication year", "quotes": ["Invented year"]})
        return answer

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        assert request["retained_notes"] == [{"number": 1, "title": "The editors signed the objections"}]
        fixed = correction(request)
        fixed["passages"][0]["notes"][0]["title"] = "Corrected publication year"
        with pytest.raises(ValueError, match="exact primary quotation"):
            validate({**fixed, "amendments": [{"retained_note": 1, "replacement_note": 0, "reason": "Drop it.",
                                                "evidence_quote": "Not in the source"}]})
        fixed["amendments"] = []
        validate(fixed)
        return encoded(fixed), "reviewer-model"

    book, _, _ = setup(count=2, generate=draft)
    attach_reviewer(book, review)
    active = SemanticReader(book)
    active.extract("Argument")
    assert [n["title"] for n in active.state["plans"]["chunk-1"]["notes"]] == [
        "The editors signed the objections", "Corrected publication year"]


def test_verified_specialist_repair_resolves_the_reader_escalation_flag():
    from backend.domains.llm_wiki.semantic_reading import SemanticReader

    simultaneous = Barrier(4)
    def reject(request):
        answer = response(request)
        for passage in answer['passages']:
            passage.update(needs_specialist=True, reason="The fragment is truncated.")
        return answer

    def review(prompt, validate, timeout):
        request = json.loads(prompt)
        assert request['phase'] == 'source-repair'
        simultaneous.wait(timeout=5)
        answer = correction(request)
        validate(answer)
        return encoded(answer), 'reviewer-model'

    reader, _, _ = setup(count=4, generate=reject)
    attach_reviewer(reader, review)
    engine = SemanticReader(reader)
    engine.extract('Grounded overview')
    assert len(engine.state['plans']) == 4
    assert all(not item['review_passages'] for item in engine.state['observations'].values())


def test_validate_preserved_evidence_reports_missing_verbatim_quote_in_body_md():
    from backend.domains.llm_wiki.passage_repair_notes import validate_preserved_evidence

    quote = "Independientemente del software elegido, es esencial considerar la portabilidad."
    sources = [{"id": "s1", "text": quote}]
    old = {
        "body_md": f'La fuente señala el criterio general. "{quote}"',
        "citations": [{"segment_id": "s1", "quote": quote}],
    }
    paraphrased = {
        "body_md": "Sea cual sea el software elegido, hay que valorar la portabilidad.",
        "citations": [{"segment_id": "s1", "quote": quote}],
    }
    with pytest.raises(ValueError, match="inside body_md as well as in citations"):
        validate_preserved_evidence([paraphrased], [old], [], sources)

    dropped_citation = {
        "body_md": "Sea cual sea el software elegido, hay que valorar la portabilidad.",
        "citations": [],
    }
    with pytest.raises(ValueError, match=r"^Substantiate the correction while preserving its previous source evidence$"):
        validate_preserved_evidence([dropped_citation], [{"body_md": "Resumen previo.", "citations": old["citations"]}], [], sources)

    preserved = {
        "body_md": f'Sea cual sea el software elegido, conviene recordar: "{quote}"',
        "citations": [{"segment_id": "s1", "quote": quote}],
    }
    validate_preserved_evidence([preserved], [old], [], sources)

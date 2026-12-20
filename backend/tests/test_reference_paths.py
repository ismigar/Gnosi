from backend.domains.llm_wiki.audit_reference_context import (
    bound_references,
    reference_source_key,
    save_references,
)
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key
from backend.tests.test_grouped_book_audits import setup, configure, decisions, resolved
from backend.domains.llm_wiki import independent_review as ir


def test_split_note_and_coverage_rebind_the_numbered_finding(monkeypatch):
    calls = []
    size_checks = []

    def answer(req):
        if "originals" in req:
            ds = decisions(req)
            number = req["passages"]["passage_2"]["primary"]
            ds["passage_2"]["unresolved_issues"] = [
                f"Look at original {number} and its exact language."
            ]
            return ds
        if req["phase"] == "source-synthesis":
            return {"summary": "The opponent advances the claim."}
        calls.append(
            (req.get("coverage"), req.get("prior_review_references"), req["instruction"][:105])
        )
        return {
            **resolved(req),
            "assessment": "The opponent advances the claim.",
            "evidence_quote": req["original"]["text"],
            "changes": [],
            "unresolved_issues": [],
        }

    reader, _, saved = setup(count=3)
    configure(reader, answer)
    orig = ir.fits_review

    def fits(reviewer, phase, title, lang, payload, **kw):
        if (
            phase == "source-audit"
            and payload.get("prior_review_references")
            and "separate coverage pass" not in payload["instruction"]
            and "reviewed_claims" not in payload
        ):
            size_checks.append(payload["prior_review_references"])
            return False
        return orig(reviewer, phase, title, lang, payload, **kw)

    monkeypatch.setattr(ir, "fits_review", fits)
    assert reader.run()[0]["reviewed"]
    assert (
        size_checks
        and len(calls) >= 2
        and all(m and m["past_original_to_current"].get("2") == 1 for _, m, _ in calls)
    )


def test_ambiguous_and_mismatched_attachment_owners_are_withheld():
    from backend.domains.llm_wiki.audit_reference_context import bound_references, save_references
    from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key

    a = {
        "id": "p1",
        "text": "A literal",
        "origin_label": "Same",
        "locator": {"page": 4, "paragraph": 2},
        "origin_id": "A",
    }
    b = {**a, "origin_id": "B"}
    findings = ["Check original 1."]
    saved = save_references(
        "occ", findings, [segment_source_key(a)], {"primary": 1, "support": [], "drafts": []}, []
    )
    r = bound_references(saved, "occ", findings, [a, b])
    assert r["past_original_to_current"] == {}
    from backend.domains.llm_wiki.audit_reference_context import reference_source_key

    saved = save_references(
        "occ", findings, [reference_source_key(a)], {"primary": 1, "support": [], "drafts": []}, []
    )
    assert bound_references(saved, "occ", findings, [a, b])["past_original_to_current"] == {"1": 1}
    assert bound_references(saved, "occ", findings, [b])["past_original_to_current"] == {}
    assert bound_references(saved, "occ", findings, [a, a])["past_original_to_current"] == {}


def test_real_ambiguous_index():
    from backend.domains.llm_wiki.pdf_page_context import ambiguous_pdf_segments

    s = dict(
        id="same-imported-id", text="An identical passage", locator={"page": 1, "paragraph": 1}
    )
    chunks = [
        dict(kind="pdf", origin_id=o, origin_label="Same.pdf", segments=[dict(s)])
        for o in ["A", "B"]
    ]
    ambiguous = ambiguous_pdf_segments(chunks)
    bare = {**s, "origin_label": "Same.pdf"}
    f = ["Use original 1."]
    saved = save_references(
        "occ", f, [reference_source_key(bare)], dict(primary=1, support=[], drafts=[]), []
    )
    m = bound_references(saved, "occ", f, [bare], ambiguous)
    assert ambiguous == {segment_source_key(bare)} and m["past_original_to_current"] == {}


def test_cached_owned_group(monkeypatch):
    from backend.domains.llm_wiki import audit_groups as grp
    from backend.domains.llm_wiki.contextual_reading import ContextualReader

    received = []

    class Cut(RuntimeError):
        pass

    def make(store=None, resume=""):
        r, _, saved = setup(count=3, checkpoints=store, resume=resume)
        if resume:
            r.job_id = "resumed"
        for chunk in r.chunks:
            for s in chunk["segments"]:
                s["origin_id"] = chunk["origin_id"]

        def answer(req):
            if "originals" in req:
                received.append((r.job_id, req["source_binding"]))
                return decisions(req)
            return {"summary": "Argument 0: The opponent claims innate knowledge; experience contradicts this."}

        configure(r, answer)
        return r, saved

    ask = ContextualReader.ask

    def stop_after_paid(worker, key, phase, *a, **kw):
        result = ask(worker, key, phase, *a, **kw)
        if phase == "source-audit-batch":
            raise Cut()
        return result

    pre, store = make()
    with monkeypatch.context() as m:
        m.setattr(grp, "reference_source_key", segment_source_key)
        m.setattr(ContextualReader, "ask", stop_after_paid)
        try:
            pre.run()
        except Cut:
            pass
    assert len(received) == 1
    post, _ = make(store, "new")
    assert post.run()[0]["reviewed"]
    assert len(received) == 1

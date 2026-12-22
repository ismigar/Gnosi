from backend.domains.llm_wiki.cross_fragment_units import consolidate, signature


def test_retain_distinct_originals_only_for_a_lost_evidence_group(monkeypatch):
    from backend.services import local_editorial_review
    monkeypatch.setattr(local_editorial_review, "approve", lambda cases: [])
    bodies = ["La biblioteca ofereix préstec gratuït de llibres a tots els estudiants.",
              "El jardí acull tallers de botànica per a famílies durant la primavera."]
    segments = [dict(id=str(i), text=t, locator=dict(page=i)) for i, t in enumerate(bodies, 1)]
    origins = [dict(origin_id="book", segments=segments)]
    notes = [dict(title=t, body_md=s["text"], origin_id="book", managed_key=s["id"], dimensions={},
                  source_segment_id=s["id"], citations=[dict(segment_id=s["id"], locator=s["locator"], quote=s["text"])])
             for s, t in zip(segments, ["Préstec de llibres", "Tallers de botànica"], strict=True)]
    output = dict(title=notes[0]["title"], body_md=bodies[0], citations=[1])
    joins = [[*map(signature, notes), "rewrite", dict(outputs=[output])]]
    def apply():
        return consolidate(notes, joins, [], recovery=(origins, "ca"))
    assert [n["body_md"] for n in apply()] == bodies
    assert [n["managed_key"] for n in apply()] == ["1", "2"]
    for retained in ([1, 2], [2]):
        output.update(citations=retained)
        assert [n["body_md"] for n in apply()] == bodies
    output.update(body_md=" ".join(bodies), citations=[1, 2])
    assert len(apply()) == 1
    output.update(body_md=bodies[0], citations=[1])
    segments[1]["text"] = "Una altra font"
    assert all(n["body_md"] != bodies[1] for n in apply())

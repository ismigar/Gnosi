from backend.services.reading_source_risk import audit_selection, classify, textual_risk


def test_shadow_sample_and_escalation():
    text = "The garden overlooks the shore."
    notes = [dict(title="Garden", body_md=text, thesis=["View"],
                  citations=[dict(page=i, quote=text)]) for i in range(1, 18)]
    checks = [dict(unit=f"N{i}S1", note=i, evidence=text, quote=text, page=i, status="faithful")
              for i in range(1, 17)]
    original = [dict(notes[0], title="Old"), *notes[1:]]
    checks.append(checks[4])
    def plan(rows):
        return classify(notes, original, [{"note": 2}], rows, seed="window",
                        flagged=["N3S1"], disputed={4})
    result = plan(checks)
    assert result == plan(reversed(checks))
    required = result["mandatory"]
    assert all(f"N{i}S1" in required for i in (1, 2, 3, 4, 5, 17))
    assert "N6T" in required and "N6Y1" in required
    assert len(result["sample"]) == 2 and len(result["deferred"]) == 9
    assert len(audit_selection(result, [])) == 42
    for group in ("sample", "deferred"):
        assert len(audit_selection(result, result[group][:1])) == 51


def test_sensitive_even_when_verbatim():
    for text in ("Si plou, torna.", "No hi havia llum.", "Llegó porque quiso.",
                 "It rose 15%.", "Elle ne revient jamais.", "It may happen."):
        assert textual_risk(text, text)
    assert textual_risk("A follows B.", "B follows A.")
    assert textual_risk("The cat sleeps.", "The cat sleeps...")

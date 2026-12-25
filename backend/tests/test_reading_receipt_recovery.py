"""Re-anchor receipts without reusing editorial decisions or inventing a translation."""
import pytest

from backend.services.reading_receipt_recovery import align, passages, recover_context, voice_transitions


def test_new_sentence_boundaries_preserve_old_indices():
    a, b = "A sufficiently long recorded observation.", "Another example described in full."
    assert align([dict(quote=a+" "+b)], [dict(quote=a), dict(quote=b)]) == [[0, 1]]
    assert align([dict(quote=a), dict(quote=b)], [dict(quote=a+" "+b)]) == [[0], [0]]
    with pytest.raises(ValueError):
        align([dict(quote=a)], [dict(quote=b)])


def test_quote_includes_rebuttal_and_avoids_ambiguous_evidence():
    text = "Pérez afirma que «La cultura cambia muy lentamente. Pero no siempre es así»."
    assert text in passages(text)
    assert not passages(text+" "+text)
    assert not passages(text.split(". ")[0]+".")


def test_named_age_is_kept_with_comparison_only_for_existing_subject():
    line = "Ana, ten, studies art. She compares modern art with classical paintings."
    origin = dict(segments=[dict(locator=dict(page=1), text=line)])
    edit = dict(body_md="Ana compara les pintures modernes.", attributions=[], pages=[1])
    recover_context([edit], origin, [])
    assert edit["attributions"] == [dict(page=1, quote=line)]
    edit.update(body_md="Sara compara les pintures modernes.", attributions=[])
    recover_context([edit], origin, [])
    assert not edit["attributions"]


def test_split_voice_requires_adjacent_cited_context():
    lead = "The historian Carter describes a practice that was observed in"
    mid = "The practice was first described in detail during the early twentieth century."
    text = "several cities. "+mid+" James Cooper disagrees."
    origin = dict(segments=[dict(locator=dict(page=i), text=t) for i, t in enumerate([lead, text], 1)])
    first = dict(pages=[1], body_md="Carter descriu el costum.", citations=[])
    second = dict(pages=[2], attributions=[])
    voice_transitions([first, second], origin)
    assert not second["attributions"]
    first["citations"].append(dict(page=1, quote=lead))
    voice_transitions([first, second], origin)
    assert [r["quote"] for r in second["attributions"]] == [lead, mid]

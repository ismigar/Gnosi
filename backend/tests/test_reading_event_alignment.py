"""Role and predicate changes must not survive final publication or replay."""
import pytest

from backend.domains.llm_wiki.claim_final import check_final_notes
from backend.domains.llm_wiki.claim_predicates import translation_changed
from backend.domains.llm_wiki.synthesis_grounding import supported_saved


@pytest.mark.parametrize("source,wrong,right", [
    ("Alice mailed a letter to Bob.", "Bob mailed a letter to Alice.", "A letter was sent to Bob by Alice."),
    ("Alice transferred the book to Bob.", "Bob transferred the book to Alice.", "The book was transferred to Bob by Alice."),
    ("Alice mailed a letter to Bob.", "A letter was mailed from Bob to Alice.", "A letter was mailed from Alice to Bob."),
    ("Alice transferred the book to Bob.", "The book was transferred from Bob to Alice.",
     "The book was transferred from Alice to Bob."),
    ("Alice mailed a letter from Paris to Bob.", "Paris mailed a letter from Paris to Bob.",
     "Alice mailed a letter to Bob."),
    ("Alice recently transferred the book to Bob.", "The book was recently transferred from Bob to Alice.",
     "The book was recently transferred from Alice to Bob."),
    ("Alice will transfer the book to Bob.", "The book will be transferred from Bob to Alice.",
     "The book will be transferred from Alice to Bob."),
    ("Anna lent the manuscript to Paul.", "Paul lent the manuscript to Anna.",
     "The manuscript was lent to Paul by Anna."),
    ("Anna lent Paul the manuscript.", "Anna was lent the manuscript by Paul.",
     "Paul was lent the manuscript by Anna."),
    ("La Marta va enviar una carta al Pere.", "Una carta va ser enviada pel Pere a la Marta.",
     "El text diu que la Marta va enviar una carta al Pere."),
    ("The river flows from north to south.", "The river flows from south to north.",
     "From north to south the river flows."),
    ("The narrator remembers the village.", "The narrator founded the village.",
     "The narrator recalls the village."),
    ("The doors remain closed during storms.", "The doors remain open during storms.",
     "The doors stay shut during storms."),
    ("The author rejects the proposal.", "The author welcomes the proposal.",
     "The author dismisses the proposal."),
    ("The archive houses the original letters.", "The archive sold the original letters.",
     "The original letters are kept in the archive."),
    ("La Marta va enviar una carta al Pere.", "El Pere va enviar una carta a la Marta.",
     "Una carta va ser enviada per la Marta al Pere."),
    ("The court prohibited publication of the novel.", "The court permitted publication of the novel.",
     "The court banned publication of the novel."),
])
def test_event_changes(source, wrong, right):
    assert translation_changed(source, wrong)
    assert not translation_changed(source, right)
    for field in ("title", "body_md"):
        for text, valid in ((wrong, False), (right, True)):
            note = dict(title=source, body_md=source, citations=[dict(quote=source)], review_status="approved")
            note[field] = text
            warnings = []
            check_final_notes([note], warnings)
            assert supported_saved(text, [note]) is valid
            assert bool(warnings) is not valid
            if not valid:
                assert note["review_status"] == "pending" and field in note["claim_findings"]

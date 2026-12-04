from backend.domains.llm_wiki.audit_reference_context import save_references, bound_references
from backend.domains.llm_wiki.semantic_quote_contracts import segment_source_key


def test_restore_only_owned_numbered_references_for_the_same_finding():
    def segment(identifier, text, page):
        return {
            "id": identifier,
            "origin_label": "book",
            "locator": {"page": page, "paragraph": 1},
            "text": text,
        }

    primary = segment("p", "A claim", 3)
    support = segment("s", "An earlier voice", 2)
    unrelated = segment("u", "Unrelated private passage", 19)
    duplicate = segment("different-id", "An earlier voice", 2)
    issues = ["Check who is speaking in original 2, quote 2."]
    old = [unrelated, support, primary]
    slot = {"primary": 3, "support": [2], "drafts": [{"quote_ids": [2]}]}
    quotes = [{"source": 1}, {"source": 2, "literal": "earlier voice"}]
    saved = save_references(
        "slot-owner", issues, [segment_source_key(s) for s in old], slot, quotes
    )
    result = bound_references(saved, "slot-owner", issues, [primary, support])
    assert result["past_original_to_current"] == {"2": 2, "3": 1}
    assert result["past_quotes"] == {"2": {"current_original": 2, "literal": "earlier voice"}}
    assert bound_references(saved, "different-owner", issues, [primary, support]) is None
    assert bound_references(saved, "slot-owner", ["other"], [primary, support]) is None
    reduced = bound_references(saved, "slot-owner", issues, [primary, duplicate])
    assert reduced["past_original_to_current"] == {"3": 1} and not reduced["past_quotes"]
    assert (
        bound_references(dict(saved, quotes={}), "slot-owner", issues, [primary, support]) is None
    )
    assert bound_references(None, "slot-owner", issues, [primary, support]) is None

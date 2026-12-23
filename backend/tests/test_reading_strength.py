"""Independent minimal pairs for optional editorial changes."""
import pytest

from backend.domains.llm_wiki.reading_strength import degree_changed


@pytest.mark.parametrize("original,candidate", [
    ("La pressió creix lleument.", "La pressió creix."),
    ("El equipo revisó los datos.", "El equipo revisó minuciosamente los datos."),
    ("Only adults can register.", "Adults can only register."),
    ("It probably works. It lasts.", "It works. It probably lasts."),
    ("La despesa baixa. La despesa baixa molt.", "La despesa baixa molt."),
])
def test_strength_drift(original, candidate):
    assert degree_changed([original], candidate)
    assert degree_changed([candidate], original)


def test_alignment_is_local_and_order_independent():
    originals = ["La tensió baixa lleument.", "El consum creix molt."]
    assert not degree_changed(originals, "El consum creix molt! La tensió baixa lleument.")
    assert not degree_changed(originals, "La població baixa. El sou creix.")

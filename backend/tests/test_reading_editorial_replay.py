"""Offline editorial acceptance examples using synthetic bilingual evidence only."""

from copy import deepcopy

import pytest

from backend.domains.llm_wiki import resource_thesis, synthesis_grounding as grounding


@pytest.mark.parametrize("opening", [
    "El taller va preparar 12 caixes a Girona.",
    "A Girona el taller va preparar 12 caixes.",
])
def test_editorial_copy_checks_each_link_and_the_saved_notes_without_generation(opening):
    evidence = [
        {"quote": "El taller preparó 12 cajas en Girona."},
        {"quote": "El equipo guardó los planos junto a las piezas."},
        {"quote": "Cada caja tenía una etiqueta con el destino."},
        {"quote": "El destino permitía localizar las piezas en el almacén."},
    ]
    lines = [entry["quote"] for entry in evidence]
    body = [opening, "L’equip va desar els plànols amb les peces.",
            "Cada caixa indicava la destinació.", "La destinació permetia localitzar les peces al magatzem."]
    notes = [{"body_md": text, "citations": [entry]} for text, entry in zip(body, evidence, strict=True)]
    summary = "\n".join([*body, "<resource-thesis>", *lines, "</resource-thesis>"])
    links = [{"sentence": i + 1, "finding": i % len(lines) + 1} for i in range(len(lines) * 2)]
    draft = {"summary": summary, "support": links}
    reviewed = [({}, {"notes": notes})]
    assert resource_thesis.extract(summary) == tuple(lines)
    assert grounding.supported_saved(summary, notes)
    assert grounding.disputes(draft, evidence, reviewed) == []
    wrong_link = deepcopy(draft)
    wrong_link["support"][0]["finding"] = 2
    assert [n for n, _, _ in grounding.disputes(wrong_link, evidence, reviewed)] == [1]
    wrong_value = {**draft, "summary": summary.replace("12", "21", 1)}
    assert not grounding.supported_saved(wrong_value["summary"], notes)
    assert [n for n, _, _ in grounding.disputes(wrong_value, evidence, reviewed)] == [1]

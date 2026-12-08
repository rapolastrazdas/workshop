"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-06 Semantinė paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-040 · TS-06 · V · planuojamas
# Įvestis: Korta su 3 užklausą atitinkančiomis būsenomis; dvipusė korta
# Laukiama: Korta rezultatuose vieną kartą su didžiausiu panašumu; dvipusės kortos pusės sujungtos;
#   rikiuojama mažėjančiai
# @pytest.mark.ta("TA-040")
# @pytest.mark.req("FR-19")

# TA-041 · TS-06 · V · planuojamas
# Įvestis: Būsenos, kurių panašumas žemiau ir virš slenksčio; slenkstis pakeičiamas konfigūracijoje
# Laukiama: Grąžinamos tik būsenos virš slenksčio; pakeitus slenkstį keičiasi rezultatų skaičius
# @pytest.mark.ta("TA-041")
# @pytest.mark.req("FR-19", "NFR-56")

import math

import pytest

from app.domain import semantic_search
from app.domain.semantic_search import CardMatch, score_cards


def along(similarity: float, axis: int = 1) -> list[float]:
    """Vienetinis vektorius, kurio panašumas į [1, 0, 0] lygus similarity."""
    rest = math.sqrt(1 - similarity ** 2)
    return [similarity, rest if axis == 1 else 0.0, rest if axis == 2 else 0.0]


def state(card_id: str, vector: list[float], ability: str, face: int | None = None, text: str = "") -> dict:
    return {"vector": vector, "payload": {"card_id": card_id, "ability_text": ability,
                                          "text": text or f"Creates: {ability}", "face": face}}


QUERY = [1.0, 0.0, 0.0]


@pytest.mark.ta("TA-040")
@pytest.mark.req("FR-19", "NI-14.3")
def test_card_is_listed_once_with_its_nearest_state_and_faces_are_merged():
    states = [
        state("draw", along(0.71), "Whenever a creature dies, draw a card."),
        state("draw", along(0.93), "When this creature dies, draw a card."),
        state("draw", along(0.80), "Sacrifice a creature: Draw a card."),
        # Dvipusė korta: abiejų pusių būsenos turi tą patį Oracle ID.
        state("mdfc", along(0.85), "Front face ability.", face=0),
        state("mdfc", along(0.88), "Back face ability.", face=1),
        state("other", along(0.75), "Other ability."),
    ]
    matches = score_cards(QUERY, states, threshold=0.5)
    assert [(m.card_id, m.ability_text) for m in matches] == [
        ("draw", "When this creature dies, draw a card."),
        ("mdfc", "Back face ability."),
        ("other", "Other ability."),
    ]
    assert [round(m.similarity, 4) for m in matches] == [0.93, 0.88, 0.75]


@pytest.mark.ta("TA-041")
@pytest.mark.req("FR-19", "NFR-56", "NI-14.2")
def test_only_cards_above_the_configured_threshold_are_returned(monkeypatch):
    states = [state("a", along(0.9), "A"), state("b", along(0.7), "B"), state("c", along(0.5), "C"),
              state("c", along(0.4), "C2")]
    monkeypatch.delenv("SEMANTIC_SEARCH_THRESHOLD", raising=False)
    model_threshold = semantic_search.configured_threshold(0.6)
    assert model_threshold == 0.6
    assert [m.card_id for m in score_cards(QUERY, states, model_threshold)] == ["a", "b"]
    monkeypatch.setenv("SEMANTIC_SEARCH_THRESHOLD", "0.45")
    lowered = semantic_search.configured_threshold(0.6)
    assert lowered == 0.45
    matches = score_cards(QUERY, states, lowered)
    assert [m.card_id for m in matches] == ["a", "b", "c"]
    assert matches[-1].ability_text == "C"


@pytest.mark.req("FR-19")
def test_query_describing_two_states_matches_a_card_that_has_both():
    """„frog draw“: „Frog“ – kortos kūno būsenoje, „draw a card“ – gebėjimo būsenoje."""
    query = [1 / math.sqrt(2), 1 / math.sqrt(2), 0.0]
    states = [
        state("frog-draw", [1.0, 0.0, 0.0], "", text="Creates: Creature — Frog, power 1, toughness 1, mana value 2"),
        state("frog-draw", [0.0, 1.0, 0.0], "When this creature enters, draw a card."),
        state("frog-draw", [0.0, 0.0, 1.0], "Flying"),
        state("only-draw", [0.0, 1.0, 0.0], "Draw a card."),
        state("only-frog", [1.0, 0.0, 0.0], "", text="Creates: Creature — Frog"),
    ]
    match, = score_cards(query, states, threshold=0.8)
    assert match.card_id == "frog-draw"
    assert match.similarity == pytest.approx(1.0)
    assert match.ability_text == ("Creature — Frog, power 1, toughness 1, mana value 2"
                                  " / When this creature enters, draw a card.")


@pytest.mark.req("FR-19")
def test_states_that_do_not_bring_the_card_closer_are_not_combined():
    similarity, chosen = semantic_search.combine_states(QUERY, [
        state("x", along(0.9), "Best"), state("x", along(0.9, axis=2), "Same direction"),
        state("x", [0.0, -1.0, 0.0], "Opposite"),
    ])
    assert [s["payload"]["ability_text"] for s in chosen][0] == "Best"
    assert similarity >= 0.9
    assert "Opposite" not in [s["payload"]["ability_text"] for s in chosen]

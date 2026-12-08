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

import pytest

from app.domain import semantic_search
from app.domain.semantic_search import CardMatch, group_by_card


def state(card_id: str, score: float, ability: str, face: int | None = None) -> dict:
    return {"score": score, "payload": {"card_id": card_id, "ability_text": ability, "text": f"state of {ability}",
                                         "face": face}}


@pytest.mark.ta("TA-040")
@pytest.mark.req("FR-19", "NI-14.3")
def test_card_is_listed_once_with_its_nearest_state_and_faces_are_merged():
    states = [
        state("draw", 0.71, "Whenever a creature dies, draw a card."),
        state("draw", 0.93, "When this creature dies, draw a card."),
        state("draw", 0.80, "Sacrifice a creature: Draw a card."),
        # Dvipusė korta: abiejų pusių būsenos turi tą patį Oracle ID.
        state("mdfc", 0.85, "Front face ability.", face=0),
        state("mdfc", 0.88, "Back face ability.", face=1),
        state("other", 0.75, "Other ability."),
    ]
    matches = group_by_card(states, threshold=0.5)
    assert matches == [
        CardMatch("draw", 0.93, "When this creature dies, draw a card."),
        CardMatch("mdfc", 0.88, "Back face ability."),
        CardMatch("other", 0.75, "Other ability."),
    ]
    assert [m.similarity for m in matches] == sorted((m.similarity for m in matches), reverse=True)


@pytest.mark.ta("TA-041")
@pytest.mark.req("FR-19", "NFR-56", "NI-14.2")
def test_only_states_above_the_configured_threshold_are_returned(monkeypatch):
    states = [state("a", 0.9, "A"), state("b", 0.7, "B"), state("c", 0.5, "C"), state("c", 0.4, "C2")]
    monkeypatch.delenv("SEMANTIC_SEARCH_THRESHOLD", raising=False)
    model_threshold = semantic_search.configured_threshold(0.6)
    assert model_threshold == 0.6
    assert [m.card_id for m in group_by_card(states, model_threshold)] == ["a", "b"]
    monkeypatch.setenv("SEMANTIC_SEARCH_THRESHOLD", "0.45")
    lowered = semantic_search.configured_threshold(0.6)
    assert lowered == 0.45
    matches = group_by_card(states, lowered)
    assert [m.card_id for m in matches] == ["a", "b", "c"]
    assert matches[-1].ability_text == "C"


@pytest.mark.req("FR-19")
def test_state_text_is_used_when_ability_text_is_missing():
    match, = group_by_card([{"score": 0.9, "payload": {"card_id": "x", "text": "a creature dies"}}], 0.5)
    assert match.ability_text == "a creature dies"

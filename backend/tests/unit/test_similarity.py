"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-07 Panašių kortų paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

import math

import pytest

from app.domain.similar_search import rank_similar

CHOSEN = "00000000-0000-0000-0000-000000000001"
A, B, C = (f"00000000-0000-0000-0000-00000000000{n}" for n in (2, 3, 4))


def point(n: int, card: str, kind: str, vector: list[float]) -> dict:
    return {"id": f"00000000-0000-0000-0001-{n:012d}", "vector": vector,
            "payload": {"card_id": card, "kind": kind, "ability_text": f"ability {n}"}}


CHOSEN_STATES = [point(1, CHOSEN, "requires", [1.0, 0.0, 0.0]), point(2, CHOSEN, "creates", [0.0, 1.0, 0.0])]


# TA-046 · TS-07 · V
# Įvestis: Korta su 2 būsenomis, fiktyvūs vektoriai
# Laukiama: Panašumas = geriausių atitikmenų vidurkis; lyginamos tik tos pačios rūšies būsenos
#   (reikalaujama ↔ reikalaujama)
@pytest.mark.ta("TA-046")
@pytest.mark.req("FR-20")
def test_similarity_is_mean_of_best_matches_of_the_same_kind():
    candidates = [
        # A kuriama būsena sutampa su pasirinktos kortos reikalaujama, bet skirtingos rūšys nelyginamos.
        point(10, A, "requires", [0.8, 0.6, 0.0]),
        point(11, A, "creates", [1.0, 0.0, 0.0]),
        point(12, A, "creates", [0.6, 0.8, 0.0]),
        # B neturi reikalaujamų būsenų: tos būsenos atitikmuo laikomas 0.
        point(20, B, "creates", [0.0, 1.0, 0.0]),
    ]
    ranked = {item.card_id: item.similarity for item in rank_similar(CHOSEN, CHOSEN_STATES, candidates, -1)}
    assert ranked[A] == pytest.approx((0.8 + 0.8) / 2)
    assert ranked[B] == pytest.approx((0 + 1.0) / 2)


# TA-047 · TS-07 · V + I
# Įvestis: Paieška pagal „Lightning Bolt“
# Laukiama: Pati korta į rezultatus neįtraukta; tik kortos virš slenksčio; rikiuojama mažėjančiai;
#   prie kiekvienos – panašiausio gebėjimo tekstas
@pytest.mark.ta("TA-047")
@pytest.mark.req("FR-20")
def test_ranking_excludes_the_card_keeps_threshold_and_names_the_closest_ability():
    candidates = [
        *CHOSEN_STATES,
        point(10, A, "requires", [0.6, 0.8, 0.0]),     # 0.6
        point(11, A, "creates", [0.0, 1.0, 0.0]),      # 1.0 → vidurkis 0.8
        point(20, B, "requires", [1.0, 0.0, 0.0]),     # 1.0
        point(21, B, "creates", [0.0, 1.0, 0.0]),      # 1.0 → vidurkis 1.0
        point(30, C, "requires", [0.0, 0.0, 1.0]),     # 0
        point(31, C, "creates", [0.0, 0.6, 0.8]),      # 0.6 → vidurkis 0.3
    ]
    ranked = rank_similar(CHOSEN, CHOSEN_STATES, candidates, 0.75)
    assert [item.card_id for item in ranked] == [B, A]
    assert ranked[0].similarity == pytest.approx(1.0)
    assert ranked[1].similarity == pytest.approx(0.8)
    # Paaiškinime – visų panaudotų būsenų tekstai, pradedant geriausiu atitikmeniu.
    assert ranked[1].ability_text == "ability 11 / ability 10"
    assert rank_similar(CHOSEN, [], candidates, 0) == []


@pytest.mark.req("FR-20")
def test_one_state_can_be_matched_by_a_combination_of_another_cards_states():
    """Pasirinktos kortos būsena „Frog, kai įeina – traukia kortą“ atitinka kitos kortos kūno („Frog“) ir
    gebėjimo („draw a card“) būsenų derinį, nors nė viena atskirai jos neatitinka."""
    chosen = [point(1, CHOSEN, "creates", [1 / math.sqrt(2), 1 / math.sqrt(2), 0.0])]
    candidates = [
        point(10, A, "creates", [1.0, 0.0, 0.0]),       # kūnas „Frog“
        point(11, A, "creates", [0.0, 1.0, 0.0]),       # „draw a card“
        point(12, A, "creates", [0.0, 0.0, 1.0]),       # nesusijęs gebėjimas – nepridedamas
        point(20, B, "creates", [1.0, 0.0, 0.0]),       # tik „Frog“
        point(30, C, "requires", [0.0, 1.0, 0.0]),      # kita rūšis nelyginama
    ]
    ranked = rank_similar(CHOSEN, chosen, candidates, 0.8)
    assert [item.card_id for item in ranked] == [A]
    assert ranked[0].similarity == pytest.approx(1.0)
    assert ranked[0].ability_text == "ability 10 / ability 11"
    assert rank_similar(CHOSEN, chosen, candidates, 0.7)[1].similarity == pytest.approx(1 / math.sqrt(2))

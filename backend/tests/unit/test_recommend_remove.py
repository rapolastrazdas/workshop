"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-18 Kortų šalinimo rekomendacijos.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

import pytest

from app.domain.synergy import rank_removals, removal_reason
from app.domain.synergy_graph import CardSynergy, Related, build_graph


@pytest.mark.ta("TA-119", "TA-121")
@pytest.mark.req("FR-24", "FR-26")
def test_removal_ranking_limits_results_and_preserves_reason_texts():
    definitions = [
        ("alone", "isolated", 0), ("useless", "useless", 2),
        ("weak", "connected", 1), ("strong", "connected", 3),
        ("independent", "self_sufficient", 0), ("unknown", "unknown", 0),
        *[(f"extra-{i}", "self_sufficient", 0) for i in range(10)],
    ]
    graph = build_graph([], [], 0.8, "test-model")
    for key, status, count in definitions:
        graph.cards[key] = CardSynergy(card_id=key, status=status, self_sufficient=status == "self_sufficient",
                                      enabled_by_count=count, enables_count=0, enabled_by=(), enables=(), abilities=())
    ranked = rank_removals(graph, {key: key for key, _, _ in definitions}, 10)
    assert len(ranked) == 10
    assert [card.card_id for card in ranked[:4]] == ["alone", "useless", "weak", "strong"]
    assert all(card.status == "self_sufficient" for card in ranked[4:])
    assert [removal_reason(card) for card in ranked[:5]] == [
        "Neturi ryšių su kitomis kaladės kortomis.",
        "Kaladėje nėra kortų, kurios leistų jai veikti.",
        "Ryšių su kitomis kaladės kortomis: 1 (įgalina 0, įgalinama 1).",
        "Ryšių su kitomis kaladės kortomis: 3 (įgalina 0, įgalinama 3).",
        "Korta veikia savarankiškai ir su kitomis kaladės kortomis nesąveikauja.",
    ]


@pytest.mark.ta("TA-121")
@pytest.mark.req("FR-24", "FR-26")
@pytest.mark.parametrize(("mana", "count", "expected"), [
    (True, 0, "Korta veikia savarankiškai ir su kitomis kaladės kortomis sąveikauja tik per maną."),
    (False, 1, "Korta veikia savarankiškai. Ryšių su kitomis kaladės kortomis: 1 (įgalina 1, įgalinama 0)."),
])
def test_independent_card_reason_mentions_its_existing_links(mana, count, expected):
    card = CardSynergy(card_id="independent", status="self_sufficient", self_sufficient=True,
                      enabled_by_count=0, enables_count=count, enabled_by=(),
                      enables=(Related("other", mana, ()),), abilities=())
    assert removal_reason(card) == expected


@pytest.mark.req("FR-26")
def test_recommendation_image_comes_from_card_or_its_front_face():
    from app.domain.synergy import card_image
    assert card_image({"image_url": "https://img/a.jpg"}) == "https://img/a.jpg"
    assert card_image({"card_faces": [{"image_url": "https://img/front.jpg"}, {"image_url": "https://img/back.jpg"}]}) \
        == "https://img/front.jpg"
    assert card_image({"name": "No image"}) is None

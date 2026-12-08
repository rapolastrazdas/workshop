"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

import pytest

from app.data import vector
from app.domain.decks import describe_card
from app.domain.recommend_add import find_addition_links, rank_additions
from app.domain.synergy_graph import build_graph
from qdrant_fake import FakeQdrant

X, Y, Z = [[float(i == j) for j in range(3)] for i in range(3)]


def point(card, ability, kind, embedding, *, colors=(), text="", mana=False):
    return {"id": f"{card}:{ability}:{kind}", "vector": embedding, "payload": {
        "card_id": card, "key": f":{ability}:{kind}", "kind": kind, "colors": list(colors),
        "text": text, "mana_only": mana,
    }}


@pytest.mark.ta("TA-111", "TA-112", "TA-113", "TA-114")
@pytest.mark.req("FR-23", "L-13")
def test_addition_matches_filter_colors_rank_distinct_cards_and_limit(monkeypatch):
    monkeypatch.setattr(vector, "PAGE_SIZE", 3)
    main = [
        point("first", 1, "requires", X), point("first", 2, "requires", X),
        point("second", 1, "requires", Y), point("second", 2, "requires", Z, mana=True),
        point("first", 1, "creates", Z, text="Add {G}"),
    ]
    ordinary = [point(f"card-{index:02}", 1, "creates", X) for index in range(15)]
    points = main + ordinary + [
        point("best", 1, "creates", X, colors=["G"]), point("best", 2, "creates", Y, colors=["G"]),
        point("tie", 1, "creates", X), point("tie", 2, "creates", Z, text="Add {G}"),
        point("red", 1, "creates", X, colors=["R"]),
        point("wrong-color", 1, "creates", X, colors=["G", "U"]),
        point("land", 1, "creates", Z, text="Add {G}"), point("mana", 1, "creates", Z, text="Add {G}"),
        point("not-mana", 1, "creates", Z, text="add a lore counter"),
    ]
    qdrant = FakeQdrant()
    qdrant.add("states", {}, points)
    graph = build_graph(["first", "second"], main, 0.9, "test-model")
    with qdrant.client() as client:
        matches = find_addition_links(client, "states", graph, {"G", "R"})
    assert not ({"first", "second", "wrong-color", "not-mana"} & matches.keys())
    assert matches["best"].regular == {"first", "second"}
    assert matches["tie"].regular == {"first"} and matches["tie"].mana == {"second"}
    assert matches["card-14"].regular == {"first"}
    assert matches["mana"].mana == {"second"}

    cards = {key: describe_card(key, {"name": key, "type_line": "Land" if key == "land" else "Artifact"})
             for key in matches}
    ranked = rank_additions(matches, cards)
    assert len(ranked) == 10 and ranked[:2] == ["best", "tie"]
    assert rank_additions(matches, {key: cards[key] for key in ("land", "mana")}) == ["mana"]

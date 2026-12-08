"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

import pytest

from app.data import vector
from app.domain.decks import describe_card
from app.domain.mana_match import can_contribute_mana, mana_cost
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
        point("second", 1, "requires", Y),
        point("second", 2, "requires", Z, text="Requires: {G}, {T}", mana=True),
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
        point("colorless-mana", 1, "creates", Z, text="Add {C}"),
    ]
    qdrant = FakeQdrant()
    qdrant.add("states", {}, points)
    graph = build_graph(["first", "second"], main, 0.9, "test-model")
    with qdrant.client() as client:
        matches = find_addition_links(client, "states", graph, {"G", "R"})
    assert not ({"first", "second", "wrong-color", "not-mana", "colorless-mana"} & matches.keys())
    assert matches["best"].regular == {"first", "second"}
    assert matches["tie"].regular == {"first"} and matches["tie"].mana == {"second"}
    assert matches["card-14"].regular == {"first"}
    assert matches["mana"].mana == {"second"}

    cards = {key: describe_card(key, {"name": key, "type_line": "Land" if key == "land" else "Artifact"})
             for key in matches}
    ranked = rank_additions(matches, cards)
    assert len(ranked) == 10 and ranked[:2] == ["best", "tie"]
    assert rank_additions(matches, {key: cards[key] for key in ("land", "mana")}) == ["mana"]


@pytest.mark.ta("TA-113")
@pytest.mark.req("FR-23")
@pytest.mark.parametrize(("effect", "requirement", "matches"), [
    ("Add {C}", "{B}", False),
    ("Add {C}", "{1}{B}", True),
    ("Add {C}{C}", "{C}", True),
    ("Add {W}, {B}, or {G}", "{B}", True),
    ("Add {R}. Pay {B} to draw a card.", "{B}", False),
    ("Add {G}", "{B/G}", True),
    ("Add one mana of any color", "{C}", False),
    ("Add one mana of any one type", "{C}", True),
    ("Add three mana of any one color", "{B}, {T}", True),
    ("Add {B}", "{0}", False),
    ("Add {B}", "{T}", False),
    ("Add {B}. Spend this mana only to cast creature spells", "casting a creature spell with mana cost {B}", True),
    ("Add {B}. Spend this mana only to cast creature spells", "casting an enchantment spell with mana cost {B}", False),
    ("Add two mana in any combination of colors. Spend this mana only to cast spells with flashback from a graveyard",
     "casting a creature spell with mana cost {B}", False),
])
def test_mana_source_must_contribute_to_the_required_cost(effect, requirement, matches):
    cost = mana_cost("Requires: " + requirement)
    assert cost is not None
    assert can_contribute_mana(effect, cost) is matches


@pytest.mark.ta("TA-115")
@pytest.mark.req("FR-26")
def test_addition_explanation_ignores_incompatible_mana_links():
    points = [
        point("colorless", 1, "creates", X, text="Creates: Add {C}"),
        point("black", 1, "creates", X, text="Creates: Add {B}"),
        point("unrelated", 1, "creates", X, text="Creates: Draw a card"),
        point("candidate", 1, "requires", X, text="Requires: {B}", mana=True),
    ]
    graph = build_graph(["colorless", "black", "unrelated", "candidate"], points, 0.9, "test-model")
    links = graph.card("candidate").enabled_by
    assert [(link.card_id, link.mana) for link in links] == [("black", True)]


@pytest.mark.ta("TA-113")
@pytest.mark.req("FR-23")
def test_mana_sources_are_suggested_only_for_mana_sinks_not_for_casting_costs():
    main = [
        point("bear", 0, "requires", X, text="Requires: casting a creature spell with mana cost {1}{G}", mana=True),
        point("fireball", 0, "requires", X, text="Requires: casting a sorcery spell with mana cost {X}{R}",
              mana=True),
    ]
    qdrant = FakeQdrant()
    qdrant.add("states", {}, main + [point("elf", 1, "creates", X, text="Add {G}"),
                                     point("ritual", 1, "creates", X, text="Add {R}{R}{R}")])
    graph = build_graph(["bear", "fireball"], main, 0.9, "test-model")
    with qdrant.client() as client:
        matches = find_addition_links(client, "states", graph, {"G", "R"})
    assert set(matches) == {"elf", "ritual"}      # {X} gali apmokėti bet kokia mana
    assert all(links.mana == {"fireball"} and not links.regular for links in matches.values())


@pytest.mark.ta("TA-111")
@pytest.mark.req("FR-23")
def test_addition_search_requires_compatible_spell_type_for_cast_triggers():
    need = point("bishop", 1, "requires", X, text="Requires: Whenever you cast a creature spell")
    points = [need, point("mana", 1, "creates", X, text='Creates: Enchanted land has "{T}: Add {G}."'),
              point("arcanist", 1, "creates", X, text="Creates: You may cast an instant or sorcery spell"),
              point("caster", 1, "creates", X, text="Creates: You may cast a creature spell")]
    qdrant = FakeQdrant()
    qdrant.add("states", {}, points)
    graph = build_graph(["bishop"], [need], 0.9, "test-model")
    with qdrant.client() as client:
        matches = find_addition_links(client, "states", graph, {"G"})
    assert set(matches) == {"caster"}

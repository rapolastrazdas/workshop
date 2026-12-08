"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-21 Sinergijų grafo sudarymas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų

Būsenų vektoriai sudaromi rankiniu būdu, todėl panašumai iš anksto žinomi; slenkstis – 0,8.
"""

import json
import math
import random
from pathlib import Path

import pytest

from app.domain.mana_match import is_mana_sink, produces_mana
from app.domain.synergy_graph import build_graph

THRESHOLD = 0.8
X, Y, Z, W = [1.0, 0, 0, 0], [0, 1.0, 0, 0], [0, 0, 1.0, 0], [0, 0, 0, 1.0]
ETALON = json.loads((Path(__file__).parents[1] / "fixtures/state_split/etalon.json").read_text(encoding="utf-8"))


def near(base: list[float], other: list[float], cosine: float) -> list[float]:
    """Vienetinis vektorius, kurio panašumas su `base` lygus `cosine` (`other` statmenas `base`)."""
    sine = math.sqrt(1 - cosine * cosine)
    return [cosine * b + sine * o for b, o in zip(base, other, strict=True)]


def card_id(name: str) -> str:
    return f"00000000-0000-0000-0000-{sum(map(ord, name)):012d}"


def state(card: str, ability: int, kind: str, text: str, vector: list[float], *, mana_only=False,
          rule=False, n: int = 0) -> dict:
    key = f":{ability}:{kind[0]}{n or ''}"
    return {"id": f"{card}-{ability}-{kind}-{n}", "vector": vector, "payload": {
        "card_id": card_id(card), "key": key, "kind": kind,
        "text": ("Requires: " if kind == "requires" else "Creates: ") + text,
        "ability_text": f"{card} ability {ability}", "mana_only": mana_only, "rule_self_satisfied": rule,
    }}


def graph(points: list[dict], cards: list[str] | None = None):
    names = cards or sorted({p["id"].split("-")[0] for p in points})
    return build_graph([card_id(name) for name in names], points, THRESHOLD, "test-model")


@pytest.mark.ta("TA-136")
@pytest.mark.req("FR-22", "NFR-30")
def test_link_is_created_only_when_similarity_reaches_the_threshold():
    points = [
        state("Source", 1, "creates", "a creature dies", X),
        state("Above", 1, "requires", "whenever a creature dies", near(X, Y, THRESHOLD + 0.01)),
        state("Below", 1, "requires", "whenever a creature dies", near(X, Y, THRESHOLD - 0.01)),
    ]
    result = graph(points)
    source, above, below = card_id("Source"), card_id("Above"), card_id("Below")
    assert result.graph.has_edge(source, above)
    assert not result.graph.has_edge(source, below)
    assert result.card(above).enabled_by_count == 1 and result.card(source).enables_count == 1
    assert result.card(below).enabled_by_count == 0
    pair = result.card(above).enabled_by[0].pairs[0]
    assert (pair.source_ability, pair.target_ability) == ("Source ability 1", "Above ability 1")
    assert not pair.source_is_body and not pair.target_is_casting_cost
    assert pair.similarity == pytest.approx(THRESHOLD + 0.01)


@pytest.mark.ta("TA-137")
@pytest.mark.req("FR-22", "FR-29")
def test_self_link_is_not_counted_but_makes_the_card_self_sufficient():
    points = [
        state("Loop", 1, "requires", "sacrifice a creature", X),
        state("Loop", 1, "creates", "create a creature token", near(X, Y, 0.95)),
        state("Other", 1, "creates", "draw a card", Z),
    ]
    result = graph(points)
    loop = result.card(card_id("Loop"))
    assert not result.graph.has_edge(card_id("Loop"), card_id("Loop"))
    assert (loop.enabled_by_count, loop.enables_count) == (0, 0)
    assert loop.self_sufficient and loop.status == "self_sufficient"


@pytest.mark.ta("TA-137")
@pytest.mark.req("FR-22", "FR-29")
def test_card_without_its_own_satisfaction_is_not_self_sufficient():
    points = [state("Needy", 1, "requires", "sacrifice a creature", X),
              state("Needy", 1, "creates", "add mana", Y)]
    needy = graph(points).card(card_id("Needy"))
    assert not needy.self_sufficient and needy.status == "isolated"


@pytest.mark.ta("TA-138")
@pytest.mark.req("FR-22")
def test_mana_production_links_only_to_mana_sinks_and_lands_take_part():
    points = [
        state("Elf", 1, "requires", "{T}", W, mana_only=True, rule=True),
        state("Elf", 1, "creates", "Add {G}", X),
        state("Bear", 0, "requires", "casting a creature spell with mana cost {1}{G}", near(X, Y, 0.9),
              mana_only=True),
        state("Bear", 0, "creates", "Creature — Bear, power 2, toughness 2", Z),
        state("Lab", 1, "requires", "{2}, {T}", X, mana_only=True),
        state("Lab", 1, "creates", "Draw a card", Z),
        state("Forest", 0, "creates", "Basic Land — Forest, mana value 0", Y),
    ]
    result = graph(points)
    elf, bear, lab, forest = card_id("Elf"), card_id("Bear"), card_id("Lab"), card_id("Forest")
    assert forest in result.card_ids and result.graph.has_node(forest)
    assert not result.graph.has_edge(elf, bear)      # kortos manos kaina manos ryšio nesudaro
    assert not result.card(bear).enabled_by
    assert result.graph.edges[elf, lab]["mana"] is True
    pair = result.card(lab).enabled_by[0].pairs[0]
    assert result.card(lab).enabled_by[0].mana and pair.mana
    assert not pair.target_is_casting_cost
    assert (result.card(lab).enabled_by_count, result.card(elf).enables_count) == (0, 0)
    assert result.card(elf).status != "isolated"      # manos šaltinis nelaikomas atsietu


@pytest.mark.ta("TA-138")
@pytest.mark.req("FR-22")
def test_spell_with_x_in_its_mana_cost_is_a_mana_sink():
    points = [
        state("Ritual", 1, "creates", "Add {R}{R}{R}", X),
        state("Fireball", 0, "requires", "casting a sorcery spell with mana cost {X}{R}", X, mana_only=True),
    ]
    result = graph(points)
    fireball = result.card(card_id("Fireball"))
    assert [link.card_id for link in fireball.enabled_by] == [card_id("Ritual")]
    assert fireball.enabled_by[0].pairs[0].target_is_casting_cost
    assert fireball.enabled_by_count == 0


@pytest.mark.ta("TA-138")
@pytest.mark.req("FR-22")
@pytest.mark.parametrize(("requirement", "sink"), [
    ("casting a creature spell with mana cost {1}{G}", False),
    ("casting an artifact spell with mana cost {3}", False),
    ("casting a sorcery spell with mana cost {X}{R}", True),
    ("casting an instant spell with mana cost {x}{x}{U}", True),
    ("{2}, {T}", True),
    ("{B}", True),
])
def test_only_activation_costs_and_x_spells_are_mana_sinks(requirement, sink):
    assert is_mana_sink("Requires: " + requirement) is sink


def test_mana_production_is_recognized_from_the_state_text():
    assert produces_mana("Creates: Add {C}{C}")
    assert produces_mana("Creates: Add one mana of any color")
    assert produces_mana("Creates: add X mana in any combination of colors")
    assert not produces_mana("Creates: Artifact, mana value 1")
    assert not produces_mana("Creates: you sacrifice a creature")


@pytest.mark.ta("TA-138")
@pytest.mark.req("FR-22")
def test_mana_cost_only_accepts_a_compatible_source():
    points = [state("Maker", 1, "creates", "create an artifact token", X),
              state("Artifact", 0, "creates", "Artifact, mana value 1", X),
              state("Colorless", 1, "creates", "Add {C}", X),
              state("Black", 1, "creates", "Add {B}", X),
              state("Altar", 1, "requires", "{B}, {T}", X, mana_only=True)]
    result = graph(points)
    altar = result.card(card_id("Altar"))
    assert altar.enabled_by_count == 0
    assert [link.card_id for link in altar.enabled_by] == [card_id("Black")]


@pytest.mark.parametrize(("effect", "requirement", "matches"), [
    ('Enchanted land has "{T}: Add one mana of any color."',
     "Whenever you cast a creature spell with mana value 3 or less", False),
    ("Add {U}. Spend this mana only to cast creature spells", "Whenever you cast a creature spell", False),
    ("You may cast a creature spell", "Whenever you cast a creature spell", True),
    ("You may cast an instant or sorcery spell from a graveyard", "Whenever you cast a creature spell", False),
    ("You may cast a sorcery spell from your hand", "Whenever you cast an instant or sorcery spell", True),
    ("Each opponent can't cast noncreature spells", "Whenever you cast a creature spell", False),
    ("Each opponent can cast spells only any time they could cast a sorcery", "Whenever you cast a sorcery spell", False),
    ("You may cast target noncreature card", "Whenever you cast an artifact creature spell", False),
    ("You may cast an artifact spell", "Whenever you cast an artifact creature spell", True),
    ("Copy target instant spell", "Whenever you cast or copy an instant spell", True),
    ("Copy target sorcery spell", "Whenever you cast or copy an instant spell", False),
    ("you sacrifice a Treasure", "Whenever this card or another creature dies", False),
    ("you sacrifice a creature", "Whenever this card or another creature dies", True),
])
def test_known_incompatible_events_do_not_form_a_link(effect, requirement, matches):
    result = graph([state("Source", 1, "creates", effect, X), state("Target", 1, "requires", requirement, X)])
    assert result.graph.has_edge(card_id("Source"), card_id("Target")) is matches


@pytest.mark.ta("TA-139")
@pytest.mark.req("FR-22", "FR-12")
def test_only_given_main_cards_take_part_in_the_graph():
    points = [state("Main", 1, "creates", "a creature dies", X),
              state("Maybe", 1, "requires", "whenever a creature dies", X)]
    result = graph(points, cards=["Main"])
    assert result.card_ids == (card_id("Main"),)
    assert card_id("Maybe") not in result.cards
    assert result.graph.number_of_edges() == 0


@pytest.mark.ta("TA-140")
@pytest.mark.req("NFR-28")
def test_same_deck_in_another_order_gives_an_identical_graph():
    vectors = [X, Y, Z, W, near(X, Y, 0.9), near(Z, W, 0.85), near(Y, Z, 0.82)]
    points = [state(f"Card{n % 6}", n % 3, "creates" if n % 2 else "requires", f"text {n}",
                    vectors[n % len(vectors)], mana_only=n % 5 == 0, n=n) for n in range(30)]
    cards = [f"Card{n}" for n in range(6)]
    first = graph(points, cards)
    shuffled = points[:]
    random.Random(7).shuffle(shuffled)
    second = graph(shuffled, list(reversed(cards)))
    assert first.cards == second.cards
    assert sorted(first.graph.edges(data=True)) == sorted(second.graph.edges(data=True))
    assert first.graph.number_of_edges() > 0


@pytest.mark.ta("TA-141")
@pytest.mark.req("FR-22")
def test_card_needing_two_states_is_enabled_when_one_is_satisfied():
    points = [
        state("Combo", 1, "requires", "a creature dies", X, n=1),
        state("Combo", 1, "requires", "you gain life", Y, n=2),
        state("Combo", 1, "creates", "draw a card", Z),
        state("Killer", 1, "creates", "destroy target creature", near(X, W, 0.9)),
    ]
    combo = graph(points).card(card_id("Combo"))
    assert combo.enabled_by_count == 1 and combo.status == "connected"
    assert combo.abilities[0].needs_other_cards and combo.abilities[0].works


@pytest.mark.ta("TA-141")
@pytest.mark.req("FR-22")
def test_card_whose_abilities_cannot_work_is_useless_or_unenabled():
    points = [
        state("Lonely", 1, "requires", "a creature dies", X),
        state("Lonely", 1, "creates", "draw a card", Z),
        state("Helper", 1, "requires", "draw a card", near(Z, W, 0.9)),
        state("Helper", 1, "creates", "gain life", Y),
    ]
    result = graph(points)
    assert result.card(card_id("Lonely")).status == "useless"      # turi ryšį, bet negali veikti
    assert result.card(card_id("Helper")).status == "connected"


@pytest.mark.ta("TA-142")
@pytest.mark.req("FR-34")
def test_mulch_is_self_sufficient_without_considering_the_deck():
    vectors = iter([X, Y, Z])
    points = [{"id": f"mulch-{n}", "vector": next(vectors), "payload": {
        "card_id": card_id("Mulch"), "key": f":{s['ability']}:{s['kind'][0]}", "kind": s["kind"],
        "text": s["text"], "ability_text": "Mulch", "mana_only": s["mana_only"],
        "rule_self_satisfied": s["self_satisfied"]}} for n, s in enumerate(ETALON["Mulch"])]
    mulch = graph(points, cards=["Mulch"]).card(card_id("Mulch"))
    assert mulch.self_sufficient and mulch.status == "self_sufficient"


def test_card_without_states_is_unknown_and_extra_card_does_not_change_the_graph():
    points = [state("Source", 1, "creates", "a creature dies", X)]
    result = graph(points, cards=["Source", "Missing"])
    assert result.card(card_id("Missing")).status == "unknown"
    extra = result.with_card(card_id("Extra"), [state("Extra", 1, "requires", "whenever a creature dies", X)])
    assert extra.card(card_id("Extra")).enabled_by_count == 1
    assert card_id("Extra") not in result.cards and result.graph.number_of_edges() == 0

import json
from pathlib import Path

import pytest

from app.domain.state_split import (
    CREATES, REQUIRES, is_keyword_line, mana_value, prepare_text, split_card,
)


# Visi šio failo testai tikrina FR-33 (TA-154); ta pati funkcija naudojama ir ml/ (NI-24 2).
pytestmark = [pytest.mark.ta("TA-154"), pytest.mark.req("FR-33", "NI-24.2")]

FIXTURES = Path(__file__).parent / "fixtures"


def texts(states, kind=None):
    return [state.text for state in states if kind is None or state.kind == kind]


def test_name_and_reminder_text_are_replaced():
    text = prepare_text("When Thrasios enters, scry 1. (Look at the top card.)", "Thrasios, Triton Hero")
    assert text == "When this card enters, scry 1."
    assert prepare_text("This creature can't block.", "X") == "this card can't block."


def test_activated_ability_cost_and_effect():
    states = split_card({
        "name": "Ashnod's Altar", "type_line": "Artifact", "mana_cost": "{3}", "cmc": 3.0,
        "oracle_text": "Sacrifice a creature: Add {C}{C}.",
    })
    assert texts(states) == [
        "Requires: casting an artifact spell with mana cost {3}",
        "Creates: Artifact, mana value 3",
        "Requires: Sacrifice a creature",
        "Creates: you sacrifice a creature",
        "Creates: Add {C}{C}",
    ]
    cast, _, cost, event, _ = states
    assert event.cost_event and event.key == ":1:ce" and cost.key == ":1:r"
    assert cast.mana_only and not cast.self_satisfied
    assert not cost.mana_only and not cost.self_satisfied
    assert cost.ability_text == "Sacrifice a creature: Add {C}{C}."


def test_triggered_ability_condition_and_self_reference():
    states = split_card({
        "name": "Blood Artist", "type_line": "Creature — Vampire", "mana_cost": "{1}{B}",
        "cmc": 2.0, "power": "0", "toughness": "1",
        "oracle_text": "Whenever Blood Artist or another creature dies, target player loses 1 life "
                       "and you gain 1 life.",
    })
    condition, effect = states[2:]
    assert condition.text == "Requires: Whenever this card or another creature dies"
    assert not condition.self_satisfied
    assert effect.text == "Creates: target player loses 1 life and you gain 1 life"
    assert states[1].text == "Creates: Creature — Vampire, power 0, toughness 1, mana value 2"


def test_enters_trigger_is_satisfied_by_the_card_itself():
    states = split_card({
        "name": "Mulldrifter", "type_line": "Creature — Elemental", "mana_cost": "{4}{U}",
        "cmc": 5.0, "power": "2", "toughness": "2",
        "oracle_text": "Flying\nWhen this creature enters, draw two cards.\nEvoke {2}{U}",
    })
    assert states[1].text.endswith("keywords: Flying, Evoke {2}{U}")
    condition = states[2]
    assert condition.text == "Requires: When this card enters" and condition.self_satisfied
    assert texts(states)[4:] == [
        "Requires: {2}{U}", "Creates: this card enters the battlefield and is sacrificed",
    ]
    assert states[4].mana_only and states[4].ability == 2 and states[4].ability_text == "Evoke {2}{U}"


def test_keyword_abilities_become_cost_and_effect():
    finks = split_card({
        "name": "Kitchen Finks", "type_line": "Creature — Ouphe", "mana_cost": "{1}{G/W}{G/W}",
        "power": "3", "toughness": "2",
        "oracle_text": "When this creature enters, you gain 2 life.\nPersist (When this creature dies, "
                       "if it had no -1/-1 counters on it, return it to the battlefield under its "
                       "owner's control with a -1/-1 counter on it.)",
    })
    assert finks[1].text.endswith("keywords: Persist")
    dies, back = finks[-2:]
    assert dies.text == "Requires: When this card dies, if it had no -1/-1 counters on it"
    assert dies.self_satisfied and dies.ability_text == "Persist"
    assert back.text.startswith("Creates: return it to the battlefield")

    def keyword_texts(line, type_line="Creature — Beast"):
        states = split_card({"name": "X", "type_line": type_line, "oracle_text": line})
        return [state.text for state in states[1:] if not state.cost_event]

    assert keyword_texts("Cycling {2}") == ["Requires: {2}, Discard this card", "Creates: Draw a card"]
    body = split_card({"name": "X", "type_line": "Creature — Beast",
                       "oracle_text": "Escape—{3}{B}{B}, Exile four other cards from your graveyard."})[0]
    assert body.text.endswith("keywords: Escape—{3}{B}{B}")
    assert keyword_texts("Swampcycling {2}")[1] == (
        "Creates: Search your library for a swamp card, reveal it, put it into your hand")
    assert keyword_texts("Escape—{3}{B}{B}, Exile four other cards from your graveyard.") == [
        "Requires: this card is in your graveyard, {3}{B}{B}, Exile four other cards from your graveyard",
        "Creates: cast this card from your graveyard",
    ]
    assert keyword_texts("Crew 3", "Artifact — Vehicle")[0] == (
        "Requires: Tap any number of untapped creatures you control with total power 3 or more")
    assert keyword_texts("Suspend 4—{U}")[0] == (
        "Requires: {U}, Exile this card from your hand with 4 time counters on it")
    assert keyword_texts("Ward—Pay 3 life.")[1] == "Creates: counter it unless that player pays 3 life"
    assert keyword_texts("Flying, ward {2}") == [
        "Requires: Whenever this card becomes the target of a spell or ability an opponent controls",
        "Creates: counter it unless that player pays {2}",
    ]
    assert keyword_texts("Affinity for artifacts")[0] == "Requires: artifacts you control"
    assert keyword_texts("Afterlife 2")[1] == (
        "Creates: create 2 1/1 white and black Spirit creature tokens with flying")


def test_simple_land_mana_has_no_states_but_creature_mana_does():
    forest = split_card({"name": "Forest", "type_line": "Basic Land — Forest", "oracle_text": "({T}: Add {G}.)"})
    tower = split_card({
        "name": "Command Tower", "type_line": "Land",
        "oracle_text": "{T}: Add one mana of any color in your commander's color identity.",
    })
    assert texts(forest) == ["Creates: Basic Land — Forest, mana value 0"]
    assert texts(tower) == ["Creates: Land, mana value 0"]
    elves = split_card({
        "name": "Llanowar Elves", "type_line": "Creature — Elf Druid", "mana_cost": "{G}",
        "cmc": 1.0, "power": "1", "toughness": "1", "oracle_text": "{T}: Add {G}.",
    })
    tap, add = elves[2:]
    assert tap.text == "Requires: {T}" and tap.self_satisfied and tap.mana_only
    assert add.text == "Creates: Add {G}"


def test_static_condition_additional_cost_and_modal_spell():
    states = split_card({
        "name": "Fling", "type_line": "Instant", "mana_cost": "{1}{R}", "cmc": 2.0,
        "oracle_text": "As an additional cost to cast this spell, sacrifice a creature.\n"
                       "Fling deals damage equal to the sacrificed creature's power to any target.",
    })
    assert texts(states)[2:] == [
        "Requires: sacrifice a creature",
        "Creates: you sacrifice a creature",
        "Creates: this card deals damage equal to the sacrificed creature's power to any target",
    ]
    modal = split_card({
        "name": "Abrade", "type_line": "Instant", "mana_cost": "{1}{R}",
        "oracle_text": "Choose one —\n• Abrade deals 3 damage to target creature.\n"
                       "• Destroy target artifact.",
    })
    assert len(texts(modal, CREATES)) == 2
    assert texts(modal)[-1].startswith("Creates: Choose one — • this card deals 3 damage")
    static = split_card({
        "name": "Bastion", "type_line": "Enchantment", "mana_cost": "{W}",
        "oracle_text": "As long as you control a Knight, creatures you control get +1/+1.",
    })
    assert texts(static)[2:] == [
        "Requires: As long as you control a Knight", "Creates: creatures you control get +1/+1",
    ]


def test_trigger_with_intervening_if_and_ability_word():
    states = split_card({
        "name": "Lotus Cobra", "type_line": "Creature — Snake", "mana_cost": "{1}{G}",
        "power": "2", "toughness": "1",
        "oracle_text": "Landfall — Whenever a land you control enters, if it's your turn, "
                       "add one mana of any color.",
    })
    assert texts(states, REQUIRES)[-1] == (
        "Requires: Whenever a land you control enters, if it's your turn"
    )
    assert texts(states, CREATES)[-1] == "Creates: add one mana of any color"


def test_multi_face_cards_split_each_face_separately():
    states = split_card({
        "name": "Fire // Ice", "type_line": "Instant // Instant", "cmc": 4.0,
        "card_faces": [
            {"name": "Fire", "type_line": "Instant", "mana_cost": "{1}{R}",
             "oracle_text": "Fire deals 2 damage divided as you choose among one or two targets."},
            {"name": "Ice", "type_line": "Instant", "mana_cost": "{1}{U}",
             "oracle_text": "Tap target permanent.\nDraw a card."},
        ],
    })
    assert {state.face for state in states} == {0, 1}
    ice = [state for state in states if state.face == 1]
    assert texts(ice) == [
        "Requires: casting an instant spell with mana cost {1}{U}",
        "Creates: Instant, mana value 2",
        "Creates: Tap target permanent",
        "Creates: Draw a card",
    ]
    assert ice[2].key == "1:1:c" and ice[3].ability == 2


def test_loyalty_ability_is_paid_by_the_card_itself():
    states = split_card({
        "name": "Chandra", "type_line": "Legendary Planeswalker — Chandra", "mana_cost": "{2}{R}{R}",
        "loyalty": "4", "oracle_text": "+1: Add {R}{R}.\n−3: Chandra deals 4 damage to target creature.",
    })
    assert "loyalty 4" in states[1].text
    plus, _, minus, damage = states[2:]
    assert plus.text == "Requires: +1" and plus.self_satisfied
    assert minus.text == "Requires: −3" and minus.self_satisfied
    assert damage.text == "Creates: this card deals 4 damage to target creature"


def test_helpers():
    assert mana_value("{2}{W/U}{X}{G/P}") == 4
    assert is_keyword_line("Flying, vigilance")
    assert is_keyword_line("Ward—Pay 3 life.")
    assert is_keyword_line("Protection from red, Equip {2}, Crew 3")
    assert is_keyword_line("Forestwalk")
    assert not is_keyword_line("Flying creatures you control get +1/+1.")
    assert not is_keyword_line("Enchanted creature gets +2/+2.")
    assert not is_keyword_line("Equipped creature has flying.")
    assert is_keyword_line("Enchant creature you control")


def test_cost_events_become_created_states():
    def events(card):
        return [state.text for state in split_card(card) if state.cost_event]

    kuro = {"name": "Kuro, Pitlord", "type_line": "Legendary Creature — Demon Spirit",
            "oracle_text": "Pay 1 life: Target creature gets -1/-1 until end of turn."}
    assert events(kuro) == ["Creates: you pay 1 life"]
    ruse = {"name": "Familiar's Ruse", "type_line": "Instant", "oracle_text":
            "As an additional cost to cast this spell, return a creature you control to its owner's hand.\n"
            "Counter target spell."}
    assert events(ruse) == ["Creates: you return a creature you control to its owner's hand"]
    grinder = {"name": "Organ Grinder", "type_line": "Creature — Zombie",
               "oracle_text": "{T}, Exile three cards from your graveyard: Target player loses 3 life."}
    assert events(grinder) == ["Creates: you exile three cards from your graveyard"]
    assert events({"name": "X", "type_line": "Creature", "oracle_text": "Cycling {2}"}) == [
        "Creates: you discard this card"]
    assert events({"name": "Slaughter", "type_line": "Instant",
                   "oracle_text": "Buyback—Pay 4 life.\nDestroy target nonblack creature."}) == [
        "Creates: you pay 4 life"]
    assert events({"name": "X", "type_line": "Artifact", "oracle_text": "{2}, {T}: Draw a card."}) == []
    assert events({"name": "X", "type_line": "Enchantment", "oracle_text":
                   "{B}{B}, Pay half your life, rounded up: Destroy target nonblack creature."}) == [
        "Creates: you pay half your life, rounded up"]
    keys = [state.key for state in split_card(kuro)]
    assert len(keys) == len(set(keys))


def test_graveyard_prerequisites_of_effects_become_required_states():
    def prerequisites(card):
        return [state.text for state in split_card(card) if state.prerequisite]

    footsteps = {"name": "Footsteps of the Goryo", "type_line": "Sorcery — Arcane", "oracle_text":
                 "Return target creature card from your graveyard to the battlefield. Sacrifice that "
                 "creature at the beginning of the next end step."}
    assert prerequisites(footsteps) == ["Requires: a creature card is in your graveyard"]
    salvagers = {"name": "Auriok Salvagers", "type_line": "Creature — Human Soldier", "oracle_text":
                 "{1}{W}: Return target artifact card with mana value 1 or less from your graveyard "
                 "to your hand."}
    assert prerequisites(salvagers) == [
        "Requires: an artifact card with mana value 1 or less is in your graveyard"]
    bloodghast = {"name": "Bloodghast", "type_line": "Creature — Vampire Spirit", "oracle_text":
                  "Landfall — Whenever a land you control enters, you may return Bloodghast from "
                  "your graveyard to the battlefield."}
    states = split_card(bloodghast)
    assert prerequisites(bloodghast) == ["Requires: this card is in your graveyard"]
    assert len({state.key for state in states}) == len(states)
    call = {"name": "Twilight's Call", "type_line": "Sorcery", "oracle_text":
            "Each player returns all creature cards from their graveyard to the battlefield."}
    assert prerequisites(call) == ["Requires: a creature card is in a graveyard"]
    # Jau esanti sąlyga nedubliuojama, skaičiavimas nelaikomas prielaida.
    assert prerequisites({"name": "X", "type_line": "Sorcery", "oracle_text": "Flashback {2}{B}"}) == []
    assert prerequisites({"name": "X", "type_line": "Creature", "oracle_text":
                          "This creature gets +1/+1 for each creature card in your graveyard."}) == []


def test_report_rules_for_mana_requirements_and_simple_lands():
    def texts_of(card):
        return [state.text for state in split_card(card)]

    for text in ["{T}: Add {G} or {W}.", "{T}: Add {R}, {G}, or {W}.", "{T}: Add {C}."]:
        assert texts_of({"name": "L", "type_line": "Land", "oracle_text": text}) == [
            "Creates: Land, mana value 0"]
    painland = texts_of({"name": "L", "type_line": "Land", "oracle_text":
                         "{T}: Add {R} or {G}. This land deals 1 damage to you."})
    assert len(painland) == 3
    stone = split_card({"name": "Mind Stone", "type_line": "Artifact", "mana_cost": "{2}",
                        "oracle_text": "{T}: Add {C}.\n{1}, {T}, Sacrifice this card: Draw a card."})
    tap, sac = stone[2], stone[4]
    assert tap.text == "Requires: {T}" and tap.mana_only
    assert sac.text == "Requires: {1}, {T}, Sacrifice this card" and not sac.mana_only


def test_states_of_reference_cards_match_the_etalon():
    """15 tikrų kortų iš „Scryfall“ fiktūros: būsenos sutampa su peržiūrėtu etalonu."""
    cards = {}
    for line in (FIXTURES / "scryfall" / "oracle_cards_small.jsonl").read_text(encoding="utf-8").splitlines():
        card = json.loads(line)
        cards[card["name"]] = card
    etalon = json.loads((FIXTURES / "state_split" / "etalon.json").read_text(encoding="utf-8"))
    assert len(etalon) == 15
    for name, expected in etalon.items():
        actual = [{"face": s.face, "ability": s.ability, "kind": s.kind, "text": s.text,
                   "mana_only": s.mana_only, "self_satisfied": s.self_satisfied}
                  for s in split_card(cards[name])]
        assert actual == expected, name


def test_original_ability_text_is_kept_for_search_results():
    states = split_card({"name": "Blood Artist", "type_line": "Creature — Vampire", "mana_cost": "{1}{B}",
                         "oracle_text": "Whenever Blood Artist or another creature dies, target player loses 1 life "
                                        "and you gain 1 life."})
    assert states[-1].ability_text.startswith("Whenever Blood Artist or another creature dies")

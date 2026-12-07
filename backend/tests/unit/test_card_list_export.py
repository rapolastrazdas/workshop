import pytest
from fastapi import HTTPException

from app.domain.decks import DeckCardOut, DeckDetailOut, DeckGroupOut, export_deck_text


def card(name, quantity, list_name="main", mana_value=None, is_land=False):
    return DeckCardOut(oracle_id=name, list_name=list_name, quantity=quantity, name=name,
                       mana_cost=None, mana_value=mana_value, is_land=is_land)


def detail(main_groups=(), maybeboard=()):
    main = [card for group in main_groups for card in group.cards]
    return DeckDetailOut(id=1, name="Test deck", card_count=sum(card.quantity for card in main),
                         colors=[], colors_known=True, cards=[*main, *maybeboard], main_groups=list(main_groups))


@pytest.mark.ta("TA-096")
@pytest.mark.req("FR-17", "NFR-11", "NI-12.2")
def test_export_writes_quantity_and_name_in_editor_group_order():
    groups = [
        DeckGroupOut(label="1", count=2, cards=[card("Sol Ring", 2, mana_value=1)]),
        DeckGroupOut(label="3", count=1, cards=[card("Academy Manufactor", 1, mana_value=3)]),
        DeckGroupOut(label="Žemės", count=4, cards=[card("Plains", 4, mana_value=0, is_land=True)]),
    ]
    assert export_deck_text(detail(groups)) == "2 Sol Ring\n1 Academy Manufactor\n4 Plains"


@pytest.mark.ta("TA-097")
@pytest.mark.req("FR-17", "NI-12.3")
def test_export_includes_maybeboard_section_only_when_nonempty():
    groups = [DeckGroupOut(label="1", count=1, cards=[card("Sol Ring", 1)])]
    candidates = [card("Lightning Bolt", 2, "maybeboard")]
    assert export_deck_text(detail(groups, candidates)) == "1 Sol Ring\n\nSvarstomos\n2 Lightning Bolt"
    assert export_deck_text(detail(groups)) == "1 Sol Ring"
    assert export_deck_text(detail(maybeboard=candidates)) == "Svarstomos\n2 Lightning Bolt"
    assert export_deck_text(detail()) == ""


def test_maybeboard_quantities_split_at_import_limit():
    result = export_deck_text(detail(maybeboard=[card("Sol Ring", 501, "maybeboard")]))
    assert result == "Svarstomos\n500 Sol Ring\n1 Sol Ring"


def test_export_rejects_a_list_that_exceeds_import_line_limit():
    with pytest.raises(HTTPException) as error:
        export_deck_text(detail(maybeboard=[card("Sol Ring", 500_000, "maybeboard")]))
    assert error.value.status_code == 422
    assert error.value.detail == "Kortų sąraše gali būti ne daugiau kaip 1 000 eilučių."

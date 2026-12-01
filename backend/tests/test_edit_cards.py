import pytest

from app.data.models import DeckCard
from test_decks import WHITE, RED, decks_data


@pytest.mark.ta("TA-087", "TA-088", "TA-089")
@pytest.mark.req("FR-14", "FR-15", "MSG-20", "NI-09.3", "NI-09.5", "NI-10.2")
def test_limit_rolls_back_and_maybeboard_stays_editable(decks_data):
    http, factory, headers, other_headers, ids, _ = decks_data
    with factory() as db:
        white = db.get(DeckCard, (ids[0], WHITE, "main"))
        white.quantity = 497
        red_candidate = db.get(DeckCard, (ids[0], RED, "maybeboard"))
        red_candidate.quantity = 599
        db.commit()
    url = f"/api/decks/{ids[0]}/cards"
    add = {"oracle_id": WHITE, "list_name": "main", "action": "add"}
    assert http.post(url, headers=other_headers, json=add).status_code == 404
    rejected = http.post(url, headers=headers, json=add)
    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "Kaladėje gali būti ne daugiau kaip 500 pagrindinių kortų. Korta nepridėta."
    assert http.patch(f"{url}/{WHITE}", headers=headers, json={"list_name": "main", "action": "add"}).status_code == 409
    response = http.post(url, headers=headers, json={**add, "oracle_id": RED, "list_name": "maybeboard"})
    assert response.status_code == 200
    assert response.json()["card_count"] == 500
    assert next(c for c in response.json()["cards"] if c["oracle_id"] == RED)["quantity"] == 600
    move = {"oracle_id": WHITE, "list_name": "maybeboard", "action": "move"}
    rejected = http.patch(f"{url}/{move.pop('oracle_id')}", headers=headers, json=move)
    assert rejected.status_code == 409
    assert rejected.json()["detail"] == "Kaladėje gali būti ne daugiau kaip 500 pagrindinių kortų. Korta nepridėta."
    detail = http.get(f"/api/decks/{ids[0]}", headers=headers).json()
    assert detail["card_count"] == 500
    assert next(c for c in detail["cards"] if c["oracle_id"] == WHITE and c["list_name"] == "main")["quantity"] == 497
    assert next(c for c in detail["cards"] if c["oracle_id"] == WHITE and c["list_name"] == "maybeboard")["quantity"] == 20
    response = http.patch(f"{url}/{WHITE}", headers=headers, json={"list_name": "main", "action": "move"})
    assert response.status_code == 200
    white_cards = [c for c in response.json()["cards"] if c["oracle_id"] == WHITE]
    assert [(c["list_name"], c["quantity"]) for c in white_cards] == [("maybeboard", 517)]


@pytest.mark.ta("TA-086", "TA-088")
@pytest.mark.req("FR-13", "FR-14", "NI-09.2", "NI-09.3")
def test_add_and_decrease_card_quantity(decks_data):
    http, _, headers, _, ids, _ = decks_data
    url = f"/api/decks/{ids[1]}/cards"
    data = {"oracle_id": WHITE, "list_name": "main", "action": "add"}
    for quantity in (1, 2):
        response = http.post(url, headers=headers, json=data)
        assert response.status_code == 200
        assert response.json()["cards"][0]["quantity"] == quantity
    for quantity in (1, 0):
        response = http.patch(f"{url}/{WHITE}", headers=headers, json={"list_name": "main", "action": "decrease"})
        assert response.status_code == 200
        assert response.json()["card_count"] == quantity
        if not quantity:
            assert response.json()["cards"] == []

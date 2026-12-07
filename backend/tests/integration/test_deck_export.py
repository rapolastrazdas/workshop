from uuid import UUID

import pytest
from hypothesis import HealthCheck, example, given, settings, strategies as st

from app.data.models import Deck, DeckCard
from app.domain.card_catalog import get_card_catalog
from app.domain.card_list import normalize_card_name
from app.main import app
from test_decks import register


CARDS = {
    str(UUID(int=1)): ("Plains", 0, "Basic Land — Plains"),
    str(UUID(int=2)): ("Sol Ring", 1, "Artifact"),
    str(UUID(int=3)): ("Academy Manufactor", 3, "Artifact Creature"),
    str(UUID(int=4)): ("Lightning Bolt", 1, "Instant"),
    str(UUID(int=5)): ("Fable of the Mirror-Breaker // Reflection of Kiki-Jiki", 3, "Enchantment"),
}
CARD_IDS = st.sampled_from(list(CARDS))


class Catalog:
    def payloads_for(self, ids, fields):
        return {key: {"name": name, "cmc": value, "type_line": kind, "colors": []}
                for key, (name, value, kind) in CARDS.items() if key in ids}

    def find_by_names(self, names):
        return {normalize_card_name(name): key for key, (name, _, _) in CARDS.items()
                if normalize_card_name(name) in names}

    def colors_for(self, ids):
        return {key: [] for key in ids if key in CARDS}


@pytest.fixture
def export_account(client):
    http, factory = client
    user, headers = register(http, "export@example.com")
    app.dependency_overrides[get_card_catalog] = Catalog
    return http, factory, user, headers


@pytest.mark.ta("TA-096")
@pytest.mark.req("FR-17", "NFR-11", "NI-12.2")
def test_export_endpoint_matches_editor_order_and_places_lands_last(export_account):
    http, _, _, headers = export_account
    created = http.post("/api/decks", headers=headers, json={
        "card_list": "4 Plains\n3 Academy Manufactor\n2 Sol Ring\n1 Lightning Bolt",
    })
    assert created.status_code == 201
    path = f"/api/decks/{created.json()['deck']['id']}"
    editor = http.get(path, headers=headers).json()
    expected = ["1 Lightning Bolt", "2 Sol Ring", "3 Academy Manufactor", "4 Plains"]
    assert [f"{c['quantity']} {c['name']}" for group in editor["main_groups"] for c in group["cards"]] == expected
    response = http.get(path + "/export", headers=headers)
    assert response.status_code == 200
    assert response.json()["text"].splitlines() == expected


@pytest.mark.ta("TA-098")
@pytest.mark.req("FR-17", "FR-08", "NI-12.5")
@settings(max_examples=20, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(main=st.dictionaries(CARD_IDS, st.integers(1, 100)),
       maybeboard=st.dictionaries(CARD_IDS, st.integers(1, 1200)))
@example(main={str(UUID(int=5)): 4}, maybeboard={str(UUID(int=5)): 501})
def test_export_import_round_trip_preserves_deck_composition(export_account, main, maybeboard):
    http, factory, user_id, headers = export_account
    expected = {(card_id, kind): quantity
                for kind, entries in [("main", main), ("maybeboard", maybeboard)]
                for card_id, quantity in entries.items()}
    with factory() as db:
        source = Deck(user_id=user_id, name="Original")
        db.add(source)
        db.flush()
        source_id = source.id
        db.add_all(DeckCard(deck_id=source_id, oracle_id=card_id, list_name=kind, quantity=quantity)
                   for (card_id, kind), quantity in expected.items())
        db.commit()
    exported = http.get(f"/api/decks/{source_id}/export", headers=headers)
    assert exported.status_code == 200
    imported = http.post("/api/decks", headers=headers, json={"card_list": exported.json()["text"]})
    assert imported.status_code == 201
    result = imported.json()
    if expected:
        assert result["import_result"]["unrecognized_lines"] == []
        assert result["import_result"]["moved_to_maybeboard"] == 0
    copied = http.get(f"/api/decks/{result['deck']['id']}", headers=headers).json()
    assert {(c["oracle_id"], c["list_name"]): c["quantity"] for c in copied["cards"]} == expected


def test_export_requires_authentication_and_deck_ownership(export_account):
    http, _, _, headers = export_account
    _, other = register(http, "other-export@example.com")
    deck_id = http.post("/api/decks", headers=headers, json={}).json()["deck"]["id"]
    path = f"/api/decks/{deck_id}/export"
    assert http.get(path).status_code == 401
    foreign = http.get(path, headers=other)
    missing = http.get("/api/decks/2147483647/export", headers=other)
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json() == {"detail": "Kaladė nerasta."}

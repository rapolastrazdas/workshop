"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-20 Kaladės išgryninimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

from uuid import UUID

import pytest

from app.data import vector
from app.data.models import Deck, DeckCard
from app.domain.card_catalog import get_card_catalog
from app.domain.synergy_graph import GRAPHS
from app.main import app
from qdrant_fake import FakeQdrant
from test_decks import register
from test_synergy_api import state_point

# A, B ir C sudaro trikampį (vienas potinklis); žemė D įgalina A; E susijusi tik su A; F atsieta.
# Antroje kaladėje G įgalina H, bet potinklio nėra.
A, B, C, D, E, F, G, H = [str(UUID(int=100 + n)) for n in range(8)]
NAMES = dict(zip([A, B, C, D, E, F, G, H], "Alpha Beta Gamma Plains Epsilon Phi Gimel Heth".split()))


def axis(n: int) -> list[float]:
    return [1.0 if i == n else 0.0 for i in range(8)]


class Catalog:
    def payloads_for(self, ids, fields):
        return {key: {"name": NAMES[key], "mana_cost": "", "cmc": 0, "image_url": f"https://cards.example/{NAMES[key]}.jpg",
                      "type_line": "Basic Land — Plains" if key == D else "Creature"}
                for key in ids if key in NAMES}

    def colors_for(self, ids):
        return {key: [] for key in ids if key in NAMES}


@pytest.fixture
def purification(client, monkeypatch):
    http, factory = client
    owner, headers = register(http, "purify@example.com")
    _, other_headers = register(http, "other-purify@example.com")
    with factory() as db:
        decks = [Deck(user_id=owner, name=name) for name in ("Wide", "Loose", "Empty")]
        db.add_all(decks)
        db.flush()
        wide, loose, empty = (deck.id for deck in decks)
        db.add_all([
            *[DeckCard(deck_id=wide, oracle_id=card, list_name="main", quantity=2) for card in (A, B, C, D, E, F)],
            DeckCard(deck_id=wide, oracle_id=E, list_name="maybeboard", quantity=1),
            DeckCard(deck_id=loose, oracle_id=G, list_name="main", quantity=1),
            DeckCard(deck_id=loose, oracle_id=H, list_name="main", quantity=1),
            DeckCard(deck_id=empty, oracle_id=A, list_name="maybeboard", quantity=1),
        ])
        db.commit()
    qdrant = FakeQdrant()
    qdrant.add("card_states__a", {"model_version": "m1", "threshold": 0.8}, [
        state_point(1, A, 1, "creates", axis(0)), state_point(2, B, 1, "requires", axis(0)),
        state_point(3, B, 1, "creates", axis(1)), state_point(4, C, 1, "requires", axis(1)),
        state_point(5, C, 1, "creates", axis(2)), state_point(6, A, 1, "requires", axis(2)),
        state_point(7, A, 2, "creates", axis(3)), state_point(8, E, 1, "requires", axis(3)),
        state_point(9, D, 1, "creates", axis(4)), state_point(10, A, 2, "requires", axis(4)),
        state_point(11, F, 1, "requires", axis(5)),
        state_point(12, G, 1, "creates", axis(6)), state_point(13, H, 1, "requires", axis(6)),
    ])
    qdrant.aliases["card_states"] = "card_states__a"
    monkeypatch.setattr(vector, "connect", lambda *args, **kwargs: qdrant.client())
    monkeypatch.delenv("SYNERGY_THRESHOLD", raising=False)
    monkeypatch.delenv("COMMUNITY_K", raising=False)
    app.dependency_overrides[get_card_catalog] = lambda: Catalog()
    GRAPHS.clear()
    yield http, headers, other_headers, (wide, loose, empty)
    GRAPHS.clear()


@pytest.mark.ta("TA-134")
@pytest.mark.req("FR-28", "MSG-29", "MSG-31", "MSG-41")
def test_communities_report_one_none_or_an_empty_deck(purification):
    http, headers, other_headers, (wide, loose, empty) = purification
    response = http.get(f"/api/decks/{wide}/communities", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["analyzable"] and body["k"] == 3
    assert body["message"] == "Kaladė jau vientisa: rastas tik vienas sinergijų potinklis."
    [community] = body["communities"]
    assert community["number"] == 1 and community["size"] == 3
    assert set(community["cards"]) == {A, B, C}
    assert community["top_cards"][0] == A and set(community["top_cards"]) == {A, B, C}
    # Vienintelį potinklį vis tiek galima pasirinkti: pateikiami jo šalinimo pasiūlymai be žemių.
    assert community["removals"] == [
        {"oracle_id": F, "reason": "Neturi ryšių su kitomis kaladės kortomis.", "image": "https://cards.example/Phi.jpg"},
        {"oracle_id": E, "reason": "Nepriklauso jokiam sinergijų potinkliui.", "image": "https://cards.example/Epsilon.jpg"},
    ]

    none = http.get(f"/api/decks/{loose}/communities", headers=headers).json()
    assert none == {"analyzable": True, "k": 3, "communities": [],
                    "message": "Sinergijų potinklių nerasta: kaladės kortos per mažai susijusios."}
    assert http.get(f"/api/decks/{empty}/communities", headers=headers).json() == {
        "analyzable": False, "communities": [], "k": None,
        "message": "Kaladės analizei reikia bent vienos pagrindinės kortos."}
    assert http.get(f"/api/decks/{wide}/communities", headers=other_headers).status_code == 404
    assert http.get(f"/api/decks/{wide}/communities").status_code == 401


@pytest.mark.req("FR-28", "FR-16")
def test_selected_cards_are_removed_or_moved_with_all_copies_in_one_request(purification):
    http, headers, other_headers, (wide, _, _) = purification
    url = f"/api/decks/{wide}/cards"
    http.get(f"/api/decks/{wide}/communities", headers=headers)
    builds = GRAPHS.builds
    assert http.patch(url, headers=other_headers, json={"action": "remove", "oracle_ids": [F]}).status_code == 404
    assert http.patch(url, headers=headers, json={"action": "remove", "oracle_ids": []}).status_code == 422
    # Svarstoma ar nesanti korta – visa užklausa atmetama ir kaladė nepakinta.
    rejected = http.patch(url, headers=headers, json={"action": "remove", "oracle_ids": [F, G]})
    assert rejected.status_code == 409
    before = {(c["oracle_id"], c["list_name"]): c["quantity"] for c in http.get(f"/api/decks/{wide}", headers=headers).json()["cards"]}
    assert before[(F, "main")] == 2

    moved = http.patch(url, headers=headers, json={"action": "move", "oracle_ids": [E, F]})
    assert moved.status_code == 200
    cards = {(c["oracle_id"], c["list_name"]): c["quantity"] for c in moved.json()["cards"]}
    assert (E, "main") not in cards and (F, "main") not in cards
    assert cards[(E, "maybeboard")] == 3 and cards[(F, "maybeboard")] == 2
    assert moved.json()["card_count"] == 8

    removed = http.patch(url, headers=headers, json={"action": "remove", "oracle_ids": [C, C]})
    assert removed.status_code == 200
    assert (C, "main") not in {(c["oracle_id"], c["list_name"]) for c in removed.json()["cards"]}
    assert removed.json()["card_count"] == 6
    after = http.get(f"/api/decks/{wide}/communities", headers=headers).json()
    assert GRAPHS.builds > builds                                       # KD-12: grafas sudarytas iš naujo
    assert after["communities"] == [] and after["message"].startswith("Sinergijų potinklių nerasta")

"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-13 Kaladės kortų sąrašo redagavimas; TS-16 Kortų sąveikų paaiškinimas; TS-19 Vietos naujai kortai radimas; TS-21 Sinergijų grafo sudarymas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

import pytest

from app.data import vector
from app.data.models import Deck, DeckCard
from app.domain.card_catalog import get_card_catalog
from app.domain.synergy_graph import GRAPHS
from app.main import app
from qdrant_fake import FakeQdrant
from test_decks import COLORLESS, MULTI, RED, WHITE, Catalog, register


# TA-093 · TS-13 · I + E · neįgyvendinta
# Įvestis: Kaladė su žinomu sinergijų grafu
# Laukiama: Eilutėse ryšių skaičiai sveikaisiais skaičiais su ↙ ir ↗; manos ir savęs ryšiai
#   neįskaičiuoti; atsietai kortai 0 ir 0
# @pytest.mark.ta("TA-093")
# @pytest.mark.req("FR-12", "FR-29", "NFR-25")

# TA-127 · TS-19 · I · neįgyvendinta
# Įvestis: Paieška atlikta
# Laukiama: Atmintyje laikomas kaladės grafas nepakito
# @pytest.mark.ta("TA-127")
# @pytest.mark.req("NFR-41")

# TA-144 · TS-21 · I · neįgyvendinta (vektoriai pagal kaladės kortų ID jau tikrinami
#   test_synergy_counts_relations_and_reads_vectors_of_deck_cards_only; spalvų filtras – su FR-23)
# Įvestis: Grafo sudarymas
# Laukiama: Vektoriai gaunami iš „Qdrant“ pagal kaladės kortų ID; artimiausių kaimynų paieška
#   filtruoja pagal spalvas
# @pytest.mark.ta("TA-144")
# @pytest.mark.req("NFR-06", "FR-23")



# --- TS-21 ir TS-16 API testai be išorinių paslaugų: SQLite (fiktūra client) ir FakeQdrant ---

# Plains (WHITE) įgalina Multicolor card (MULTI); Lightning Bolt (RED) – svarstoma, jį įgalina MULTI.
X, Y, Z = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]


def state_point(n: int, card: str, ability: int, kind: str, vector_: list[float], mana_only=False) -> dict:
    return {"id": f"00000000-0000-0000-0001-{n:012d}", "vector": vector_, "payload": {
        "card_id": card, "key": f":{ability}:{kind[0]}", "kind": kind, "text": f"{kind} {n}",
        "ability_text": f"ability {n}", "mana_only": mana_only, "rule_self_satisfied": False,
        "model_version": "m1"}}


@pytest.fixture
def synergy_data(client, monkeypatch):
    http, factory = client
    owner, headers = register(http, "synergy@example.com")
    _, other_headers = register(http, "stranger@example.com")
    with factory() as db:
        deck, empty = Deck(user_id=owner, name="Synergy"), Deck(user_id=owner, name="Empty")
        db.add_all([deck, empty])
        db.flush()
        db.add_all([
            DeckCard(deck_id=deck.id, oracle_id=WHITE, list_name="main", quantity=1),
            DeckCard(deck_id=deck.id, oracle_id=MULTI, list_name="main", quantity=2),
            DeckCard(deck_id=deck.id, oracle_id=RED, list_name="maybeboard", quantity=1),
            DeckCard(deck_id=empty.id, oracle_id=RED, list_name="maybeboard", quantity=3),
        ])
        db.commit()
        ids = deck.id, empty.id
    qdrant = FakeQdrant()
    qdrant.add("card_states__a", {"model_version": "m1", "threshold": 0.8}, [
        state_point(1, WHITE, 1, "creates", X),
        state_point(2, MULTI, 1, "requires", X),
        state_point(3, MULTI, 1, "creates", Y),
        state_point(4, RED, 1, "requires", Y),
        state_point(5, RED, 1, "creates", Z),
        state_point(6, COLORLESS, 1, "creates", Z),
    ])
    qdrant.aliases["card_states"] = "card_states__a"
    monkeypatch.setattr(vector, "connect", lambda *args, **kwargs: qdrant.client())
    monkeypatch.delenv("SYNERGY_THRESHOLD", raising=False)
    app.dependency_overrides[get_card_catalog] = lambda: Catalog()
    GRAPHS.clear()
    yield http, headers, other_headers, ids, qdrant
    GRAPHS.clear()


def cards_by_id(response) -> dict[str, dict]:
    return {card["oracle_id"]: card for card in response.json()["cards"]}


@pytest.mark.ta("TA-143")
@pytest.mark.req("NFR-41")
def test_graph_is_kept_in_memory_until_the_deck_changes(synergy_data):
    http, headers, _, (deck_id, _), _ = synergy_data
    url = f"/api/decks/{deck_id}/synergy"
    first = http.get(url, headers=headers)
    assert first.status_code == 200
    assert http.get(url, headers=headers).json() == first.json()
    assert GRAPHS.builds == 1
    moved = http.patch(f"/api/decks/{deck_id}/cards/{RED}", headers=headers,
                       json={"list_name": "maybeboard", "action": "move"})
    assert moved.status_code == 200
    after = http.get(url, headers=headers)
    assert GRAPHS.builds == 2
    assert cards_by_id(after)[RED]["enabled_by_count"] == 1


@pytest.mark.req("FR-22", "FR-29", "NFR-06")
def test_synergy_counts_relations_and_reads_vectors_of_deck_cards_only(synergy_data):
    http, headers, _, (deck_id, _), qdrant = synergy_data
    response = http.get(f"/api/decks/{deck_id}/synergy", headers=headers)
    body = response.json()
    assert body["analyzable"] and body["model_version"] == "m1" and body["threshold"] == 0.8
    cards = cards_by_id(response)
    assert set(cards) == {WHITE, MULTI}                       # svarstoma korta grafe nedalyvauja
    assert (cards[WHITE]["enables_count"], cards[WHITE]["enabled_by_count"]) == (1, 0)
    assert (cards[MULTI]["enables_count"], cards[MULTI]["enabled_by_count"]) == (0, 1)
    assert cards[MULTI]["enabled_by"] == [{"oracle_id": WHITE, "mana": False}]
    detail = http.get(f"/api/decks/{deck_id}/synergy/cards/{MULTI}", headers=headers).json()
    assert detail["enabled_by"][0]["pairs"][0]["source_ability"] == "ability 1"
    assert detail["enabled_by"][0]["pairs"][0]["target_ability"] == "ability 2"
    assert detail["enabled_by"][0]["pairs"][0]["source_is_body"] is False
    assert detail["enabled_by"][0]["pairs"][0]["target_is_casting_cost"] is False
    scroll = qdrant.scrolls[-1]
    assert scroll["with_vector"] is True
    assert scroll["filter"]["must"] == [{"key": "card_id", "match": {"any": sorted([WHITE, MULTI])}}]


@pytest.mark.req("FR-22", "MSG-29", "NFR-08")
def test_empty_deck_cannot_be_analyzed_and_other_users_deck_is_hidden(synergy_data):
    http, headers, other_headers, (deck_id, empty_id), _ = synergy_data
    empty = http.get(f"/api/decks/{empty_id}/synergy", headers=headers)
    assert empty.status_code == 200
    assert empty.json() == {"analyzable": False, "message": "Kaladės analizei reikia bent vienos pagrindinės kortos.",
                            "cards": []}
    assert http.get(f"/api/decks/{deck_id}/synergy", headers=other_headers).status_code == 404
    assert http.get(f"/api/decks/{deck_id}/synergy").status_code == 401


@pytest.mark.req("NFR-56")
def test_threshold_can_be_changed_in_configuration(synergy_data, monkeypatch):
    http, headers, _, (deck_id, _), _ = synergy_data
    monkeypatch.setenv("SYNERGY_THRESHOLD", "1.01")
    body = http.get(f"/api/decks/{deck_id}/synergy", headers=headers).json()
    assert body["threshold"] == 1.01
    assert all(card["enables_count"] == 0 for card in body["cards"])


@pytest.mark.ta("TA-110")
@pytest.mark.req("FR-21", "FR-22", "NFR-41")
def test_card_relations_for_a_maybeboard_card_leave_the_deck_graph_unchanged(synergy_data):
    http, headers, _, (deck_id, _), _ = synergy_data
    http.get(f"/api/decks/{deck_id}/synergy", headers=headers)
    cached = GRAPHS.peek(deck_id)
    response = http.get(f"/api/decks/{deck_id}/synergy/cards/{RED}", headers=headers)
    assert response.status_code == 200
    card = response.json()
    assert card["oracle_id"] == RED and card["enabled_by_count"] == 1
    assert card["enabled_by"][0]["oracle_id"] == MULTI
    assert GRAPHS.peek(deck_id) is cached and GRAPHS.builds == 1
    assert RED not in cached.cards
    deck = http.get(f"/api/decks/{deck_id}", headers=headers).json()
    assert {(c["oracle_id"], c["list_name"]) for c in deck["cards"]} == {
        (WHITE, "main"), (MULTI, "main"), (RED, "maybeboard")}
    missing = "00000000-0000-0000-0000-00000000ffff"
    assert http.get(f"/api/decks/{deck_id}/synergy/cards/{missing}", headers=headers).status_code == 404


@pytest.mark.req("NFR-33")
def test_missing_state_collection_returns_service_unavailable(synergy_data):
    http, headers, _, (deck_id, _), qdrant = synergy_data
    qdrant.collections.clear()
    qdrant.aliases.clear()
    response = http.get(f"/api/decks/{deck_id}/synergy", headers=headers)
    assert response.status_code == 503


def test_missing_states_show_unknown_card_in_summary_and_detail(synergy_data):
    http, headers, _, (deck_id, _), qdrant = synergy_data
    qdrant.collections["card_states__a"]["points"].clear()
    path = f"/api/decks/{deck_id}/synergy"
    cards = cards_by_id(http.get(path, headers=headers))
    assert cards[WHITE]["status"] == "unknown"
    detail = http.get(f"{path}/cards/{WHITE}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["status"] == "unknown"


@pytest.mark.ta("TA-120", "TA-122", "TA-123")
@pytest.mark.req("FR-24", "FR-27", "L-14", "MSG-28", "MSG-29")
def test_removal_recommendations_use_main_cards_and_keep_deck_until_confirmed(synergy_data):
    http, headers, other, (deck_id, empty), _ = synergy_data
    url = f"/api/decks/{deck_id}"
    suffix = "/recommendations/removals"
    assert http.get(url + suffix, headers=other).status_code == 404
    assert http.get(f"/api/decks/{empty}" + suffix, headers=headers).json() == {
        "analyzable": False, "recommendations": [], "message": "Kaladės analizei reikia bent vienos pagrindinės kortos."}
    before = http.get(url, headers=headers).json()
    response = http.get(url + suffix, headers=headers)
    assert response.status_code == 200
    assert [item["card"]["oracle_id"] for item in response.json()["recommendations"]] == [MULTI]
    recommendation = response.json()["recommendations"][0]
    assert recommendation["enabled_by"] == ["Plains"]
    assert recommendation["enables"] == []
    assert http.get(url, headers=headers).json() == before

    for expected in [2, 1]:
        response = http.patch(url + "/cards/" + MULTI, headers=headers,
                              json={"list_name": "main", "action": "decrease"})
        assert response.status_code == 200
        assert response.json()["card_count"] == expected
    assert http.get(url + suffix, headers=headers).json() == {
        "analyzable": True, "recommendations": [], "message": "Kaladėje nėra kortų, kurias būtų verta išimti."}


@pytest.mark.ta("TA-120")
@pytest.mark.req("FR-24")
def test_removal_recommendations_never_include_an_isolated_land(synergy_data):
    http, headers, _, (deck_id, _), qdrant = synergy_data
    land_state = state_point(1, WHITE, 1, "requires", Z)
    qdrant.points("card_states")[land_state["id"]] = land_state
    url = f"/api/decks/{deck_id}"

    graph = http.get(url + "/synergy/cards/" + WHITE, headers=headers)
    assert graph.status_code == 200
    assert graph.json()["status"] == "isolated"
    response = http.get(url + "/recommendations/removals", headers=headers)
    assert response.status_code == 200
    assert [row["card"]["oracle_id"] for row in response.json()["recommendations"]] == [MULTI]


@pytest.mark.ta("TA-124", "TA-125", "TA-127")
@pytest.mark.req("FR-25", "FR-27", "NFR-41")
def test_find_slot_and_swap_one_copy(synergy_data):
    http, headers, other, (deck_id, _), _ = synergy_data
    url = f"/api/decks/{deck_id}"
    before = http.get(url, headers=headers).json()
    http.get(url + "/synergy", headers=headers)
    cached = GRAPHS.peek(deck_id)
    search = url + "/recommendations/slot?card_id=" + RED
    assert http.get(search, headers=other).status_code == 404
    candidates = http.get(search, headers=headers).json()["candidates"]
    assert [card["oracle_id"] for card in candidates] == [MULTI]
    assert "įgalina 1" in candidates[0]["reason"]  # MULTI enables the incoming RED
    assert GRAPHS.peek(deck_id) is cached
    assert http.get(url, headers=headers).json() == before
    def swap(outgoing):
        return http.post(url + "/swap", headers=headers, json={"incoming": RED, "outgoing": outgoing})
    assert swap(WHITE).status_code == 409  # land
    updated = swap(MULTI).json()
    assert updated["card_count"] == before["card_count"]
    assert {(c["oracle_id"], c["list_name"]): c["quantity"] for c in updated["cards"]} == {
        (WHITE, "main"): 1, (MULTI, "main"): 1, (RED, "main"): 1, (MULTI, "maybeboard"): 1}
    assert GRAPHS.peek(deck_id) is None
    assert swap(MULTI).status_code == 409
    assert http.get(url, headers=headers).json() == updated


@pytest.mark.ta("TA-126")
@pytest.mark.req("FR-25", "MSG-29", "MSG-30")
def test_find_slot_empty_or_land_only(synergy_data):
    http, headers, _, (deck_id, empty), _ = synergy_data
    suffix = "/recommendations/slot?card_id=" + RED
    assert http.get(f"/api/decks/{empty}" + suffix, headers=headers).json() == {
        "candidates": [], "message": "Kaladės analizei reikia bent vienos pagrindinės kortos."}
    url = f"/api/decks/{deck_id}"
    assert http.patch(url + "/cards/" + MULTI, headers=headers,
                      json={"list_name": "main", "action": "remove"}).status_code == 200
    assert http.get(url + suffix, headers=headers).json() == {
        "candidates": [], "message": "Tinkamų išimti kortų nerasta: kaladėje yra tik žemės kortos."}


@pytest.mark.ta("TA-124")
@pytest.mark.req("FR-25")
def test_slot_uses_removal_order_and_reasons_for_the_same_graph(synergy_data):
    http, headers, _, (deck_id, _), _ = synergy_data
    url = f"/api/decks/{deck_id}"
    # RED lies in both lists, so both endpoints see the same graph.
    added = http.post(url + "/cards", headers=headers,
                      json={"oracle_id": RED, "list_name": "main", "action": "add"})
    assert added.status_code == 200
    removals = http.get(url + "/recommendations/removals", headers=headers).json()["recommendations"]
    expected = [
        {"oracle_id": row["card"]["oracle_id"], "name": row["card"]["name"], "image": row["image"],
         "reason": row["reason"]}
        for row in removals if row["card"]["oracle_id"] != RED
    ][:3]
    assert expected
    response = http.get(url + "/recommendations/slot", headers=headers, params={"card_id": RED})
    assert response.status_code == 200
    assert response.json()["candidates"] == expected

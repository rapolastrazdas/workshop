"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-06 Semantinė paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-039 · TS-06 · I · planuojamas
# Įvestis: Užklausa „draw a card when a creature dies“
# Laukiama: Koduotuvas iškviečiamas lygiai vieną kartą (tik užklausai), kortų vektoriai
#   neperskaičiuojami
# @pytest.mark.ta("TA-039")
# @pytest.mark.req("FR-19", "NFR-39")

# TA-042 · TS-06 · I + E · planuojamas
# Įvestis: Rezultato elementas
# Laukiama: Rodomas artimiausios būsenos gebėjimo originalus tekstas
# @pytest.mark.ta("TA-042")
# @pytest.mark.req("FR-19", "L-01")

# TA-043 · TS-06 · I + V · planuojamas
# Įvestis: 200 ir 201 simbolio užklausa
# Laukiama: 200 priimama, 201 – atmetama
# @pytest.mark.ta("TA-043")
# @pytest.mark.req("FR-19", "UI-06")

# TA-045 · TS-06 · I · planuojamas
# Įvestis: Užklausa be rezultatų
# Laukiama: MSG-25
# @pytest.mark.ta("TA-045")
# @pytest.mark.req("FR-19", "MSG-25")

import httpx
import pytest

from app.data import scryfall, vector
from app.domain import semantic_search, syntax_search, vectorizer
from app.domain.card_catalog import get_card_catalog
from app.main import app
from qdrant_fake import FakeQdrant
from test_decks import register

QUERY = "draw a card when a creature dies"
# Užklausos vektorius ir būsenų vektoriai: panašumas = pirmoji būsenos vektoriaus koordinatė.
QUERY_VECTOR = [1.0, 0.0]


def unit(similarity: float) -> list[float]:
    return [similarity, (1 - similarity ** 2) ** 0.5]


class Encoder:
    version, threshold = "m1", 0.6

    def __init__(self):
        self.queries: list[str] = []

    def encode_query(self, text: str) -> list[float]:
        self.queries.append(text)
        return QUERY_VECTOR

    def encode(self, texts):
        raise AssertionError("Kortų būsenų vektoriai paieškos metu neperskaičiuojami (NFR-39)")


class Catalog:
    def __init__(self, cards: dict[str, dict]):
        self.cards = cards

    def payloads_for(self, ids, fields):
        return {card_id: self.cards[card_id] for card_id in ids if card_id in self.cards}


def card_id(n: int) -> str:
    return f"00000000-0000-0000-0000-{n:012d}"


def point(n: int, card: int, similarity: float, ability: str) -> dict:
    return {"id": f"00000000-0000-0000-0001-{n:012d}", "vector": unit(similarity), "payload": {
        "card_id": card_id(card), "key": f":{n}:r", "kind": "requires", "text": f"state {n}",
        "ability_text": ability, "mana_only": False, "model_version": "m1"}}


@pytest.fixture
def semantic(client, monkeypatch):
    http, _ = client
    qdrant = FakeQdrant()
    points = [
        point(1, 1, 0.95, "Whenever another creature you control dies, draw a card."),
        point(2, 1, 0.70, "{T}: Add {G}."),
        point(3, 2, 0.80, "When this creature dies, draw a card."),
        point(4, 3, 0.30, "Flying"),
    ] + [point(10 + i, 10 + i, 0.61 + i * 0.001, f"ability {i}") for i in range(30)]
    qdrant.add("card_states__a", {"model_version": "m1", "threshold": 0.6}, points)
    qdrant.aliases["card_states"] = "card_states__a"
    monkeypatch.setattr(vector, "connect", lambda *args, **kwargs: qdrant.client())
    encoder = Encoder()
    monkeypatch.setenv("MODEL_VERSION", encoder.version)
    monkeypatch.setattr(vectorizer, "get_encoder", lambda version: encoder)
    monkeypatch.delenv("SEMANTIC_SEARCH_THRESHOLD", raising=False)
    cards = {card_id(n): {"name": f"Card {n}", "type_line": "Creature — Elf", "image_url": f"https://img/{n}.jpg",
                          "oracle_text": "text", "cmc": 2, "card_faces": []} for n in [1, 2, 3, *range(10, 40)]}
    app.dependency_overrides[get_card_catalog] = lambda: Catalog(cards)
    for state in (semantic_search.cache, syntax_search.recent_searches):
        state.clear()
    yield http, encoder, qdrant
    for state in (semantic_search.cache, syntax_search.recent_searches):
        state.clear()


def natural(http, q: str, page: int = 1):
    return http.get("/api/cards/search", params={"mode": "natural", "q": q, "page": page})


@pytest.mark.ta("TA-036")
@pytest.mark.req("NFR-33")
def test_deck_edits_and_semantic_search_work_during_scryfall_outage(semantic, monkeypatch):
    http, encoder, _ = semantic

    def unavailable(*args):
        raise httpx.ConnectError("Scryfall is unavailable")

    monkeypatch.setattr(scryfall, "search_cards", unavailable)
    syntax = http.get("/api/cards/search", params={"mode": "syntax", "q": "offline syntax"})
    assert syntax.status_code == 503

    _, headers = register(http, "search-outage@example.com")
    created = http.post("/api/decks", headers=headers, json={"name": "Offline search deck"})
    assert created.status_code == 201
    path = f"/api/decks/{created.json()['deck']['id']}"
    edited = http.post(path + "/cards", headers=headers, json={
        "oracle_id": card_id(1), "list_name": "main", "action": "add",
    })
    assert edited.status_code == 200
    saved = http.get(path, headers=headers)
    assert saved.status_code == 200
    assert saved.json()["card_count"] == 1

    result = natural(http, QUERY)
    assert result.status_code == 200
    assert result.json()["cards"][0]["id"] == card_id(1)
    assert encoder.queries == [QUERY]


@pytest.mark.ta("TA-039")
@pytest.mark.req("FR-19", "NFR-39", "NI-14.2")
def test_only_the_query_is_encoded_once_and_states_come_from_qdrant(semantic):
    http, encoder, qdrant = semantic
    first = natural(http, QUERY)
    assert first.status_code == 200
    assert natural(http, QUERY, page=2).status_code == 200      # „Rodyti daugiau“ – be naujo vektoriaus
    assert encoder.queries == [QUERY]
    query, = qdrant.queries
    # Kandidatės ieškomos su sumažintu slenksčiu (kelių būsenų derinys), jų būsenos skaitomos su vektoriais.
    assert query["query"] == QUERY_VECTOR and query["score_threshold"] == pytest.approx(0.45)
    scroll, = qdrant.scrolls
    assert scroll["with_vector"] is True and scroll["filter"]["must"][0]["key"] == "card_id"


@pytest.mark.ta("TA-042")
@pytest.mark.req("FR-19", "L-01", "NI-14.4")
def test_each_result_shows_the_original_text_of_the_nearest_ability(semantic):
    http, _, _ = semantic
    body = natural(http, QUERY).json()
    assert body["total"] == 32                                  # 3-ioji korta žemiau slenksčio
    assert body["more"] is True and body["total_is_estimate"] is False
    first, second = body["cards"][:2]
    assert first["id"] == card_id(1) and first["name"] == "Card 1" and first["type"] == "Creature — Elf"
    assert first["match_text"] == "Whenever another creature you control dies, draw a card."
    assert first["image"] == "https://img/1.jpg" and first["info"]["name"] == "Card 1"
    assert second["match_text"] == "When this creature dies, draw a card."
    assert [card["id"] for card in body["cards"]].count(card_id(1)) == 1


@pytest.mark.req("FR-19")
def test_results_are_paged_by_8_then_24_in_similarity_order(semantic):
    http, _, _ = semantic
    pages = [natural(http, QUERY, page).json() for page in (1, 2)]
    assert [len(page["cards"]) for page in pages] == [8, 24]
    assert pages[1]["more"] is False
    scores = [card["similarity"] for page in pages for card in page["cards"]]
    assert scores == sorted(scores, reverse=True)


@pytest.mark.ta("TA-043")
@pytest.mark.req("FR-19", "UI-06", "NI-14.2")
def test_query_of_200_characters_is_accepted_and_201_rejected(semantic):
    http, encoder, _ = semantic
    assert natural(http, "a" * 200).status_code == 200
    rejected = natural(http, "a" * 201)
    assert rejected.status_code == 422
    assert encoder.queries == ["a" * 200]


@pytest.mark.ta("TA-045")
@pytest.mark.req("FR-19", "MSG-25")
def test_query_without_matches_returns_an_empty_result(semantic, monkeypatch):
    http, _, _ = semantic
    monkeypatch.setenv("SEMANTIC_SEARCH_THRESHOLD", "0.99")
    response = natural(http, "zzz")
    assert response.status_code == 200
    assert response.json() == {"cards": [], "total": 0, "more": False, "total_is_estimate": False}


@pytest.mark.ta("TA-039")
@pytest.mark.req("FR-19", "NFR-39")
def test_search_uses_the_model_of_the_active_collection_during_rollout(semantic, monkeypatch):
    http, old_encoder, qdrant = semantic
    new_encoder = Encoder()
    new_encoder.version = "m2"
    monkeypatch.setenv("MODEL_VERSION", new_encoder.version)
    encoders = {model.version: model for model in (old_encoder, new_encoder)}
    monkeypatch.setattr(vectorizer, "get_encoder", encoders.__getitem__)
    qdrant.add("card_states__b", {"model_version": new_encoder.version, "threshold": 0.6}, [
        point(50, 2, 0.99, "Draw a card."),
    ])

    before = natural(http, QUERY)
    assert before.status_code == 200
    assert before.json()["cards"][0]["id"] == card_id(1)
    assert old_encoder.queries == [QUERY]
    assert new_encoder.queries == []

    qdrant.aliases["card_states"] = "card_states__b"
    after = natural(http, QUERY)
    assert after.status_code == 200
    assert [card["id"] for card in after.json()["cards"]] == [card_id(2)]
    assert old_encoder.queries == new_encoder.queries == [QUERY]


@pytest.mark.req("FR-19")
def test_search_is_unavailable_without_a_model(semantic, monkeypatch):
    http, _, _ = semantic
    monkeypatch.delenv("MODEL_VERSION")
    response = natural(http, QUERY)
    assert response.status_code == 503
    assert response.json()["detail"] == "Kortų paieška laikinai neveikia. Bandykite vėliau."

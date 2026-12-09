"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-07 Panašių kortų paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų

Šie testai veikia be išorinių paslaugų: SQLite (fiktūra client) ir FakeQdrant.
"""

import pytest

from app.data import vector
from app.domain import similar_search, syntax_search
from app.domain.card_catalog import get_card_catalog
from app.domain.card_list import normalize_card_name
from app.main import app
from qdrant_fake import FakeQdrant

BOLT, SHOCK, STRIKE, ALTAR, BEAR = (f"00000000-0000-0000-0000-00000000000{n}" for n in range(1, 6))
NAMES = {BOLT: "Lightning Bolt", SHOCK: "Shock", STRIKE: "Lightning Strike", ALTAR: "Ashnod's Altar",
         BEAR: "Grizzly Bears"}


class Catalog:
    def payloads_for(self, ids, fields):
        return {card_id: {"name": NAMES[card_id], "type_line": "Instant", "oracle_text": "",
                          "image_url": f"https://img/{card_id}.jpg", "cmc": 1}
                for card_id in ids if card_id in NAMES}

    def find_by_names(self, names):
        known = {normalize_card_name(name): card_id for card_id, name in NAMES.items()}
        return {name: known[name] for name in names if name in known}


def state(n: int, card: str, kind: str, vector_: list[float]) -> dict:
    return {"id": f"00000000-0000-0000-0001-{n:012d}", "vector": vector_, "payload": {
        "card_id": card, "key": f"0:{n}:{kind[0]}", "kind": kind, "text": f"{kind} {n}",
        "ability_text": f"{NAMES[card]} ability", "model_version": "m1"}}


@pytest.fixture
def similar_data(client, monkeypatch):
    http, _ = client
    qdrant = FakeQdrant()
    qdrant.add("card_states__a", {"model_version": "m1", "threshold": 0.7}, [
        state(1, BOLT, "creates", [1.0, 0.0, 0.0]),
        state(2, SHOCK, "creates", [0.8, 0.6, 0.0]),       # 0.8
        state(3, STRIKE, "creates", [0.96, 0.28, 0.0]),    # 0.96
        state(4, BEAR, "creates", [0.0, 1.0, 0.0]),        # 0 – žemiau slenksčio
        state(5, BEAR, "requires", [1.0, 0.0, 0.0]),       # kita rūšis nelyginama
        state(6, ALTAR, "creates", [0.0, 0.0, 1.0]),
    ])
    qdrant.aliases["card_states"] = "card_states__a"
    monkeypatch.setattr(vector, "connect", lambda *args, **kwargs: qdrant.client())
    monkeypatch.delenv("SIMILAR_CARDS_THRESHOLD", raising=False)
    app.dependency_overrides[get_card_catalog] = lambda: Catalog()
    similar_search.cache.clear()
    syntax_search.recent_searches.clear()
    yield http, qdrant
    similar_search.cache.clear()
    syntax_search.recent_searches.clear()


def similar(http, name: str, **params):
    return http.get("/api/cards/search", params={"q": name, "mode": "similar", **params})


# TA-047 · TS-07 · V + I
@pytest.mark.ta("TA-047")
@pytest.mark.req("FR-20")
def test_similar_cards_exclude_the_card_and_are_sorted_with_closest_ability(similar_data, monkeypatch):
    http, qdrant = similar_data
    response = similar(http, "Lightning Bolt")
    assert response.status_code == 200
    body = response.json()
    assert [card["name"] for card in body["cards"]] == ["Lightning Strike", "Shock"]
    assert [card["similarity"] for card in body["cards"]] == pytest.approx([0.96, 0.8])
    assert body["cards"][0]["match_text"] == "Lightning Strike ability"
    assert body["cards"][0]["info"]["name"] == "Lightning Strike"
    assert body["total"] == 2 and body["more"] is False and body["total_is_estimate"] is False
    query = qdrant.queries[0]
    assert query["score_threshold"] == pytest.approx(0.55)    # slenkstis − kandidatų paraštė (derinys)
    assert query["filter"]["must"] == [{"key": "kind", "match": {"value": "creates"}}]
    assert query["filter"]["must_not"] == [{"key": "card_id", "match": {"value": BOLT}}]

    monkeypatch.setenv("SIMILAR_CARDS_THRESHOLD", "0.9")      # NFR-56: slenkstis iš konfigūracijos
    assert [card["name"] for card in similar(http, "lightning bolt").json()["cards"]] == ["Lightning Strike"]


# TA-048 · TS-07 · I
# Įvestis: „ashnods altar“; neegzistuojantis pavadinimas; 150 ir 151 simbolio pavadinimas
# Laukiama: Randama „Ashnod's Altar“; neegzistuojančiam – MSG-25; 151 – atmetama
@pytest.mark.ta("TA-048")
@pytest.mark.req("FR-20", "MSG-25")
def test_similar_search_finds_card_by_name_and_limits_name_length(similar_data):
    http, qdrant = similar_data
    assert similar(http, "ashnods altar").status_code == 200
    assert qdrant.scrolls[0]["filter"]["must"] == [{"key": "card_id", "match": {"any": [ALTAR]}}]
    missing = similar(http, "No Such Card")
    assert missing.status_code == 200 and missing.json() == {
        "cards": [], "total": 0, "more": False, "total_is_estimate": False}
    assert similar(http, "x" * 150).status_code == 200
    too_long = similar(http, "x" * 151)
    assert too_long.status_code == 422
    assert too_long.json()["detail"] == "Kortos pavadinimas gali būti ne ilgesnis nei 150 simbolių."


@pytest.mark.ta("TA-047")
@pytest.mark.req("FR-20")
def test_similar_search_reads_one_collection_even_when_the_alias_changes(similar_data, monkeypatch):
    http, qdrant = similar_data
    qdrant.add("card_states__b", {"model_version": "m2", "threshold": 0.7}, [
        state(21, BOLT, "creates", [1.0, 0.0, 0.0]),
        state(22, BEAR, "creates", [1.0, 0.0, 0.0]),
    ])
    original_search = vector.search

    def switch_collection(*args, **kwargs):
        qdrant.aliases["card_states"] = "card_states__b"
        return original_search(*args, **kwargs)

    monkeypatch.setattr(vector, "search", switch_collection)
    before = similar(http, "Lightning Bolt")
    assert before.status_code == 200
    assert [card["id"] for card in before.json()["cards"]] == [STRIKE, SHOCK]
    after = similar(http, "Lightning Bolt")
    assert after.status_code == 200
    assert [card["id"] for card in after.json()["cards"]] == [BEAR]


@pytest.mark.req("FR-20")
def test_similar_results_are_paged_like_other_searches(similar_data, monkeypatch):
    http, qdrant = similar_data
    extra = [f"00000000-0000-0000-0000-0000000001{n:02}" for n in range(40)]
    for n, card in enumerate(extra):
        monkeypatch.setitem(NAMES, card, f"Copy {n:02}")
        qdrant.collections["card_states__a"]["points"][f"p{n}"] = {**state(200 + n, card, "creates", [0.8, 0.6, 0.0]),
                                                                  "id": f"p{n}"}
    first = similar(http, "Lightning Bolt", page=1).json()
    second = similar(http, "Lightning Bolt", page=2).json()
    third = similar(http, "Lightning Bolt", page=3).json()
    assert first["total"] == 42 and first["more"] and second["more"] and not third["more"]
    assert [len(page["cards"]) for page in (first, second, third)] == [8, 24, 10]
    assert first["cards"][0]["name"] == "Lightning Strike"
    assert len(qdrant.queries) == 1          # kiti puslapiai imami iš atmintyje laikomo rezultato


@pytest.mark.req("FR-20")
def test_similar_search_reports_unavailable_vectors(similar_data):
    http, qdrant = similar_data
    qdrant.aliases.clear()
    qdrant.collections.clear()
    response = similar(http, "Lightning Bolt")
    assert response.status_code == 503
    assert response.json()["detail"] == "Kortų paieška laikinai neveikia. Bandykite vėliau."


@pytest.mark.req("FR-20")
def test_card_whose_states_together_match_is_found_although_none_does_alone(similar_data, monkeypatch):
    http, qdrant = similar_data
    frog = "00000000-0000-0000-0000-000000000099"
    monkeypatch.setitem(NAMES, frog, "Frog Card")
    points = qdrant.collections["card_states__a"]["points"]
    for n, vector_ in enumerate(([0.6, 0.8, 0.0], [0.6, -0.8, 0.0])):     # po 0,6 – žemiau 0,7 slenksčio
        point = state(300 + n, frog, "creates", vector_)
        points[point["id"]] = point
    names = [card["name"] for card in similar(http, "Lightning Bolt").json()["cards"]]
    assert names == ["Frog Card", "Lightning Strike", "Shock"]

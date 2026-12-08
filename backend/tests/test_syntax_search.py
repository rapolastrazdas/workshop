from types import SimpleNamespace

import httpx
import pytest

from app.data import scryfall
from app.domain import syntax_search
from app.domain.card_catalog import get_card_catalog
from app.main import app


@pytest.fixture(autouse=True)
def clear_search_state():
    for state in (syntax_search.cache, syntax_search.recent_searches):
        state.clear()
    yield
    for state in (syntax_search.cache, syntax_search.recent_searches):
        state.clear()


@pytest.mark.ta("TA-027", "TA-030", "TA-035")
@pytest.mark.req("NI-13.2", "NI-13.6", "NI-13.7")
def test_search_loads_upstream_pages_on_demand_and_caches_for_a_day(client, monkeypatch):
    http, _ = client
    now = [0]
    monkeypatch.setattr(syntax_search, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def card(index):
        return {"oracle_id": str(index), "name": f"Card {index:02}", "type_line": "Instant"}

    calls = []

    def upstream(query, page):
        calls.append((query, page))
        if page == 1:
            return {"data": [card(i) for i in range(20)], "has_more": True, "total_cards": 42}
        return {"data": [card(i) for i in range(20, 42)], "has_more": False, "total_cards": 42}

    class Catalog:
        def payloads_for(self, ids, fields):
            return {card_id: {} for card_id in ids if int(card_id) % 7 != 0}

    monkeypatch.setattr(scryfall, "search_cards", upstream)
    app.dependency_overrides[get_card_catalog] = Catalog
    expected = [str(i) for i in range(42) if i % 7]
    query = "(t:instant OR fire) game:paper -st:token -st:memorabilia -st:minigame -st:alchemy"
    for page, portion in [(1, expected[:8]), (2, expected[8:32]), (3, expected[32:])]:
        response = http.get("/api/cards/search", params={"q": "t:instant OR fire", "page": page})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == (39 if page == 1 else len(expected))
        assert data["total_is_estimate"] == (page == 1)
        assert data["more"] == (page < 3)
        assert [hit["id"] for hit in data["cards"]] == portion
        assert calls == ([(query, 1)] if page == 1 else [(query, 1), (query, 2)])
    assert calls == [(query, 1), (query, 2)]
    now[0] = 86_399
    assert http.get("/api/cards/search", params={"q": "t:instant OR fire"}).status_code == 200
    assert len(calls) == 2
    now[0] = 86_400
    assert http.get("/api/cards/search", params={"q": "t:instant OR fire"}).status_code == 200
    assert calls == [(query, 1), (query, 2), (query, 1)]

    def offline(*_):
        raise httpx.ConnectError("Scryfall is unavailable")

    monkeypatch.setattr(scryfall, "search_cards", offline)
    assert http.get("/api/cards/search", params={"q": "t:instant OR fire"}).status_code == 200
    unavailable = http.get("/api/cards/search", params={"q": "different query"})
    assert unavailable.status_code == 503
    assert unavailable.json()["detail"] == "Kortų paieška laikinai neveikia. Bandykite vėliau."


@pytest.mark.ta("TA-032")
@pytest.mark.req("FR-18", "NI-13.4")
def test_search_loads_the_second_scryfall_page_after_first_175_cards(client, monkeypatch):
    http, _ = client
    fetched = []

    def upstream(query, page):
        fetched.append(page)
        start, stop = (0, 175) if page == 1 else (175, 200)
        return {
            "data": [{"oracle_id": str(i), "name": f"Card {i:03}", "type_line": "Instant"}
                     for i in range(start, stop)],
            "has_more": page == 1, "total_cards": 200,
        }

    class Catalog:
        def payloads_for(self, ids, fields):
            return {card_id: {} for card_id in ids}

    monkeypatch.setattr(scryfall, "search_cards", upstream)
    app.dependency_overrides[get_card_catalog] = Catalog
    results = []
    for page in range(1, 10):
        response = http.get("/api/cards/search", params={"q": "t:instant", "page": page})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 200
        assert data["more"] == (page < 9)
        assert fetched == ([1] if page < 8 else [1, 2])
        assert len(data["cards"]) == (8 if page == 1 else 24)
        results.extend(card["id"] for card in data["cards"])
    assert results == [str(i) for i in range(200)]


@pytest.mark.ta("TA-032")
@pytest.mark.req("FR-18", "NI-13.4")
def test_search_fills_the_first_window_when_catalog_filter_removes_most_of_the_first_page(client, monkeypatch):
    http, _ = client
    fetched = []

    def upstream(query, page):
        fetched.append(page)
        start, stop = (0, 175) if page == 1 else (175, 205)
        return {
            "data": [{"oracle_id": str(i), "name": f"Card {i:03}", "type_line": "Instant"}
                     for i in range(start, stop)],
            "total_cards": 205, "has_more": page == 1,
        }

    class Catalog:
        def payloads_for(self, ids, fields):
            return {card_id: {} for card_id in ids if int(card_id) < 3 or int(card_id) >= 175}

    monkeypatch.setattr(scryfall, "search_cards", upstream)
    app.dependency_overrides[get_card_catalog] = Catalog
    expected = [str(i) for i in [*range(3), *range(175, 205)]]
    for page, portion in [(1, expected[:8]), (2, expected[8:32]), (3, expected[32:])]:
        response = http.get("/api/cards/search", params={"q": "t:instant", "page": page})
        assert response.status_code == 200
        data = response.json()
        assert [hit["id"] for hit in data["cards"]] == portion
        assert data["total"] == len(expected)
        assert data["more"] == (page < 3)
    assert fetched == [1, 2]


@pytest.mark.parametrize("upstream_status, api_status, expected", [
    pytest.param(400, 400, "Užklausa neteisinga. Patikrinkite sintaksę.",
                 marks=[pytest.mark.ta("TA-034"), pytest.mark.req("FR-18", "MSG-39")]),
    pytest.param(404, 200, {"cards": [], "total": 0, "more": False, "total_is_estimate": False},
                 marks=[pytest.mark.ta("TA-033"), pytest.mark.req("FR-18", "MSG-25")]),
    pytest.param(503, 503, "Kortų paieška laikinai neveikia. Bandykite vėliau.",
                 marks=[pytest.mark.ta("TA-035"), pytest.mark.req("NI-13.6")]),
])
def test_search_distinguishes_invalid_empty_and_unavailable(client, monkeypatch, upstream_status, api_status, expected):
    http, _ = client

    def upstream(url, *, params, headers, timeout):
        assert params["order"] == "name"
        assert headers["User-Agent"] and headers["Accept"] == "application/json"
        return httpx.Response(upstream_status, request=httpx.Request("GET", url))

    monkeypatch.setattr(scryfall.httpx, "get", upstream)
    response = http.get("/api/cards/search", params={"q": "x"})
    assert response.status_code == api_status
    assert (response.json() if api_status == 200 else response.json()["detail"]) == expected


@pytest.mark.ta("TA-029", "TA-231")
@pytest.mark.req("NI-13.3", "NI-13.6", "MSG-40")
def test_search_limit_is_per_ip_and_max_length_is_950(client, monkeypatch):
    http, _ = client
    now = [0]
    monkeypatch.setattr(syntax_search, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(scryfall, "search_cards", lambda *_: {})
    params = {"q": "a" * 950}
    headers = {"X-Workshop-Client-IP": "192.0.2.1"}
    for _ in range(30):
        assert http.get("/api/cards/search", params=params, headers=headers).status_code == 200
    blocked = http.get("/api/cards/search", params=params, headers=headers)
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Per daug paieškų. Palaukite minutę."
    assert http.get("/api/cards/search", params=params, headers={"X-Workshop-Client-IP": "192.0.2.2"}).status_code == 200
    now[0] = 60
    assert http.get("/api/cards/search", params=params, headers=headers).status_code == 200
    assert http.get("/api/cards/search", params={"q": "a" * 951}, headers=headers).status_code == 422


@pytest.mark.ta("TA-051")
@pytest.mark.req("NI-11.2", "FR-21")
def test_card_details_return_creature_fields(client):
    http, _ = client
    oracle_id = "00000000-0000-0000-0000-000000000001"
    image = "https://cards.scryfall.io/normal/test.jpg"
    payload = {
        "name": "Grizzly Bears", "type_line": "Creature — Bear", "mana_cost": "{1}{G}",
        "oracle_text": "", "image_url": image, "artist": "D. Alexander Gregory",
        "power": "2", "toughness": "2",
    }

    class Catalog:
        def payloads_for(self, ids, fields):
            return {oracle_id: {field: payload[field] for field in fields if field in payload}} if oracle_id in ids else {}

    app.dependency_overrides[get_card_catalog] = Catalog
    result = http.get(f"/api/cards/{oracle_id}")
    assert result.status_code == 200
    assert result.json() == {
        "id": oracle_id, "name": "Grizzly Bears", "type": "Creature — Bear", "mana_cost": "{1}{G}",
        "text": "", "image": image, "artist": "D. Alexander Gregory", "power": "2", "toughness": "2", "faces": [],
    }


def test_search_uses_grid_for_results_and_display_for_card_faces(client, monkeypatch):
    http, _ = client
    front = {
        "name": "Front",
        "image_uris": {"grid": "front-grid.webp", "display": "front-display.webp", "normal": "front.jpg"},
    }
    back = {"name": "Back", "image_uris": {"display": "back-display.webp"}}
    old_card = {
        "oracle_id": "old", "name": "Old card", "type_line": "Instant",
        "image_uris": {"normal": "old.jpg", "large": "old-large.jpg"},
    }
    double_faced = {
        "oracle_id": "double", "name": "Front // Back", "type_line": "Creature // Creature",
        "card_faces": [front, back],
    }

    class Catalog:
        def payloads_for(self, ids, fields):
            return {card_id: {} for card_id in ids}

    monkeypatch.setattr(scryfall, "search_cards", lambda *_: {"data": [double_faced, old_card]})
    app.dependency_overrides[get_card_catalog] = Catalog

    result = http.get("/api/cards/search", params={"q": "card"})
    assert result.status_code == 200
    double_hit, old_hit = result.json()["cards"]
    assert double_hit["image"] == "front-grid.webp"
    assert [face["image"] for face in double_hit["info"]["faces"]] == ["front-display.webp", "back-display.webp"]
    assert old_hit["image"] == "old.jpg"
    assert old_hit["info"]["image"] == "old-large.jpg"

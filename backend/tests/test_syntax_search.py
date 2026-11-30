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


def test_search_filters_all_pages_before_counting_and_caches_for_a_day(client, monkeypatch):
    http, _ = client
    now = [0]
    monkeypatch.setattr(syntax_search, "time", SimpleNamespace(monotonic=lambda: now[0]))

    def card(index):
        return {"oracle_id": str(index), "name": f"Card {index:02}", "type_line": "Instant"}

    calls = []

    def upstream(query, page):
        calls.append((query, page))
        if page == 1:
            return {"data": [card(i) for i in range(20)], "has_more": True}
        return {"data": [card(i) for i in range(20, 42)], "has_more": False}

    class Catalog:
        def payloads_for(self, ids, fields):
            return {card_id: {} for card_id in ids if int(card_id) % 7 != 0}

    monkeypatch.setattr(scryfall, "search_cards", upstream)
    app.dependency_overrides[get_card_catalog] = Catalog
    expected = [str(i) for i in range(42) if i % 7]
    for page, portion in [(1, expected[:8]), (2, expected[8:32]), (3, expected[32:])]:
        response = http.get("/api/cards/search", params={"q": "t:instant OR fire", "page": page})
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == len(expected)
        assert data["more"] == (page < 3)
        assert [hit["id"] for hit in data["cards"]] == portion
    query = "(t:instant OR fire) game:paper -is:funny"
    assert calls == [(query, 1), (query, 2)]
    now[0] = 86_399
    assert http.get("/api/cards/search", params={"q": "t:instant OR fire"}).status_code == 200
    assert len(calls) == 2
    now[0] = 86_400
    assert http.get("/api/cards/search", params={"q": "t:instant OR fire"}).status_code == 200
    assert calls == [(query, 1), (query, 2)] * 2


@pytest.mark.parametrize("upstream_status, api_status, expected", [
    (400, 400, "Užklausa neteisinga. Patikrinkite sintaksę."),
    (404, 200, {"cards": [], "total": 0, "more": False}),
    (503, 503, "Kortų paieška laikinai neveikia. Bandykite vėliau."),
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

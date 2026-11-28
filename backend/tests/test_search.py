from uuid import UUID

import httpx
import pytest

from app import search
from app.card_catalog import CardCatalogUnavailable, get_card_catalog
from app.main import app


def card_id(number: int) -> str:
    return str(UUID(int=number))


def scryfall_card(number: int) -> dict:
    return {
        "oracle_id": card_id(number), "name": f"Card {number}", "type_line": "Creature",
        "image_uris": {"small": f"https://example.com/{number}.jpg"},
    }


class FakeCatalog:
    def __init__(self, known: set[str] | None = None, fail: bool = False):
        self.known = known or set()
        self.fail = fail

    def payloads_for(self, oracle_ids, fields):
        if self.fail:
            raise CardCatalogUnavailable
        return {oracle_id: {"name": "x"} for oracle_id in oracle_ids if oracle_id in self.known}


@pytest.fixture
def scryfall(monkeypatch):
    search.cache.clear()
    calls = []
    reply = {"status": 200, "json": {"data": [], "total_cards": 0, "has_more": False}}

    def fake_get(url, params, **kwargs):
        calls.append(params)
        return httpx.Response(reply["status"], json=reply["json"], request=httpx.Request("GET", url))

    monkeypatch.setattr(search.httpx, "get", fake_get)
    monkeypatch.setattr(search, "last_request", 0.0)
    yield calls, reply
    search.cache.clear()


def use_catalog(catalog: FakeCatalog):
    app.dependency_overrides[get_card_catalog] = lambda: catalog


def test_query_hides_un_and_digital_only_cards():
    assert search.scryfall_query("t:instant c:u") == "(t:instant c:u) game:paper -is:funny"
    # Brackets keep the filter on both sides of an "or".
    assert search.scryfall_query("bolt or shock") == "(bolt or shock) game:paper -is:funny"


def test_search_sends_filter_to_scryfall(client, scryfall):
    http, _ = client
    calls, _ = scryfall
    use_catalog(FakeCatalog())
    assert http.get("/api/cards/search", params={"q": "sol ring", "page": 2}).status_code == 200
    assert calls == [{"q": "(sol ring) game:paper -is:funny", "page": 2}]


def test_cards_missing_from_catalog_are_skipped(client, scryfall):
    http, _ = client
    _, reply = scryfall
    reply["json"] = {
        "data": [scryfall_card(1), scryfall_card(2), {"name": "No oracle", "type_line": "Card"}, scryfall_card(3)],
        "total_cards": 30, "has_more": True,
    }
    use_catalog(FakeCatalog({card_id(1), card_id(3)}))
    result = http.get("/api/cards/search", params={"q": "card"}).json()
    assert [card["id"] for card in result["cards"]] == [card_id(1), card_id(3)]
    assert result["total"] == 29
    assert result["more"] is True
    assert result["cards"][0]["image"] == "https://example.com/1.jpg"


def test_no_results_returns_empty_list(client, scryfall):
    http, _ = client
    _, reply = scryfall
    reply["status"], reply["json"] = 404, {"object": "error"}
    use_catalog(FakeCatalog())
    assert http.get("/api/cards/search", params={"q": "zzzz"}).json() == {"cards": [], "total": 0, "more": False}


def test_unavailable_catalog_reports_temporary_error(client, scryfall):
    http, _ = client
    _, reply = scryfall
    reply["json"] = {"data": [scryfall_card(1)], "total_cards": 1, "has_more": False}
    use_catalog(FakeCatalog(fail=True))
    response = http.get("/api/cards/search", params={"q": "card"})
    assert response.status_code == 503


def test_results_are_cached(client, scryfall):
    http, _ = client
    calls, reply = scryfall
    reply["json"] = {"data": [scryfall_card(1)], "total_cards": 1, "has_more": False}
    use_catalog(FakeCatalog({card_id(1)}))
    for _ in range(2):
        assert http.get("/api/cards/search", params={"q": "card"}).json()["total"] == 1
    assert len(calls) == 1

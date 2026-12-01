"""„Scryfall“ klientas (NFR-17) ir kortų paveikslėliai (NFR-20)."""

import httpx
import pytest

from app.data import scryfall


def response(url: str, status: int = 200, json=None) -> httpx.Response:
    return httpx.Response(status, json=json if json is not None else {}, request=httpx.Request("GET", url))


@pytest.mark.ta("TA-027")
@pytest.mark.req("NFR-17", "NI-13.7")
def test_requests_send_user_agent_and_accept(monkeypatch):
    seen = []

    def get(url, **kwargs):
        seen.append((url, kwargs["headers"]))
        return response(url, json={"data": []})

    monkeypatch.setattr(scryfall.httpx, "get", get)
    monkeypatch.setattr(scryfall.time, "sleep", lambda seconds: None)
    assert scryfall.search_cards("t:instant", 1) == {"data": []}
    url, headers = seen[0]
    assert url == "https://api.scryfall.com/cards/search"
    assert headers["User-Agent"].startswith("UrzasWorkshop/") and headers["Accept"] == "application/json"
    with scryfall.bulk_client() as client:
        assert client.headers["User-Agent"] == scryfall.HEADERS["User-Agent"]
        assert client.headers["Accept"] == "application/json"


@pytest.mark.ta("TA-033", "TA-034")
@pytest.mark.req("FR-18")
@pytest.mark.parametrize("status", [400, 404])
def test_search_distinguishes_invalid_query_from_no_results(monkeypatch, status):
    monkeypatch.setattr(scryfall.httpx, "get", lambda url, **kwargs: response(url, status))
    monkeypatch.setattr(scryfall.time, "sleep", lambda seconds: None)
    if status == 400:
        with pytest.raises(scryfall.InvalidSearch):
            scryfall.search_cards("t:nonsense", 1)
    else:
        assert scryfall.search_cards("no-such-card", 1) == {}


@pytest.mark.ta("TA-031")
@pytest.mark.req("NFR-17", "NI-13.7")
def test_at_most_ten_requests_per_second(monkeypatch):
    clock, sent = [100.0], []

    def sleep(seconds):
        clock[0] += seconds

    def get(url, **kwargs):
        sent.append(clock[0])
        return response(url)

    monkeypatch.setattr(scryfall, "_last_request", 0.0)
    monkeypatch.setattr(scryfall.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(scryfall.time, "sleep", sleep)
    monkeypatch.setattr(scryfall.httpx, "get", get)
    for _ in range(25):
        scryfall.search_cards("bolt", 1)
    gaps = [later - earlier for earlier, later in zip(sent, sent[1:], strict=False)]
    assert len(sent) == 25 and min(gaps) >= 0.1


@pytest.mark.ta("TA-053")
@pytest.mark.req("NFR-20", "NI-23.6", "NI-11.6")
def test_server_has_no_image_endpoint():
    from app.main import app

    paths = [getattr(route, "path", "") for route in app.routes]
    assert paths and not [p for p in paths if "image" in p.lower() or "img" in p.lower()]

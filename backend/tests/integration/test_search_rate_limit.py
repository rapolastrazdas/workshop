"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-05 Paieška pagal pavadinimą ir „Scryfall“ sintaksę.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


import pytest

from app.data import scryfall, vector
from app.domain import semantic_search, syntax_search, vectorizer
from app.domain.card_catalog import get_card_catalog
from app.main import app
from qdrant_fake import FakeQdrant


class Encoder:
    version, threshold = "m1", 0.6

    def encode_query(self, text):
        return [1.0]


class Catalog:
    def payloads_for(self, ids, fields):
        return {}

    def find_by_names(self, keys):
        return {}


@pytest.mark.ta("TA-037")
@pytest.mark.req("NFR-68", "MSG-40")
def test_all_search_modes_share_one_limit(client, monkeypatch):
    http, _ = client
    monkeypatch.setattr(syntax_search, "RATE_LIMIT", 30)        # SEARCH_REQUESTS_PER_MINUTE
    monkeypatch.setattr(scryfall, "search_cards", lambda query, page: {"data": [], "has_more": False})
    qdrant = FakeQdrant()
    qdrant.add("card_states", {"model_version": Encoder.version, "threshold": Encoder.threshold}, [])
    monkeypatch.setattr(vector, "connect", lambda *args, **kwargs: qdrant.client())
    monkeypatch.setenv("MODEL_VERSION", Encoder.version)
    monkeypatch.setattr(vectorizer, "get_encoder", lambda version: Encoder())
    app.dependency_overrides[get_card_catalog] = Catalog
    modes = ("syntax", "natural", "similar")
    for state in (syntax_search.cache, syntax_search.recent_searches, semantic_search.cache):
        state.clear()
    try:
        for index in range(30):
            mode = modes[index % len(modes)]
            response = http.get("/api/cards/search", params={"mode": mode, "q": f"query {index}"})
            assert response.status_code == 200
        for mode in modes:
            limited = http.get("/api/cards/search", params={"mode": mode, "q": "one more"})
            assert limited.status_code == 429
            assert limited.json()["detail"] == "Per daug paieškų. Palaukite minutę."
    finally:
        for state in (syntax_search.cache, syntax_search.recent_searches, semantic_search.cache):
            state.clear()

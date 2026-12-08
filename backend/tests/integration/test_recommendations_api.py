"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas; TS-18 Kortų šalinimo rekomendacijos; TS-19 Vietos naujai kortai radimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

import pytest

from app.domain.card_catalog import get_card_catalog
from app.main import app
from test_decks import COLORLESS, MULTI, RED, WHITE, Catalog
from test_synergy_api import X, Y, state_point, synergy_data


# TA-122 · TS-18 · I · neįgyvendinta
# Įvestis: Vientisa kaladė; kaladė be pagrindinių
# Laukiama: MSG-28; MSG-29
# @pytest.mark.ta("TA-122")
# @pytest.mark.req("FR-24", "MSG-28", "MSG-29")

# TA-123 · TS-18 · I + E · neįgyvendinta
# Įvestis: Spaudžiama „Išimti“, kortos kiekis 3
# Laukiama: Kiekis 2
# @pytest.mark.ta("TA-123")
# @pytest.mark.req("FR-27", "L-14")

# TA-125 · TS-19 · I · neįgyvendinta
# Įvestis: Spaudžiama „Pakeisti“
# Laukiama: Viena svarstomos kortos kopija – į pagrindines, viena kandidato – į svarstomas;
#   pagrindinių skaičius nepakito; viena transakcija
# @pytest.mark.ta("TA-125")
# @pytest.mark.req("FR-25", "FR-27")

# TA-126 · TS-19 · I · neįgyvendinta
# Įvestis: Kaladėje tik žemės; kaladė be pagrindinių
# Laukiama: MSG-30; MSG-29
# @pytest.mark.ta("TA-126")
# @pytest.mark.req("FR-25", "MSG-29", "MSG-30")


@pytest.mark.ta("TA-115", "TA-116", "TA-117", "TA-144")
@pytest.mark.req("FR-23", "FR-26", "FR-27", "MSG-27", "MSG-29", "NFR-06", "NFR-75")
def test_addition_recommendations_explain_both_directions_and_refresh_after_add(synergy_data):
    http, headers, other, (deck_id, empty), qdrant = synergy_data

    class AdditionCatalog(Catalog):
        def payloads_for(self, ids, fields):
            payloads = super().payloads_for(ids, fields)
            if COLORLESS in payloads:
                payloads[COLORLESS].update(name="Clue generator", type_line="Artifact")
            return payloads

    app.dependency_overrides[get_card_catalog] = AdditionCatalog
    points = qdrant.points("card_states")
    wrong_color = state_point(9, RED, 2, "creates", X)
    wrong_color["payload"]["colors"] = ["R"]
    for row in [state_point(7, COLORLESS, 1, "creates", X),
                state_point(8, COLORLESS, 2, "requires", Y),
                wrong_color]:
        points[row["id"]] = row

    url = f"/api/decks/{deck_id}"
    suffix = "/recommendations/additions"
    assert http.get(url + suffix, headers=other).status_code == 404
    assert http.get(f"/api/decks/{empty}" + suffix, headers=headers).json() == {
        "analyzable": False, "recommendations": [], "message": "Kaladės analizei reikia bent vienos pagrindinės kortos."}
    before = http.get(url, headers=headers).json()
    response = http.get(url + suffix, headers=headers)
    assert response.status_code == 200
    deck_states = qdrant.scrolls[0]
    assert deck_states["with_vector"] is True
    assert deck_states["filter"]["must"] == [{"key": "card_id", "match": {"any": sorted([WHITE, MULTI])}}]
    assert qdrant.queries
    for query in qdrant.queries:
        exclusions = {row["key"]: set(row["match"]["any"]) for row in query["filter"]["must_not"]}
        assert exclusions == {"card_id": {WHITE, MULTI}, "colors": {"G", "R"}}
    candidates = response.json()["recommendations"]
    assert [candidate["card"]["oracle_id"] for candidate in candidates] == [COLORLESS]
    assert candidates[0]["enables"] == ["Multicolor card"]
    assert candidates[0]["enabled_by"] == ["Multicolor card"]
    assert http.get(url, headers=headers).json() == before

    added = http.post(url + "/cards", headers=headers,
                      json={"oracle_id": COLORLESS, "list_name": "main", "action": "add"})
    assert added.status_code == 200
    saved = http.get(url, headers=headers).json()
    assert saved["card_count"] == before["card_count"] + 1
    assert http.get(url + suffix, headers=headers).json() == {
        "analyzable": True, "recommendations": [], "message": "Šiuo metu tinkamų kortų pasiūlyti nepavyko."}

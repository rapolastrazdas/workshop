"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-05 Paieška pagal pavadinimą ir „Scryfall“ sintaksę.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-037 · TS-05 · I · planuojamas
# Įvestis: 31 paieška per minutę iš vieno IP visais režimais kartu
# Laukiama: 31-a gauna 429 ir MSG-40; riba imama iš konfigūracijos
# @pytest.mark.ta("TA-037")
# @pytest.mark.req("NFR-85", "MSG-40")

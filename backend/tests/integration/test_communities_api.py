"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-20 Kaladės išgryninimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-134 · TS-20 · I + E · neįgyvendinta
# Įvestis: Vienas potinklis; nė vieno; kaladė be pagrindinių
# Laukiama: MSG-31 ir potinklį galima pasirinkti; MSG-41; MSG-29
# @pytest.mark.ta("TA-134")
# @pytest.mark.req("FR-28", "MSG-29", "MSG-31", "MSG-41")

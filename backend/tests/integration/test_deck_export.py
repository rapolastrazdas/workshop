"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-14 Kaladės eksportas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-098 · TS-14 · V + I · neįgyvendinta
# Įvestis: Atsitiktinės kaladės (hypothesis) eksportuojamos ir importuojamos į naują kaladę
# Laukiama: Gaunama tokia pati kaladė
# @pytest.mark.ta("TA-098")
# @pytest.mark.req("FR-17", "FR-08")

"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-01 Registracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-009 · TS-01 · I · planuojamas
# Įvestis: Lentelių schemos patikra
# Laukiama: Naudotojo duomenys – tik el. paštas ir maišos reikšmė; jokioje lentelėje nėra IP adreso
#   stulpelio
# @pytest.mark.ta("TA-009")
# @pytest.mark.req("NFR-59")

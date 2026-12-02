"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-13 Kaladės kortų sąrašo redagavimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-083 · TS-13 · I + E · planuojamas
# Įvestis: Kaladė su kortomis, kurių manos vertė 0–7, žemėmis ir svarstomomis
# Laukiama: Grupės 0, 1, 2, 3, 4, 5, 6+ ir „Žemės“ su kortų skaičiumi; svarstomos atskirai ir
#   neįskaičiuotos į kortų skaičių
# @pytest.mark.ta("TA-083")
# @pytest.mark.req("FR-12", "NFR-27", "UI-01")

# TA-084 · TS-13 · I + E · planuojamas
# Įvestis: Kito naudotojo kaladės ir neegzistuojančios kaladės ID
# Laukiama: Abiem atvejais tas pats atsakymas ir MSG-13
# @pytest.mark.ta("TA-084")
# @pytest.mark.req("FR-12", "NFR-63", "MSG-13")

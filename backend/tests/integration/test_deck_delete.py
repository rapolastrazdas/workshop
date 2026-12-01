"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-15 Kaladės ištrynimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-101 · TS-15 · I + E · planuojamas
# Įvestis: Patvirtinama
# Laukiama: Kaladė ir jos sudėtis pašalintos; atidaromas L-04 su MSG-24
# @pytest.mark.ta("TA-101")
# @pytest.mark.req("FR-11", "NFR-05", "MSG-24")

# TA-102 · TS-15 · I · planuojamas
# Įvestis: Kito naudotojo ir neegzistuojanti kaladė
# Laukiama: MSG-13, niekas neištrinta
# @pytest.mark.ta("TA-102")
# @pytest.mark.req("FR-11", "MSG-13")

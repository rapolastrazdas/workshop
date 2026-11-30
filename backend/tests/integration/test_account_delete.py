"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-04 Paskyros šalinimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-022 · TS-04 · I + E · planuojamas
# Įvestis: Neteisingas slaptažodis
# Laukiama: MSG-09 po lauku; DB nieko nepašalinta
# @pytest.mark.ta("TA-022")
# @pytest.mark.req("FR-05", "MSG-09")

# TA-023 · TS-04 · I + E · planuojamas
# Įvestis: Teisingas slaptažodis; naudotojas turi 2 kalades su kortomis
# Laukiama: Pašalinamas naudotojas, jo kaladės ir kaladžių sudėtis (įrašų skaičius 0); atidaromas
#   L-01 su MSG-11
# @pytest.mark.ta("TA-023")
# @pytest.mark.req("FR-05", "NFR-05", "NFR-91", "MSG-11")

# TA-024 · TS-04 · I · planuojamas
# Įvestis: Šalinimas be žetono
# Laukiama: 401, nieko nepašalinta
# @pytest.mark.ta("TA-024")
# @pytest.mark.req("NFR-81")

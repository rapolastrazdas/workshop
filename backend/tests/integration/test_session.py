"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-02 Prisijungimas; TS-03 Atsijungimas ir sesijos pabaiga; TS-04 Paskyros šalinimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-015 · TS-02 · I · planuojamas
# Įvestis: Žetonas po 7 d. − 1 min ir po 7 d. + 1 min
# Laukiama: Pirmu atveju galioja, antru – 401
# @pytest.mark.ta("TA-015")
# @pytest.mark.req("FR-02", "NFR-78")

# TA-018 · TS-03 · I + E · planuojamas
# Įvestis: Žetonas pasibaigęs, naudotojas prideda kortą
# Laukiama: Serveris grąžina 401, žetonas pašalinamas, nukreipiama į L-03, rodomas MSG-07
# @pytest.mark.ta("TA-018")
# @pytest.mark.req("FR-04", "MSG-07")

# TA-019 · TS-03 · I · planuojamas
# Įvestis: Žetonas su pakeistu parašu
# Laukiama: 401
# @pytest.mark.ta("TA-019")
# @pytest.mark.req("NFR-78")

# TA-025 · TS-04 · I · planuojamas
# Įvestis: Paskyra pašalinta viename įrenginyje, kitame naudojamas senas žetonas
# Laukiama: 401
# @pytest.mark.ta("TA-025")
# @pytest.mark.req("NFR-78")

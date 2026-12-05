"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-06 Semantinė paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-039 · TS-06 · I · neįgyvendinta
# Įvestis: Užklausa „draw a card when a creature dies“
# Laukiama: Koduotuvas iškviečiamas lygiai vieną kartą (tik užklausai), kortų vektoriai
#   neperskaičiuojami
# @pytest.mark.ta("TA-039")
# @pytest.mark.req("FR-19", "NFR-39")

# TA-042 · TS-06 · I + E · neįgyvendinta
# Įvestis: Rezultato elementas
# Laukiama: Rodomas artimiausios būsenos gebėjimo originalus tekstas
# @pytest.mark.ta("TA-042")
# @pytest.mark.req("FR-19", "L-01")

# TA-043 · TS-06 · I + V · neįgyvendinta
# Įvestis: 200 ir 201 simbolio užklausa
# Laukiama: 200 priimama, 201 – atmetama
# @pytest.mark.ta("TA-043")
# @pytest.mark.req("FR-19", "UI-06")

# TA-045 · TS-06 · I · neįgyvendinta
# Įvestis: Užklausa be rezultatų
# Laukiama: MSG-25
# @pytest.mark.ta("TA-045")
# @pytest.mark.req("FR-19", "MSG-25")

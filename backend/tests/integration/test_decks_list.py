"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-09 Kaladžių sąrašas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-058 · TS-09 · I + E · planuojamas
# Įvestis: Naudotojas su 3 kaladėmis (viena su svarstomomis kitų spalvų kortomis)
# Laukiama: Kaladžių skaičius 3; kiekvienoje kortelėje pavadinimas, spalvos (tik pagal pagrindines
#   kortas, manos simboliais), pagrindinių kortų skaičius
# @pytest.mark.ta("TA-058")
# @pytest.mark.req("FR-06", "NFR-26")

# TA-060 · TS-09 · I · planuojamas
# Įvestis: Du naudotojai su kaladėmis
# Laukiama: Kiekvienas mato tik savo kalades
# @pytest.mark.ta("TA-060")
# @pytest.mark.req("FR-06", "NFR-63")

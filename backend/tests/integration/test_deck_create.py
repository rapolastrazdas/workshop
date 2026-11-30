"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-10 Kaladės sukūrimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-063 · TS-10 · I · planuojamas
# Įvestis: Tuščias pavadinimas; du kartus tas pats pavadinimas
# Laukiama: Kaladė „Nauja kaladė“; vienodi pavadinimai leidžiami
# @pytest.mark.ta("TA-063")
# @pytest.mark.req("FR-07")

# TA-064 · TS-10 · I + E · planuojamas
# Įvestis: 100 ir 101 simbolio pavadinimas
# Laukiama: 100 priimama; 101 – MSG-14
# @pytest.mark.ta("TA-064")
# @pytest.mark.req("FR-07", "MSG-14")

# TA-067 · TS-10 · I · planuojamas
# Įvestis: Sąrašas, kuriame neatpažinta nė viena eilutė
# Laukiama: Kaladė sukuriama tuščia
# @pytest.mark.ta("TA-067")
# @pytest.mark.req("FR-07", "FR-09")

"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas; TS-18 Kortų šalinimo rekomendacijos; TS-19 Vietos naujai kortai radimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-116 · TS-17 · I · neįgyvendinta
# Įvestis: Kaladė be pagrindinių kortų; kaladė, kuriai nieko nerasta
# Laukiama: MSG-29; MSG-27
# @pytest.mark.ta("TA-116")
# @pytest.mark.req("FR-23", "MSG-27", "MSG-29")

# TA-117 · TS-17 · I + E · neįgyvendinta
# Įvestis: Gautos rekomendacijos, nieko nepaspaudžiama; po to spaudžiama „Pridėti“
# Laukiama: Kaladė nepakito (palyginamas `GET` prieš ir po); paspaudus pridėta 1 kopija, išsaugota,
#   likusios rekomendacijos perskaičiuotos; atmetimo mygtuko nėra
# @pytest.mark.ta("TA-117")
# @pytest.mark.req("FR-27", "NFR-92")

# TA-122 · TS-18 · I · neįgyvendinta
# Įvestis: Vientisa kaladė; kaladė be pagrindinių
# Laukiama: MSG-28; MSG-29
# @pytest.mark.ta("TA-122")
# @pytest.mark.req("FR-24", "MSG-28", "MSG-29")

# TA-123 · TS-18 · I + E · neįgyvendinta
# Įvestis: Spaudžiama „Išimti“, kortos kiekis 3
# Laukiama: Kiekis 2
# @pytest.mark.ta("TA-123")
# @pytest.mark.req("FR-27", "L-14")

# TA-125 · TS-19 · I · neįgyvendinta
# Įvestis: Spaudžiama „Pakeisti“
# Laukiama: Viena svarstomos kortos kopija – į pagrindines, viena kandidato – į svarstomas;
#   pagrindinių skaičius nepakito; viena transakcija
# @pytest.mark.ta("TA-125")
# @pytest.mark.req("FR-25", "FR-27")

# TA-126 · TS-19 · I · neįgyvendinta
# Įvestis: Kaladėje tik žemės; kaladė be pagrindinių
# Laukiama: MSG-30; MSG-29
# @pytest.mark.ta("TA-126")
# @pytest.mark.req("FR-25", "MSG-29", "MSG-30")

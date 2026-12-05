"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-13 Kaladės kortų sąrašo redagavimas; TS-16 Kortų sąveikų paaiškinimas; TS-19 Vietos naujai kortai radimas; TS-21 Sinergijų grafo sudarymas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-093 · TS-13 · I + E · neįgyvendinta
# Įvestis: Kaladė su žinomu sinergijų grafu
# Laukiama: Eilutėse ryšių skaičiai sveikaisiais skaičiais su ↙ ir ↗; manos ir savęs ryšiai
#   neįskaičiuoti; atsietai kortai 0 ir 0
# @pytest.mark.ta("TA-093")
# @pytest.mark.req("FR-12", "FR-29", "NFR-25")

# TA-110 · TS-16 · I · neįgyvendinta
# Įvestis: Atidaroma svarstoma arba paieškos korta redaktoriuje
# Laukiama: `/synergy/cards/{id}` grąžina ryšius; kaladė ir atmintyje laikomas grafas nepakinta
# @pytest.mark.ta("TA-110")
# @pytest.mark.req("FR-21", "FR-22", "NFR-41")

# TA-127 · TS-19 · I · neįgyvendinta
# Įvestis: Paieška atlikta
# Laukiama: Atmintyje laikomas kaladės grafas nepakito
# @pytest.mark.ta("TA-127")
# @pytest.mark.req("NFR-41")

# TA-143 · TS-21 · I · neįgyvendinta
# Įvestis: Du `GET /synergy` iš eilės; po to kortos pridėjimas ir `GET`
# Laukiama: Antras kartas grafo nesudaro iš naujo (skaitiklis); po pakeitimo – sudaro
# @pytest.mark.ta("TA-143")
# @pytest.mark.req("NFR-41")

# TA-144 · TS-21 · I · neįgyvendinta
# Įvestis: Grafo sudarymas
# Laukiama: Vektoriai gaunami iš „Qdrant“ pagal kaladės kortų ID; artimiausių kaimynų paieška
#   filtruoja pagal spalvas
# @pytest.mark.ta("TA-144")
# @pytest.mark.req("NFR-06", "FR-23")

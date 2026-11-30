"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-20 Kaladės išgryninimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-129 · TS-20 · V · neįgyvendinta
# Įvestis: Kryptinis grafas su manos ir savęs ryšiais
# Laukiama: Paverčiamas nekryptiniu be manos ir savęs briaunų; k imamas iš konfigūracijos
#   (numatytasis 3)
# @pytest.mark.ta("TA-129")
# @pytest.mark.req("FR-28", "NFR-33", "NFR-71")

# TA-130 · TS-20 · V · neįgyvendinta
# Įvestis: Grafas su 7 potinkliais
# Laukiama: Grąžinami 5 didžiausi; kiekvienam – 5 kortos su daugiausia vidinių ryšių
# @pytest.mark.ta("TA-130")
# @pytest.mark.req("FR-28")

# TA-131 · TS-20 · V · neįgyvendinta
# Įvestis: Du persidengiantys potinkliai, pasirenkamas vienas
# Laukiama: Bendra korta nesiūloma šalinti
# @pytest.mark.ta("TA-131")
# @pytest.mark.req("FR-28")

# TA-132 · TS-20 · V · neįgyvendinta
# Įvestis: Pasirinktas potinklis
# Laukiama: Siūlomos jam nepriklausančios kortos be žemių, su pagrindimu „Priklauso potinkliui {N}.“
#   / „Priklauso potinkliams {N, M}.“ / „Nepriklauso jokiam sinergijų potinkliui.“; savarankiškos –
#   gale
# @pytest.mark.ta("TA-132")
# @pytest.mark.req("FR-28")

# TA-133 · TS-20 · V · neįgyvendinta
# Įvestis: Korta, nepriklausanti jokiai 3 klikai
# Laukiama: Siūloma išimti su pagrindimu „Nepriklauso jokiam sinergijų potinkliui.“
# @pytest.mark.ta("TA-133")
# @pytest.mark.req("NFR-38")

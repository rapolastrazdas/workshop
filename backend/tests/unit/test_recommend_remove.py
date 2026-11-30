"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-18 Kortų šalinimo rekomendacijos.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-119 · TS-18 · V · neįgyvendinta
# Įvestis: Kaladė su atsieta, nenaudinga, mažai ryšių turinčia ir savarankiška kortomis
# Laukiama: Tvarka: atsieta, nenaudinga, mažiausiai ryšių; savarankiška – gale
# @pytest.mark.ta("TA-119")
# @pytest.mark.req("FR-24")

# TA-120 · TS-18 · V · neįgyvendinta
# Įvestis: Kaladė, kurioje žemė neturi ryšių
# Laukiama: Žemė nesiūloma
# @pytest.mark.ta("TA-120")
# @pytest.mark.req("FR-24")

# TA-121 · TS-18 · V · neįgyvendinta
# Įvestis: 15 kandidatų
# Laukiama: Grąžinama 10, kiekvienas su tiksliu pagrindimo tekstu iš FR-24
# @pytest.mark.ta("TA-121")
# @pytest.mark.req("FR-24", "FR-26")

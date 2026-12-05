"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-06 Semantinė paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-040 · TS-06 · V · neįgyvendinta
# Įvestis: Korta su 3 užklausą atitinkančiomis būsenomis; dvipusė korta
# Laukiama: Korta rezultatuose vieną kartą su didžiausiu panašumu; dvipusės kortos pusės sujungtos;
#   rikiuojama mažėjančiai
# @pytest.mark.ta("TA-040")
# @pytest.mark.req("FR-19")

# TA-041 · TS-06 · V · neįgyvendinta
# Įvestis: Būsenos, kurių panašumas žemiau ir virš slenksčio; slenkstis pakeičiamas konfigūracijoje
# Laukiama: Grąžinamos tik būsenos virš slenksčio; pakeitus slenkstį keičiasi rezultatų skaičius
# @pytest.mark.ta("TA-041")
# @pytest.mark.req("FR-19", "NFR-56")

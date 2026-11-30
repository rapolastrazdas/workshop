"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-07 Panašių kortų paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-046 · TS-07 · V · neįgyvendinta
# Įvestis: Korta su 2 būsenomis, fiktyvūs vektoriai
# Laukiama: Panašumas = geriausių atitikmenų vidurkis; lyginamos tik tos pačios rūšies būsenos
#   (reikalaujama ↔ reikalaujama)
# @pytest.mark.ta("TA-046")
# @pytest.mark.req("FR-20")

# TA-047 · TS-07 · V + I · neįgyvendinta
# Įvestis: Paieška pagal „Lightning Bolt“
# Laukiama: Pati korta į rezultatus neįtraukta; tik kortos virš slenksčio; rikiuojama mažėjančiai;
#   prie kiekvienos – panašiausio gebėjimo tekstas
# @pytest.mark.ta("TA-047")
# @pytest.mark.req("FR-20")

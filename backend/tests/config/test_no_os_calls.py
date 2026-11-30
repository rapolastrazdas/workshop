"""Konfigūracijos testai (K): tikrina repozitorijos failus.

Scenarijai: TS-26 Diegimas ir konfigūracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-189 · TS-26 · K · planuojamas
# Įvestis: `backend/app` kodo paieška
# Laukiama: Nėra `os.system`, `subprocess` ir platformai specifinių kvietimų
# @pytest.mark.ta("TA-189")
# @pytest.mark.req("NFR-02")

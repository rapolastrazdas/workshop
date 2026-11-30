"""Konfigūracijos testai (K): tikrina repozitorijos failus.

Scenarijai: TS-23 Bendrieji sąsajos reikalavimai; TS-26 Diegimas ir konfigūracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-173 · TS-23 · K · planuojamas
# Įvestis: `package.json` ir sukurti elementai
# Laukiama: Naudojama „Vuetify“ (priklausomybė ir `v-` komponentai)
# @pytest.mark.ta("TA-173")
# @pytest.mark.req("UI-19", "NFR-23")

# TA-190 · TS-26 · K · planuojamas
# Įvestis: Priklausomybių failai
# Laukiama: Serveris – Python + FastAPI; naudotojo sąsaja – TypeScript + Vue + Vuetify; yra
#   `sentence-transformers` ir `networkx`
# @pytest.mark.ta("TA-190")
# @pytest.mark.req("NFR-22", "NFR-23", "NFR-24")

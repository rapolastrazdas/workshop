"""Konfigūracijos testai (K): tikrina repozitorijos failus.

Scenarijai: TS-26 Diegimas ir konfigūracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-191 · TS-26 · K · planuojamas
# Įvestis: Kiekvienas NFR-56 parametras pakeičiamas aplinkos kintamuoju
# Laukiama: Pasikeičia elgsena (pvz., `MAIN_CARD_LIMIT=10` → 11-a korta atmetama)
# @pytest.mark.ta("TA-191")
# @pytest.mark.req("NFR-56", "NFR-43")

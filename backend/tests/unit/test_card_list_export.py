"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-14 Kaladės eksportas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-096 · TS-14 · V · neįgyvendinta
# Įvestis: Kaladė su įvairios manos vertės kortomis ir žemėmis
# Laukiama: Eilutės „kiekis pavadinimas“, tvarka pagal manos vertę, žemės gale
# @pytest.mark.ta("TA-096")
# @pytest.mark.req("FR-17", "NFR-11")

# TA-097 · TS-14 · V · neįgyvendinta
# Įvestis: Kaladė su svarstomomis ir be jų
# Laukiama: Svarstomos po tuščios eilutės ir antraštės „Svarstomos“; jei jų nėra – dalies nėra
# @pytest.mark.ta("TA-097")
# @pytest.mark.req("FR-17")

# TA-098 · TS-14 · V + I · neįgyvendinta
# Įvestis: Atsitiktinės kaladės (hypothesis) eksportuojamos ir importuojamos į naują kaladę
# Laukiama: Gaunama tokia pati kaladė
# @pytest.mark.ta("TA-098")
# @pytest.mark.req("FR-17", "FR-08")

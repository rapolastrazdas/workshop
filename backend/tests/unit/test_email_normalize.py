"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-01 Registracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-002 · TS-01 · V + I · planuojamas
# Įvestis: El. paštas „jonas“, „@test.lt“, „jonas@test“, 255 simbolių adresas
# Laukiama: MSG-02 po lauku, naudotojas nesukurtas
# @pytest.mark.ta("TA-002")
# @pytest.mark.req("FR-01", "MSG-02")

"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-11 Kortų sąrašo importas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-068 · TS-11 · V · planuojamas
# Įvestis: „4 Lightning Bolt“, „4x Lightning Bolt“, „Lightning Bolt“
# Laukiama: Kiekiai 4, 4, 1 (sudėjus – 9)
# @pytest.mark.ta("TA-068")
# @pytest.mark.req("FR-08")

# TA-069 · TS-11 · V + I · planuojamas
# Įvestis: „ashnods altar“, „ASHNOD'S ALTAR“, „Fable of the Mirror-Breaker“, „Fable of the Mirror-
#   Breaker // Reflection of Kiki“
# Laukiama: Visos atpažintos
# @pytest.mark.ta("TA-069")
# @pytest.mark.req("FR-08")

# TA-070 · TS-11 · V · planuojamas
# Įvestis: Tuščios eilutės; eilutė „Svarstomos“ ir „Maybeboard“
# Laukiama: Tuščios praleidžiamos; po antraštės – į svarstomas
# @pytest.mark.ta("TA-070")
# @pytest.mark.req("FR-08")

# TA-071 · TS-11 · V · planuojamas
# Įvestis: „0 Sol Ring“, „-2 Sol Ring“, „501 Island“, „Deck“, „Sideboard“, „abc“
# Laukiama: Visos neatpažintos; MSG-16 su N = 6
# @pytest.mark.ta("TA-071")
# @pytest.mark.req("FR-08", "MSG-16")

# TA-072 · TS-11 · V + I · planuojamas
# Įvestis: Ta pati korta 3 eilutėse; korta, jau esanti kaladėje (importas nustatymuose)
# Laukiama: Kiekiai sudedami
# @pytest.mark.ta("TA-072")
# @pytest.mark.req("FR-08", "FR-09")

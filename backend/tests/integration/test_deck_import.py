"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-11 Kortų sąrašo importas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-069 · TS-11 · V + I · planuojamas
# Įvestis: „ashnods altar“, „ASHNOD'S ALTAR“, „Fable of the Mirror-Breaker“, „Fable of the Mirror-
#   Breaker // Reflection of Kiki“
# Laukiama: Visos atpažintos
# @pytest.mark.ta("TA-069")
# @pytest.mark.req("FR-08")

# TA-072 · TS-11 · V + I · planuojamas
# Įvestis: Ta pati korta 3 eilutėse; korta, jau esanti kaladėje (importas nustatymuose)
# Laukiama: Kiekiai sudedami
# @pytest.mark.ta("TA-072")
# @pytest.mark.req("FR-08", "FR-09")

# TA-073 · TS-11 · I · planuojamas
# Įvestis: 1 000 ir 1 001 eilutės
# Laukiama: 1 000 priimama; 1 001 – MSG-15
# @pytest.mark.ta("TA-073")
# @pytest.mark.req("FR-08", "MSG-15")

# TA-074 · TS-11 · I · planuojamas
# Įvestis: Kaladėje 498 pagrindinės kortos, importuojama „4 Sol Ring“
# Laukiama: 2 į pagrindines, 2 į svarstomas (eilutė padalijama); MSG-17 su N = 2
# @pytest.mark.ta("TA-074")
# @pytest.mark.req("FR-09", "NFR-53", "MSG-17")

# TA-076 · TS-11 · I + E · planuojamas
# Įvestis: Sėkmingas importas
# Laukiama: MSG-18 su importuotų kortų skaičiumi
# @pytest.mark.ta("TA-076")
# @pytest.mark.req("FR-09", "MSG-18")

# TA-077 · TS-11 · I · planuojamas
# Įvestis: „Moxfield“ ir „Archidekt“ eksporto tekstai
# Laukiama: Atpažintos visos kortos
# @pytest.mark.ta("TA-077")
# @pytest.mark.req("NFR-66")

"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-13 Kaladės kortų sąrašo redagavimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-086 · TS-13 · I · planuojamas
# Įvestis: Pridedama nauja korta; ta pati dar kartą
# Laukiama: Kiekis 1, po to 2
# @pytest.mark.ta("TA-086")
# @pytest.mark.req("FR-13")

# TA-087 · TS-13 · I · planuojamas
# Įvestis: Kaladėje 500 pagrindinių; pridedama dar viena; į svarstomas pridedama 600 kortų
# Laukiama: Pagrindinė nepridėta, MSG-20; svarstomų 600 leidžiama
# @pytest.mark.ta("TA-087")
# @pytest.mark.req("FR-13", "NFR-53", "MSG-20")

# TA-088 · TS-13 · I · planuojamas
# Įvestis: „+“ ir „−“; „−“, kai kiekis 1; „+“, kai pagrindinių 500
# Laukiama: Kiekis keičiasi vienetu; esant 1 korta pašalinama; virš 500 – atmetama
# @pytest.mark.ta("TA-088")
# @pytest.mark.req("FR-14")

# TA-089 · TS-13 · I · planuojamas
# Įvestis: Perkėlimas į svarstomas; perkėlimas, kai korta jau yra kitame sąraše; perkėlimas į
#   pagrindines, kai jų 500
# Laukiama: Perkeliama su tuo pačiu kiekiu; kiekiai sudedami; MSG-20
# @pytest.mark.ta("TA-089")
# @pytest.mark.req("FR-15", "MSG-20")

# TA-092 · TS-13 · I · planuojamas
# Įvestis: Įrašymo metu įvyksta DB klaida (sukelta testu)
# Laukiama: DB nėra dalinio pakeitimo (transakcija atšaukta)
# @pytest.mark.ta("TA-092")
# @pytest.mark.req("NFR-39", "NFR-04")

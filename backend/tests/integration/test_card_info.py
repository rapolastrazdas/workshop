"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-08 Kortos informacija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-051 · TS-08 · I · planuojamas
# Įvestis: `GET /api/cards/{id}` būtybei
# Laukiama: Paveikslėlio nuoroda, pavadinimas, manos kaina, tipas, taisyklių tekstas, jėga ir
#   ištvermė, iliustratorius
# @pytest.mark.ta("TA-051")
# @pytest.mark.req("FR-21")

# TA-053 · TS-08 · I + E · planuojamas
# Įvestis: Atidarytas langas
# Laukiama: `img src` – „Scryfall“ paveikslėlių serverio adresas; serveryje nėra paveikslėlių
#   galinio taško; paveikslėlis neapkarpytas (`object-fit` ne `cover`)
# @pytest.mark.ta("TA-053")
# @pytest.mark.req("NFR-17", "NFR-20", "NFR-70", "NI-23.6")

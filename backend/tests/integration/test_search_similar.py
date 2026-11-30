"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-07 Panašių kortų paieška.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-047 · TS-07 · V + I · neįgyvendinta
# Įvestis: Paieška pagal „Lightning Bolt“
# Laukiama: Pati korta į rezultatus neįtraukta; tik kortos virš slenksčio; rikiuojama mažėjančiai;
#   prie kiekvienos – panašiausio gebėjimo tekstas
# @pytest.mark.ta("TA-047")
# @pytest.mark.req("FR-20")

# TA-048 · TS-07 · I · neįgyvendinta
# Įvestis: „ashnods altar“; neegzistuojantis pavadinimas; 150 ir 151 simbolio pavadinimas
# Laukiama: Randama „Ashnod's Altar“; neegzistuojančiam – MSG-25; 151 – atmetama
# @pytest.mark.ta("TA-048")
# @pytest.mark.req("FR-20", "MSG-25")

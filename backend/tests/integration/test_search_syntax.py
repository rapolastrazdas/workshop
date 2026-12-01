"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-05 Paieška pagal pavadinimą ir „Scryfall“ sintaksę.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-027 · TS-05 · I · planuojamas
# Įvestis: Užklausa „t:instant c:u“ (antraštės jau tikrinamos `test_scryfall_client`)
# Laukiama: Į „Scryfall“ išsiųsta užklausa su priedu „game:paper -is:funny“ ir antraštėmis „User-
#   Agent“, „Accept“; grąžinamos tik kataloge esančios kortos, surikiuotos pagal pavadinimą
# @pytest.mark.ta("TA-027")
# @pytest.mark.req("FR-18", "NFR-17")

# TA-028 · TS-05 · I · planuojamas
# Įvestis: Dalinis pavadinimas „bolt“
# Laukiama: Rasta „Lightning Bolt“
# @pytest.mark.ta("TA-028")
# @pytest.mark.req("FR-18")

# TA-029 · TS-05 · I + V · planuojamas
# Įvestis: 950 ir 951 simbolio užklausa; tuščias laukas
# Laukiama: 950 priimama; 951 – 422; tuščiam laukui paieškos mygtukas neaktyvus
# @pytest.mark.ta("TA-029")
# @pytest.mark.req("FR-18", "UI-06")

# TA-030 · TS-05 · I · planuojamas
# Įvestis: Ta pati užklausa du kartus per 24 val.; po 24 val. + 1 min
# Laukiama: Pirmą kartą 1 kreipinys į „Scryfall“, antrą – 0; po 24 val. – vėl 1
# @pytest.mark.ta("TA-030")
# @pytest.mark.req("FR-18", "NFR-17")

# TA-032 · TS-05 · I + E · planuojamas
# Įvestis: Užklausa su 200 rezultatų
# Laukiama: Rodomi 8, užrašas „Rodoma 8 iš 200 kortų“, „Rodyti daugiau (192)“ prideda 24; pasiekus
#   175-ą rezultatą gaunamas kitas „Scryfall“ puslapis
# @pytest.mark.ta("TA-032")
# @pytest.mark.req("FR-18", "L-01")

# TA-033 · TS-05 · I + E · planuojamas
# Įvestis: „Scryfall“ grąžina 404 (nieko nerasta)
# Laukiama: MSG-25 rezultatų vietoje
# @pytest.mark.ta("TA-033")
# @pytest.mark.req("FR-18", "MSG-25", "UI-34")

# TA-034 · TS-05 · I · planuojamas
# Įvestis: „Scryfall“ grąžina 400 (neteisinga sintaksė)
# Laukiama: MSG-39
# @pytest.mark.ta("TA-034")
# @pytest.mark.req("FR-18", "MSG-39")

# TA-035 · TS-05 · I · planuojamas
# Įvestis: „Scryfall“ nepasiekiamas: užklausa yra talpykloje / jos nėra
# Laukiama: Grąžinamas talpyklos rezultatas / MSG-26
# @pytest.mark.ta("TA-035")
# @pytest.mark.req("NFR-43", "MSG-26")

# TA-036 · TS-05 · I · planuojamas
# Įvestis: „Scryfall“ nepasiekiamas, naudotojas keičia kaladę ir ieško semantiškai
# Laukiama: Abu veiksmai pavyksta
# @pytest.mark.ta("TA-036")
# @pytest.mark.req("NFR-43")

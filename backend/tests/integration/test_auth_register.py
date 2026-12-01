"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-01 Registracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-001 · TS-01 · I + E · planuojamas
# Įvestis: „  Jonas@Test.LT “, slaptažodis „slaptazodis1“ du kartus
# Laukiama: 201; DB įrašytas „jonas@test.lt“; išduotas žetonas; atidaromas „Mano kaladės“ su MSG-12
# @pytest.mark.ta("TA-001")
# @pytest.mark.req("FR-01", "FR-06", "MSG-12")

# TA-002 · TS-01 · V + I · planuojamas
# Įvestis: El. paštas „jonas“, „@test.lt“, „jonas@test“, 255 simbolių adresas
# Laukiama: MSG-02 po lauku, naudotojas nesukurtas
# @pytest.mark.ta("TA-002")
# @pytest.mark.req("FR-01", "MSG-02")

# TA-003 · TS-01 · I · planuojamas
# Įvestis: Slaptažodis 8 ir 129 simbolių; ribinės reikšmės 9 ir 128
# Laukiama: 8, 129 → MSG-03; 9, 128 → priimama
# @pytest.mark.ta("TA-003")
# @pytest.mark.req("FR-01", "MSG-03")

# TA-004 · TS-01 · I + E · planuojamas
# Įvestis: Nesutampantys slaptažodžiai
# Laukiama: MSG-04 raudonu tekstu po lauku „Pakartokite slaptažodį“, laukas su raudonu rėmeliu,
#   forma nepateikiama
# @pytest.mark.ta("TA-004")
# @pytest.mark.req("FR-01", "MSG-04", "UI-31")

# TA-005 · TS-01 · I · planuojamas
# Įvestis: Jau užregistruotas adresas kitomis raidėmis („JONAS@test.lt“)
# Laukiama: MSG-05, antras naudotojas nesukurtas
# @pytest.mark.ta("TA-005")
# @pytest.mark.req("FR-01", "MSG-05")

# TA-007 · TS-01 · I · planuojamas
# Įvestis: Užsiregistravus perskaitomas `users` įrašas
# Laukiama: Slaptažodis saugomas tik maišos reikšme (argon2 priešdėlis `$argon2`), atviro teksto
#   niekur nėra (ir žurnaluose)
# @pytest.mark.ta("TA-007")
# @pytest.mark.req("FR-01", "NFR-60")

# TA-008 · TS-01 · I · planuojamas
# Įvestis: Slaptažodis su tarpais pradžioje ir pabaigoje
# Laukiama: Slaptažodis nekarpomas: prisijungti galima tik tiksliai tuo pačiu tekstu
# @pytest.mark.ta("TA-008")
# @pytest.mark.req("FR-01")

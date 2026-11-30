"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-02 Prisijungimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-010 · TS-02 · I + E · planuojamas
# Įvestis: Teisingas el. paštas ir slaptažodis
# Laukiama: Išduodamas žetonas, atidaromas „Mano kaladės“
# @pytest.mark.ta("TA-010")
# @pytest.mark.req("FR-02")

# TA-011 · TS-02 · I · planuojamas
# Įvestis: El. paštas didžiosiomis raidėmis ir su tarpais
# Laukiama: Prisijungiama (normalizuojama kaip FR-01)
# @pytest.mark.ta("TA-011")
# @pytest.mark.req("FR-02")

# TA-012 · TS-02 · I + E · planuojamas
# Įvestis: Neteisingas slaptažodis; neegzistuojantis el. paštas
# Laukiama: Abiem atvejais vienodas būsenos kodas ir tekstas MSG-06, rodomas virš mygtuko kaip
#   formos klaida
# @pytest.mark.ta("TA-012")
# @pytest.mark.req("FR-02", "NFR-80", "MSG-06", "UI-32")

# TA-013 · TS-02 · I · planuojamas
# Įvestis: 5 nesėkmingi bandymai iš eilės, 6-as su teisingu slaptažodžiu; po 60 s (laikas pakeistas)
#   – vėl
# Laukiama: 6-as atmetamas su MSG-36; po minutės prisijungiama
# @pytest.mark.ta("TA-013")
# @pytest.mark.req("FR-02", "NFR-83", "MSG-36")

# TA-014 · TS-02 · I · planuojamas
# Įvestis: 5 nesėkmingi bandymai su neužregistruotu adresu
# Laukiama: Atsakymas toks pat kaip TA-013 (neatskleidžiama, ar adresas užregistruotas)
# @pytest.mark.ta("TA-014")
# @pytest.mark.req("NFR-83")

"""Integraciniai API testai (I): FastAPI TestClient; tikri PostgreSQL ir Qdrant – fiktūros postgres_url ir qdrant_url (conftest.py).

Scenarijai: TS-24 Saugumas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-174 · TS-24 · I · planuojamas
# Įvestis: Visi `app.routes` maršrutai be žetono
# Laukiama: Visi, išskyrus `/api/auth/register`, `/api/auth/login`, `/api/cards/*`, `/api/health`,
#   grąžina 401
# @pytest.mark.ta("TA-174")
# @pytest.mark.req("NFR-78", "NFR-08")

# TA-175 · TS-24 · I · planuojamas
# Įvestis: Visi kaladės maršrutai su kito naudotojo žetonu
# Laukiama: 404 ir MSG-13, toks pat kaip neegzistuojančiai kaladei; DB nepakito
# @pytest.mark.ta("TA-175")
# @pytest.mark.req("NFR-79", "MSG-13")

# TA-176 · TS-24 · I + E · planuojamas
# Įvestis: Kiekvienam maršrutui neteisingi duomenys (trūkstami laukai, neteisingi tipai, per ilgi
#   tekstai)
# Laukiama: 422; DB būsena nepakito (palyginama prieš ir po). E2E: serveriui grąžinus nenumatytą 500
#   klaidą, rodomas MSG-35
# @pytest.mark.ta("TA-176")
# @pytest.mark.req("NFR-16", "NFR-45", "MSG-35")

# TA-177 · TS-24 · I · planuojamas
# Įvestis: Registracija, prisijungimas ir paieška su žurnalų gaudymu (`caplog`)
# Laukiama: Žurnaluose ir DB nėra kliento IP adreso ir slaptažodžio
# @pytest.mark.ta("TA-177")
# @pytest.mark.req("NFR-75", "NFR-76")

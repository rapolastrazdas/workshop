"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-17 Kortų pridėjimo rekomendacijos ir pagrindimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-111 · TS-17 · V · neįgyvendinta
# Įvestis: Kaladė su 2 nesavarankiškomis kortomis ir kandidatų fiktūra
# Laukiama: Siūlomos kortos, kurių kuriama būsena atitinka reikalaujamą; rikiuojama pagal įgalinamų
#   kortų skaičių be manos ryšių; esant lygybei – pagal manos ryšius
# @pytest.mark.ta("TA-111")
# @pytest.mark.req("FR-23")

# TA-112 · TS-17 · V · neįgyvendinta
# Įvestis: Raudona-žalia kaladė; kandidatai: mėlyna, raudona, bespalvė, jau esanti pagrindinėse
# Laukiama: Siūlomos tik raudona ir bespalvė; esanti pagrindinėse atmesta
# @pytest.mark.ta("TA-112")
# @pytest.mark.req("FR-23")

# TA-113 · TS-17 · V · neįgyvendinta
# Įvestis: Kortai reikia tik manos
# Laukiama: Siūlomi manos šaltiniai, bet ne žemės
# @pytest.mark.ta("TA-113")
# @pytest.mark.req("FR-23")

# TA-114 · TS-17 · V · neįgyvendinta
# Įvestis: 15 tinkamų kandidatų
# Laukiama: Grąžinama 10
# @pytest.mark.ta("TA-114")
# @pytest.mark.req("FR-23", "L-13")

# TA-115 · TS-17 · V · neįgyvendinta
# Įvestis: Kiekviena rekomendacija
# Laukiama: Pagrindime – kurias kaladės kortas siūloma korta įgalina ir kuriomis įgalinama
# @pytest.mark.ta("TA-115")
# @pytest.mark.req("FR-26")

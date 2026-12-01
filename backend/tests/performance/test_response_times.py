"""Našumo testai (P): tikras modelis, paleidžiami performance.yml; čia pažymimi @pytest.mark.slow.

Scenarijai: TS-25 Našumas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-182 · TS-25 · P · kitur (performance.yml (tikras modelis, rankinis paleidimas))
# Įvestis: 20 semantinių ir 20 panašių kortų paieškų su tikru modeliu procesoriumi
# Laukiama: p95 ≤ 3 s
# @pytest.mark.ta("TA-182")
# @pytest.mark.req("NFR-38")

# TA-183 · TS-25 · P · kitur (performance.yml (tikras modelis, rankinis paleidimas))
# Įvestis: 500 kortų kaladė: `GET /synergy`, pridėjimo ir šalinimo rekomendacijos, potinkliai
#   (talpykla tuščia)
# Laukiama: Kiekviena ≤ 5 s
# @pytest.mark.ta("TA-183")
# @pytest.mark.req("NFR-42", "NFR-43")

# TA-184 · TS-25 · P · kitur (performance.yml (tikras modelis, rankinis paleidimas))
# Įvestis: Kol skaičiuojamas 500 kortų grafas, siunčiamos `/api/health` užklausos
# Laukiama: Atsakymas < 200 ms (grafas neblokuoja)
# @pytest.mark.ta("TA-184")
# @pytest.mark.req("NFR-40")

"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-19 Vietos naujai kortai radimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-124 · TS-19 · V · neįgyvendinta
# Įvestis: Svarstoma korta, kuri įgalina vieną atsietą kaladės kortą
# Laukiama: Grafas vertinamas su svarstoma korta (ta korta nebelaikoma atsieta); iki 3 kandidatų;
#   žemių nėra
# @pytest.mark.ta("TA-124")
# @pytest.mark.req("FR-25")

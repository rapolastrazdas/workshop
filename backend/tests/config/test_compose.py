"""Konfigūracijos testai (K): tikrina repozitorijos failus.

Scenarijai: TS-26 Diegimas ir konfigūracija.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-186 · TS-26 · K · planuojamas
# Įvestis: `compose.yaml` ir `deploy/compose.prod.yaml`
# Laukiama: Atskiri „Caddy“ / naudotojo sąsajos, serverio, kortų atnaujinimo, „PostgreSQL“ ir
#   „Qdrant“ konteineriai; visiems `restart: unless-stopped` arba `always`; atnaujinimas – atskiras
#   konteineris
# @pytest.mark.ta("TA-186")
# @pytest.mark.req("NFR-01", "NFR-37", "NFR-45")

# TA-187 · TS-26 · K · planuojamas
# Įvestis: `compose` failų `ports`
# Laukiama: Prievadus atveria tik žiniatinklio serveris (80, 443); serveris ir DB – tik vidiniame
#   tinkle
# @pytest.mark.ta("TA-187")
# @pytest.mark.req("NFR-21", "NFR-08")

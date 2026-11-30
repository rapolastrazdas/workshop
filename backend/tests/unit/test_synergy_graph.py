"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-21 Sinergijų grafo sudarymas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""


# TA-136 · TS-21 · V · neįgyvendinta
# Įvestis: Būsenų poros su panašumu slenkstis − 0,01 ir + 0,01
# Laukiama: Ryšys A → B sudaromas tik antru atveju
# @pytest.mark.ta("TA-136")
# @pytest.mark.req("FR-22", "NFR-32")

# TA-137 · TS-21 · V · neįgyvendinta
# Įvestis: Korta, patenkinanti savo reikalaujamą būseną
# Laukiama: Savęs ryšys neįskaičiuojamas į ryšių skaičių, bet naudojamas savarankiškumui
# @pytest.mark.ta("TA-137")
# @pytest.mark.req("FR-22", "FR-29")

# TA-138 · TS-21 · V · neįgyvendinta
# Įvestis: Manos gamybos būsena patenkina vien manos reikalavimą
# Laukiama: Ryšys pažymėtas kaip manos; žemės grafe dalyvauja
# @pytest.mark.ta("TA-138")
# @pytest.mark.req("FR-22")

# TA-139 · TS-21 · V · neįgyvendinta
# Įvestis: Kaladė su svarstomomis kortomis
# Laukiama: Svarstomos grafe nedalyvauja
# @pytest.mark.ta("TA-139")
# @pytest.mark.req("FR-22", "FR-12")

# TA-140 · TS-21 · V · neįgyvendinta
# Įvestis: Ta pati kaladė, kortų tvarka sumaišyta, skaičiuojama 2 kartus
# Laukiama: Grafai identiški
# @pytest.mark.ta("TA-140")
# @pytest.mark.req("NFR-30")

# TA-141 · TS-21 · V · neįgyvendinta
# Įvestis: Kortai reikia 2 būsenų, kaladėje patenkinama tik viena
# Laukiama: Korta laikoma įgalinama
# @pytest.mark.ta("TA-141")
# @pytest.mark.req("NFR-37")

# TA-142 · TS-21 · V · neįgyvendinta
# Įvestis: „Mulch“
# Laukiama: Laikoma savarankiška, kaladės sudėtis nevertinama
# @pytest.mark.ta("TA-142")
# @pytest.mark.req("NFR-34")

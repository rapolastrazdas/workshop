# Testavimas

Visi automatiniai testai susieti su ataskaitos testavimo scenarijais (TS), atvejais (TA) ir
reikalavimais. Prieš sujungiant `develop` su `main` workflow `testavimas` paleidžia visus testus ir
sudaro ataskaitą, iš kurios pildomas ataskaitos 3.10 skyrius.

## Failai

| Failas | Paskirtis |
|---|---|
| `scenarijai.yml` | **Vienintelis TS ir TA šaltinis**: 28 scenarijai, 217 atvejų su įvestimi, laukiamu rezultatu, reikalavimais, būdu, testų failais ir būsena |
| `reikalavimai.yml` | Ataskaitos reikalavimai: NI ir jų priėmimo kriterijai, FR, NFR, UI, langai (L), pranešimai (MSG); kurie tikrinami rankiniu būdu ar netaikomi |
| `tools/atsekamumas.py` | JUnit rezultatai + katalogas → ataskaitos lentelės ir vartai |
| `tools/pytest_traceability.py` | pytest žymės `ta` ir `req`; tikrina jas pagal `scenarijai.yml` jau surinkimo metu |
| `tools/junit_zingsnis.py` | Workflow žingsnio rezultatą (pvz., `docker compose up --wait`) įrašo kaip testą |
| `.github/workflows/testavimas.yml` | Vartai prieš `main`: backend, ml, frontend, e2e → atsekamumas |

## Testų vieta

| Būdas | Kur | Paleidžia |
|---|---|---|
| V – vienetų | `backend/tests/unit/`, `ml/tests/`, `frontend/tests/unit/` (Playwright be naršyklės) | `backend.yml`, `frontend.yml` |
| I – integracinis | `backend/tests/integration/` (tikri PostgreSQL ir Qdrant: fiktūros `postgres_url`, `qdrant_url`) | `backend.yml` |
| K – konfigūracijos | `backend/tests/config/` | `backend.yml` |
| E – naršyklės | `frontend/tests/e2e/TS-xx-….spec.ts` (vienas failas – vienas scenarijus), `frontend/tests/ui/` | `e2e.yml` |
| P – našumo | `backend/tests/performance/` (`@pytest.mark.slow`) | vėliau `performance.yml` |
| D – po diegimo | `deploy.yml` (smoke), `uptime.yml` | vėliau |

Kiekviename paruoštame faile komentaruose surašyti jo atvejai su įvestimi, laukiamu rezultatu ir
žymėmis – testą rašyti po atitinkamu komentaru.

## Kaip pažymėti testą

pytest:

```python
@pytest.mark.ta("TA-022")
@pytest.mark.req("FR-05", "MSG-09")      # tik reikalavimai iš to atvejo
def test_neteisingas_slaptazodis_paskyros_nesalina(client): ...
```

Playwright (ir `frontend/tests/unit`): ID testo pavadinimo pradžioje.

```ts
test.describe('TS-04 Paskyros šalinimas', () => {
  test('TA-022 FR-05 MSG-09: neteisingas slaptažodis', async ({ page }) => { ... })
})
```

Vienas atvejis gali turėti kelis testus (pvz., I ir E dalis); atvejis „praėjo“, kai praėjo visi jo
testai. Testai be atvejo žymės vykdomi, bet į atsekamumą neįskaičiuojami.

## Atvejo būsena (`scenarijai.yml`)

- `planuojamas` – funkcija įgyvendinta, testas turi būti. Ar jis yra ir ar praėjo, nustatoma automatiškai.
- `neįgyvendinta` – funkcija dar neįgyvendinta (3 sprintas). Įgyvendinus – pakeisti į `planuojamas`.
- `kitur` – vykdoma ne šiame workflow (`pastaba` nurodo kur).

## Vartai

`testavimas` nepraeina, jei: nepraėjo bent vienas testas; žymėje nežinomas atvejis ar reikalavimas;
testo reikalavimas nepriklauso jo atvejui; nepavyko kuris nors testų darbas. Griežtas režimas
(repozitorijos kintamasis `TESTAVIMAS_GRIEZTAI=true` arba rankinio paleidimo parinktis „grieztai“)
papildomai reikalauja testų visiems `planuojamas` atvejams. Kol testai rašomi, griežtas režimas
išjungtas; neparašyti testai rodomi įspėjimuose.

Kad PR į `main` nebūtų galima sujungti nepraėjus vartams: **Settings → Branches → main → Require
status checks to pass → „testavimas / atsekamumas“**.

## Ataskaita (3.10 skyrius)

Paleidimo santraukoje – suvestinė ir padengimas. Artefakte **testavimo-ataskaita**:

| Failas | Ataskaitoje |
|---|---|
| `ataskaita.html` | Visos lentelės; atidaryti naršyklėje, pažymėti lentelę ir įklijuoti į Word |
| `3.10.1-scenarijai.md`, `scenarijai.csv` | 3.10.1 Testavimo scenarijai |
| `3.10.2-atvejai.md`, `atvejai.csv` | 3.10.2 Testavimo atvejai su rezultatais |
| `atsekamumas.md`, `atsekamumas.csv` | Atsekamumo matrica „reikalavimas → atvejai → rezultatas“ ir padengimas pagal grupes |
| `suvestine.md` | Suvestinė ir problemos |

CSV atskirtas kabliataškiu, UTF-8 su BOM – atsidaro Excel be papildomų nustatymų.
Scenarijų prielaidos, pagrindinė eiga ir alternatyvos (3.10.1) pildomos `scenarijai.yml`.

## Vietoje

```sh
cd backend && python -m pytest -q --junitxml=../reports/backend.xml
cd ../ml && python -m pytest -q --junitxml=../reports/ml.xml
cd ../frontend && PLAYWRIGHT_JUNIT_OUTPUT_FILE=../reports/frontend.xml npm run test:unit -- --reporter=list,junit
cd .. && python tools/atsekamumas.py --junit "reports/*.xml" --dir reports/ataskaita
python tools/atsekamumas.py --tikrinti      # tik katalogo patikra
```

## Fiktūros

- `backend/tests/fixtures/scryfall/oracle_cards_small.jsonl` – 61 tikras „Scryfall“ objektas
  (žetonas, emblema, „Un“, „Alchemy“, dvipusės, split ir adventure kortos).
- `backend/tests/fixtures/state_split/etalon.json` – FR-33 etalonas, 15 kortų.

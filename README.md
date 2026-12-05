# Urza's Workshop

MTG kortų kaladžių kūrimo sistema. Kortų galima ieškoti pagal pavadinimą ar
„Scryfall“ sintaksę ir peržiūrėti jų informaciją. Prisijungę naudotojai gali
kurti, redaguoti ir ištrinti kalades, importuoti tekstinius kortų sąrašus,
keisti kortų kiekius ir perkelti kortas tarp pagrindinio ir svarstomų sąrašų.

## Paleidimas su Docker

- Git projektui atsisiųsti.
- Paleisto Docker Desktop (Windows sistemoje – su WSL 2).
- Interneto pirmam paleidimui.

Atsisiųskite repozitoriją ir jos aplanke paleiskite `paleisti.bat`
(Windows) arba terminale vykdykite:

```sh
docker compose up --build -d --wait
```

Duomenų bazė ir jos lentelės paruošiamos automatiškai.
Kortų katalogas pirmą kartą atsisiunčiamas fone. Kai katalogas įkeltas,
veikia kortų importas ir paieška. Įkėlimo eigą rodo
`docker compose logs card-updater`, rankinį patikrinimą paleidžia
`docker compose exec -T card-updater python -m app.tasks.catalog_update`.

Naršyklėje atidarykite **http://localhost:8080**.

Norėdami sustabdyti, paleiskite `sustabdyti.bat` (Windows) arba vykdykite:

```sh
docker compose stop
```

Sustabdžius programą, duomenys išlieka.
„Docker“ sugeneruotą sesijų pasirašymo raktą išsaugo tome. Savo raktą
galite nustatyti projekto `.env` faile per `SESSION_SIGNING_KEY` (bent 32 baitų).

### DI modelis (NI-25)

Semantinei paieškai ir sinergijoms reikia suderinto modelio iš GitHub Releases
(jį sukuria `model-training.yml`, žr. `ml/README.md`). `.env` faile nurodykite jo žymą,
pvz., `MODEL_VERSION=model-20261205-1417-t1180`, ir paleiskite `docker compose up -d`.
`card-updater` parsisiunčia modelį į tomą `models` ir apskaičiuoja visų kortų būsenų
vektorius (kelios dešimtys minučių; eigą rodo `docker compose logs card-updater`).
Kol `MODEL_VERSION` tuščias, sistema veikia be vektorių.

Serveryje modelis keičiamas repozitorijos kintamuoju `MODEL_VERSION`
(Settings → Secrets and variables → Actions → Variables) ir paleidžiant
Actions → deploy → Run workflow. Kol perskaičiuojama, naudojami seni vektoriai.

## Testai

Testams papildomai reikia Python 3.13 ir Node.js 24.
Toliau pateiktos komandos skirtos Windows PowerShell.

Serverio testai (pradėkite repozitorijos aplanke):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
cd backend
..\.venv\Scripts\python.exe -m pytest -q
```

Šie testai naudoja atskirą laikiną SQLite bazę ir nereikalauja paleistos programos.

Naršyklės testams pirmiausia paleiskite programą su Docker.
Naujame terminale, repozitorijos aplanke:

```powershell
cd frontend
npm.cmd ci
npx.cmd playwright install chromium
$env:BASE_URL='http://localhost:8080'
npm.cmd run test:e2e
```

Testai sukuria testines paskyras veikiančioje duomenų bazėje.

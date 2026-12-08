# Mokymo duomenų rengimas (NI-24)

Vienkartinis pasiruošimo darbas už sistemos ribų: iš „Commander Spellbook“
begalinių kombinacijų sudaromi tripletai teksto įterpimo modeliui suderinti
(NI-25). LLM naudojamas tik čia, veikiančioje sistemoje jo nėra.

## Paruošimas

```sh
cd ml
python -m venv .venv && . .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip freeze > requirements.lock.txt                 # užfiksuotos versijos (NI-24 8 kriterijus)
export GROQ_API_KEY=...  CEREBRAS_API_KEY=...      # užtenka ir vieno
```

## Žingsniai

Visi paleidžiami iš `ml/` aplanko: `python -m training_data <žingsnis>`.

| Žingsnis | Ką daro | Rezultatas `data/work/` |
|---|---|---|
| `prepare` | atsisiunčia Spellbook ir Scryfall failus (tik pirmą kartą), skaido kortas į būsenas (FR-33), dalija kortas 80/10/10 su funkciniais dublikatais, atrenka ~2 000 porų (≤10 vienai kortai) | `cards.jsonl`, `assignment.json`, `pairs.jsonl` |
| `label` | LLM kiekvienai porai nurodo, kuri kuriama būsena patenkina kurią reikalaujamą, sąveikos rūšį ir pradedančiojo sakinį | `links.jsonl`, `rejected.jsonl` |
| `mine` | bazinis modelis `BAAI/bge-small-en-v1.5` parenka 5 artimiausias panašiai būsenai kuriamas būsenas, kurios nėra žinomos ankerinės kortos partnerės | `candidates.jsonl` |
| `confirm` | LLM patvirtina, kurie kandidatai ankerinės būsenos nepatenkina; jei nė vienas – atsitiktinė mokymo aibės būsena | `triplets.jsonl` |
| `review-sample` | ~300 tripletų imtis, proporcinga sąveikų rūšims | `review.csv` |
| `review-apply` | pritaiko administratoriaus sprendimus, apskaičiuoja klaidų dalį | `review_decisions.json` |
| `export` | rinkiniai JSONL formatu (NFR-13) | `data/processed/*.jsonl`, `summary.json` |
| `extra` | papildoma mokymo porų imtis (`EXTRA_PAIRS`, numatytai 400) su kombinacijų ID | papildo `pairs.jsonl` |
| `clean-negatives` | pašalina tripletus, kurių neigiamas – teisingas atsakymas | išvalo `triplets.jsonl` |
| `relabel` | pirmąsias `RELABEL_FIRST` pažymėtų porų žymi iš naujo | išvalo jų ryšius ir tripletus |
| `verify` | patikrina aibių taisykles, ≤ 10 porų kortai, rankines poras, JSONL schemą (NFR-13) ir ar yra administratoriaus peržiūra (NI-24 5 punktas) | – |
| `status` | kiek porų, ryšių, tripletų, atmestų ir LLM sunaudojimas | – |

`label` ir `confirm` saugo kiekvieną atsakymą iš karto. Išnaudojus dienos
limitus (NFR-18: „Groq“ 30/min, 1 000 užklausų ir 200 000 žetonų per dieną;
„Cerebras“ 5/min ir 1 000 000 žetonų per dieną) darbas sustoja, o kitą dieną
tas pats žingsnis tęsia nuo ten, kur baigė. Netinkamas atsakymas kartojamas
iki 2 kartų, po to pora įrašoma į `rejected.jsonl`.

## Administratoriaus peržiūra

`review.csv` atidaromas „Excel“ (skirtukas `;`). Stulpelyje `verdict`:
`ok` – teisinga, `fix` – pataisyta (`fixed_kind`, `fixed_sentence`),
`reject` – atmesti. Jei `review-apply` randa daugiau nei 10 % klaidų,
pataisykite užklausą `training_data/llm.py`, ištrinkite `links.jsonl`,
`candidates.jsonl`, `triplets.jsonl` ir paleiskite `label`, `mine`,
`confirm` iš naujo.

## Rankiniu būdu pažymėtos poros

Apie 50 porų iš sąveikų rūšių, kurių kombinacijose mažai, pildoma trafarete
`data/manual_test_pairs.csv` (atidaromas „Excel“, skirtukas `;`) dar prieš
`prepare`, nes jų kortos priskiriamos testavimo aibei. Stulpelis `kind` jau
užpildytas siūlomu pasiskirstymu, jį galima keisti. Viena eilutė – viena pora:

| Stulpelis | Ką rašyti |
|---|---|
| `requires_card` | kortos, kuriai kažko reikia, pavadinimas angliškai |
| `requires_excerpt` | jos sąlygos ar kainos teksto dalis, pvz., `Whenever you gain life` |
| `creates_card` | kortos, kuri tai suteikia, pavadinimas |
| `creates_excerpt` | jos efekto teksto dalis, pvz., `you gain 1 life` |
| `note` | pastaba sau (neprivaloma) |

Tuščios eilutės praleidžiamos. Patikrinimas (nurodo klaidingas eilutes ir kokias
būsenas korta turi): `python -m training_data check-manual`.

Sąveikų rūšys: `sacrifice`, `tokens`, `enters`, `dies_or_leaves`, `counters`,
`untap_tap`, `graveyard`, `card_draw`, `life`, `copy_blink`, `cost_reduction`,
`mana`, `other`.

## Modelio derinimas (NI-25)

```sh
python -m model_training train      # MultipleNegativesRankingLoss, užtenka CPU (~10–20 min.)
python -m model_training evaluate   # recall@10 bazinis ir suderintas, slenkstis (validation)
python -m model_training package    # data/model/model.tar.gz ir versija VERSION
```

Neigiami pavyzdžiai valomi prie šaltinio: `mine` neberodo kandidatų, kurių tekstas lygus teigiamam,
yra kitas LLM susietas teisingas atsakymas tai pačiai užklausai ar kartojasi, o „confirm“ atsitiktinis
neigiamas taip pat parenkamas be jų. Žingsnis `clean-negatives` (workflow – prieš `mine`) pašalina
anksčiau sukurtus tokius tripletus, ir `confirm` juos patvirtina iš naujo. Mokymo aibėje (`export`)
vienam reikalaujamos būsenos tekstui paliekama ne daugiau kaip `MAX_TRAIN_ROWS_PER_ANCHOR` (10) eilučių,
pirmiausia su skirtingais teisingais atsakymais; validavimo ir testo aibės neribojamos.

Treniruojama su tripletais ir pradedančiojo sakinio bei panašios būsenos poromis.
Tripletas, kurio neigiamas tekstas lygus teigiamam arba yra kitas žinomas tos pačios
užklausos teisingas atsakymas (`mine` kandidatus atmeta pagal kortą, o daug kortų turi
pažodžiui vienodas būsenas), naudojamas be neigiamo – kaip pora (anchor, positive).
`recall@10` skaičiuojamas testavimo aibėje atskirai kombinacijų tripletams ir
rankinėms poroms, paieškos aibė – visų kombinacijų kortų kuriamos būsenos. Griežtas
`recall@10_combos` / `_manual` pataikymu laiko tik tos pačios eilutės atsakymą,
`recall@10_combos_any` / `_manual_any` – bet kurį duomenyse žinomą teisingą atsakymą tai
pačiai užklausai (pvz., „When this card enters“ testavimo aibėje kartojasi 8 kartus su
skirtingais atsakymais). Geriausia epocha renkama pagal `_any` validacijos aibėje.
Be recall@10 ataskaitoje dar: `recall@1_combos`, `mrr_combos` / `mrr_manual`,
`recall@10_combos_unseen` (tik testo užklausos, kurių teksto mokymo aibėje nėra),
slenksčio F1 testavimo aibėje (`threshold.test_f1`) ir kiekvienos užklausos pataikymai (`hits@10`).
Lygūs balai su neteisingais tekstais skaičiuojami prieš modelį.
Slenkstis parenkamas validacijos aibėje pagal didžiausią F1; neigiamomis poromis
nelaikomi žinomi teisingi atsakymai.

## Automatizavimas (GitHub Actions)

Procesas padalytas į du workflow, kurie dalijasi šaka `ml-data` ir bendra
`concurrency` grupe (`ml-data`), todėl niekada neveikia vienu metu.

**Duomenų paruošimas** – `.github/workflows/training-data.yml`, kas 6 valandas
(ir rankiniu būdu, Actions → training-data → Run workflow):

1. atkuria ankstesnius rezultatus iš šakos `ml-data` (`work/`, `processed/`);
2. pirmą kartą paleidžia `prepare`, vėliau – `label`, `mine`, `confirm`, `export`, `verify`;
3. išsaugo rezultatus šakoje `ml-data`, o santrauką – paleidimo „Summary“.

**Treniravimas** – `.github/workflows/model-training.yml`, automatiškai po kiekvieno
sėkmingo `training-data` paleidimo (`workflow_run`) arba rankiniu būdu
(Actions → model-training → Run workflow; pažymėjus „Treniruoti…“ – priverstinai):

1. paima rinkinius iš šakos `ml-data`;
2. jei mokymo tripletų pagausėjo bent 200 (`RETRAIN_EVERY_TRIPLETS`), parsisiunčia paskutinį
   išleistą modelį (arba rankiniame paleidime nurodytą `champion` žymą), treniruoja, įvertina
   bazinį, dabartinį ir naują modelius tais pačiais duomenimis ir, jei naujas praeina išleidimo
   vartus, įkelia jį į GitHub Releases (`model-YYYYMMDD-HHMM-tN`, `model.tar.gz` ir `metrics.json`);

   **Išleidimo vartai** (`evaluate.release_decision`, ribos – `config.RELEASE_RULES`), turi praeiti visi:
   - testo aibėje ≥ 50 užklausų; modelio vektoriai baigtiniai, normuoti, pastovūs, tos pačios
     dimensijos kaip bazinio, išsaugota 128 žetonų riba;
   - geresnis už bazinį: griežtas recall@10 kombinacijoms ir rankinėms poroms (NFR-29);
   - geresnis už dabartinį: `recall@10_combos_any` bent +0,02 ir porinio bootstrap
     (10 000 imčių, tos pačios užklausos) vienpusė p ≤ 0,10 – pagerėjimas ne atsitiktinis.
     Lyginama pagal „bet kuris teisingas“, nes griežtas recall@10 yra ~4 %: su 111 testo užklausų
     tai 4–5 pataikymai, ir modelių skirtumas būna viena užklausa (triukšmas);
   - kitos metrikos, palyginti su dabartiniu, nukrito ne daugiau nei leidžiama (griežtas recall 0,02,
     rankinės poros 0,04, nematytos užklausos 0,03, MRR 0,02, slenksčio F1 teste 0,03);
     nė viena sąveikos rūšis su ≥ 10 testo užklausų nenukrito daugiau nei 0,10.

   Kai išleisto modelio dar nėra, lyginama tik su baziniu. Patikrų lentelė (`python -m model_training report`)
   rodoma paleidimo „Summary“ ir išleidimo apraše;
3. paskutinio treniravimo būseną (`work/model_state.json`) išsaugo šakoje `ml-data`.

LLM žingsniai baigia darbą tarp užklausų paketų: `label` – po `LABEL_MINUTES` (150 min.,
`LABEL_DEADLINE`), `confirm` – po `LLM_MINUTES` (270 min., `TRAINING_DATA_DEADLINE`) nuo
paleidimo pradžios. Taip kiekviename paleidime atsiranda tripletų, o likę žingsniai ir
išsaugojimas spėja iki darbo laiko limito; kitas paleidimas tęsia nuo ten, kur baigta.

Teikėjų klaidos: 401/403/404 (raktas, prieiga, modelis) sustabdo paleidimą su aiškiu pranešimu;
400/413/422 (pvz., „Groq“ `json_validate_failed`) – paketas kartojamas kaip netinkamas atsakymas;
429 – teikėjas pailsi tiek, kiek nurodo `retry-after` (numatytai 60 s), o užklausa iškart siunčiama kitam;
`retry-after` ilgesnis nei 10 min. (dienos limitas) arba 3 klaidos iš eilės – teikėjas išjungiamas iki paleidimo
pabaigos. 5xx ir tinklo klaidos kartojamos, po 3 iš eilės teikėjas išjungiamas. „Groq“ užklausos dar ribojamos
žetonais per minutę (`tokens_per_minute`, 8 000): kita užklausa siunčiama tik atsilaisvinus minutės limitui.

Žurnale – kiekviena LLM užklausa (teikėjas, trukmė, žetonai, dienos sunaudojimas) ir kiekvieno
paketo eiga. Paleidimo „Summary“ (`python -m training_data report`) – apdorotos poros, tripletai,
tempas ir likęs laikas (istorija `work/progress.jsonl`), LLM sunaudojimas, ryšių rūšys,
dažniausios atmetimo priežastys, peržiūros ir modelio būsena.
`model-training` kiekvieno treniravimo modelis ir vertinimas 14 dienų saugomi paleidimo artefakte
`modelis-N`, net jei modelis nepralenkė bazinio ir į Releases neįkeltas.

Pakeitus būsenų taisykles (`state_split.py` ar `sources.card_record`), rankiniame paleidime
pažymima `training-data` varnelė `rebuild_labels`: `refresh-states` perskaičiuoja `cards.jsonl` būsenas toms
pačioms kortoms (aibės ir poros nesikeičia), `reset-labels` išvalo LLM ryšius, kandidatus,
tripletus ir jų atmetimus – poros žymimos iš naujo. LLM sunaudojimas ir rankinės poros lieka.

Mokymo duomenyse – visos serverio būsenos (FR-33): ir aktyvuojamų gebėjimų kainos (`{T}`, `{2}{U}`),
ir kortos išleidimo kaina (`casting_cost`), nes pakartotinio išleidimo kombinacijose sugeneruota mana
ją padengia. LLM užklausa išleidimo kainą sieti leidžia tik tada, kai kombinacija kortą išleidžia
iš naujo, o kita korta duoda tam manos, ją atpigina ar leidžia išleisti nemokamai. Paprastos žemių
manos savybės („{T}: Add {G}“) būsenų nesudaro (`state_split.py`). Funkcinių dublikatų raktas
išleidimo kainos neapima.

Prieš `label` žingsnis `combo-notes` į `work/combos.jsonl` įrašo porų kombinacijų aprašymus iš
Spellbook (ką sukuria, prielaidos, žingsniai, iki 900 simbolių). LLM gauna kortų pavadinimus ir
mažiausios kombinacijos žingsnius, todėl mato, kaip kortos sąveikauja; be jų dauguma porų likdavo
be ryšių (net 2 kortų kombinacijose – tik ~7 %).

`label` naudoja ne daugiau kaip `LABEL_BUDGET_SHARE` (numatytai 70 %) šiandienos LLM limitų – kitaip jis
išnaudoja visą dieną ir `confirm` tripletų nesudaro. Limitai atsinaujina 00:00 UTC.

LLM samprotavimo lygis – `LLM_REASONING` (numatytasis `medium`; workflow – repozitorijos kintamasis
`LLM_REASONING`). Pirmos `LLM_LOG_ANSWERS` užklausos ir atsakymai rodomi žurnale; kiekvieno paketo
eilutėje – kiek porų turėjo kombinacijos žingsnius ir kiek ryšių praleista dėl tos pačios kortos.

Imtį galima padidinti rankiniame paleidime (Actions → training-data → Run workflow → `extra_pairs`):
žingsnis `extra` prideda tiek naujų mokymo porų iš žinomų kombinacijų porų (validavimo ir testo poros
nesikeičia, kortai – ne daugiau kaip `MAX_PAIRS_PER_CARD` porų) ir joms įrašo kombinacijų ID, kad
`combo-notes` rastų žingsnius. Naujas poras toliau žymi įprasti paleidimai; ~2000 porų – apie 1–2 dienas
LLM limitų.

Pirmąsias pažymėtas poras galima pažymėti iš naujo (`relabel_first`, žingsnis `relabel`): pašalinami
tik jų ryšiai, kandidatai, tripletai ir atmetimai, o `label` jas pažymi pirmas. Pirmosios 1060 porų buvo
pažymėtos su `low` samprotavimu (ryšių 18 %, vėliau su `medium` – 34 %). Nuo šiol kiekviena pažymėta
pora turi lauką `reasoning`.

Raktai (reikalingi tik `training-data`) – repozitorijos Secrets `GROQ_API_KEY` ir (ar) `CEREBRAS_API_KEY`.
Papildomos komandos narių paskyros – `GROQ_API_KEY_KOSTAS`, `CEREBRAS_API_KEY_KOSTAS`,
`GROQ_API_KEY_ERNESTAS`, `CEREBRAS_API_KEY_ERNESTAS` (nebūtini; lokaliai – `ml/.env`). Kiekviena
paskyra – atskiras teikėjas su savo limitais ir dienos sunaudojimu (`groq-kostas`, `cerebras-ernestas`
ir t. t., `config.LLM_KEY_OWNERS`), todėl per dieną galima pažymėti iki trijų kartų daugiau porų.
Paskyra be rakto nenaudojama.
Grafikas ir `workflow_run` veikia tik tada, kai workflow failai yra `main` šakoje. Automatiškai
sudaryti rinkiniai dar nepatikrinti administratoriaus: peržiūrai atsisiųskite
`ml-data` šaką, paleiskite `review-sample`, `review-apply` ir `export` lokaliai.

## Atkartojamumas

Visur naudojama ta pati pradinė reikšmė `SEED = 24` (`config.py`).
`data/raw/` ir `data/model/` į git nekeliami (failai parsisiunčiami iš naujo,
modelis – GitHub Releases), o `data/processed/` ir `data/work/` saugomi šakoje
`ml-data`.

Testai: `pytest -q` iš `ml/` aplanko (vykdomi ir CI `backend` workflow); lėtas mokymo
dūmų testas – `pytest -q -m slow` (paleidžiamas model-training workflow prieš treniravimą).
Testai pažymėti TA ir reikalavimų ID, žr. `docs/testavimas/`.

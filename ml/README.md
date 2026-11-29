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
| `extra` | papildoma mokymo porų imtis, jei po patikrų jų < 1 000 | papildo `pairs.jsonl` |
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

Apie 50 porų iš sąveikų rūšių, kurių kombinacijose mažai, rašoma į
`data/manual_test_pairs.jsonl` dar prieš `prepare` (jų kortos priskiriamos
testavimo aibei). Viena eilutė – viena pora; ištrauka – gebėjimo teksto dalis:

```json
{"requires_card": "Ajani's Pridemate", "requires_excerpt": "Whenever you gain life", "creates_card": "Soul Warden", "creates_excerpt": "you gain 1 life", "kind": "life"}
```

Sąveikų rūšys: `sacrifice`, `tokens`, `enters`, `dies_or_leaves`, `counters`,
`untap_tap`, `graveyard`, `card_draw`, `life`, `copy_blink`, `cost_reduction`,
`mana`, `other`.

## Atkartojamumas

Visur naudojama ta pati pradinė reikšmė `SEED = 24` (`config.py`).
`data/raw/` į git nekeliamas (failai parsisiunčiami iš naujo), o
`data/processed/` ir `data/work/` saugomi repozitorijoje.

Testai: `pytest -q` iš `ml/` aplanko (vykdomi ir CI `backend` workflow).

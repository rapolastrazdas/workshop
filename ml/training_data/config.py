import os
import time
from pathlib import Path

SEED = 24

ML_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ML_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
WORK_DIR = DATA_DIR / "work"
PROCESSED_DIR = DATA_DIR / "processed"
MANUAL_PAIRS = DATA_DIR / "manual_test_pairs.jsonl"
MANUAL_PAIRS_CSV = DATA_DIR / "manual_test_pairs.csv"  # trafaretas „Excel“, skirtukas „;“

SPELLBOOK_URL = "https://json.commanderspellbook.com/variants.json"

SPLIT_RATIOS = {"train": 0.8, "validation": 0.1, "test": 0.1}
ALWAYS_TRAIN_TOP_CARDS = 10
PAIR_TARGETS = {"train": 1400, "validation": 300, "test": 300}
MAX_PAIRS_PER_CARD = 10
MIN_TRAIN_PAIRS = 1000
EXTRA_PAIRS = int(os.environ.get("EXTRA_PAIRS") or 400)
RELABEL_FIRST = int(os.environ.get("RELABEL_FIRST") or 0)  # „relabel“: kiek pirmų pažymėtų porų žymėti iš naujo  # „extra“: kiek mokymo porų pridėti vienu kartu

HARD_NEGATIVE_CANDIDATES = 5
# Mokymo eilučių su tuo pačiu reikalaujamos būsenos tekstu riba („Requires: {T}“ kartojosi 96 kartus iš 1164):
# kitaip modelis daugiausia mokosi kelių bendrinių būsenų. Validavimo ir testo aibės neribojamos.
MAX_TRAIN_ROWS_PER_ANCHOR = int(os.environ.get("MAX_TRAIN_ROWS_PER_ANCHOR") or 10)
BASE_MODEL = "BAAI/bge-small-en-v1.5"
LLM_RETRIES = 2
PAIRS_PER_REQUEST = 5
# gpt-oss „low“ samprotavimas atsakydavo per ~0,5 s ir praleisdavo daugumą ryšių; keičiama be kodo.
LLM_REASONING = os.environ.get("LLM_REASONING") or "medium"
LLM_LOG_ANSWERS = int(os.environ.get("LLM_LOG_ANSWERS") or 0)
# „label“ naudoja ne daugiau kaip tokią šiandienos LLM limitų dalį – likusi paliekama „confirm“
# (kitaip „label“ išnaudoja visą dieną ir tripletų neatsiranda).
LABEL_BUDGET_SHARE = float(os.environ.get("LABEL_BUDGET_SHARE") or 0.7)
REVIEW_SAMPLE = 300
REVIEW_MAX_ERROR_RATE = 0.10

INTERACTION_KINDS = {
    "sacrifice": "aukojimas",
    "tokens": "žetonai",
    "enters": "įėjimas į žaidimą",
    "dies_or_leaves": "mirtis ar palikimas žaidimo",
    "counters": "žetonų skaitikliai",
    "untap_tap": "atsukimas ir pasukimas",
    "graveyard": "kapinės ir sugrąžinimas",
    "card_draw": "kortų traukimas",
    "life": "gyvybės",
    "copy_blink": "kopijavimas ir laikinas pašalinimas",
    "cost_reduction": "kainos mažinimas",
    "mana": "manos gamyba",
    "other": "kita",
}

# Treniravimas (NI-25): MultipleNegativesRankingLoss, CPU užtenka mažam modeliui.
MODEL_DIR = DATA_DIR / "model"          # suderintas modelis, į git nekeliamas (GitHub Releases)
TRAIN_EPOCHS = 3
TRAIN_BATCH_SIZE = 32
TRAIN_LEARNING_RATE = 2e-5
RECALL_K = 10
MAX_SEQ_TOKENS = 128                  # NI-25 1: ilgesni būsenų tekstai apkarpomi
MIN_TRIPLETS_TO_TRAIN = 100
RETRAIN_EVERY_TRIPLETS = 200           # automatinis pertreniravimas, kai pagausėja tiek tripletų

# Išleidimo vartai (NFR-29, `evaluate.release_decision`). Naujas modelis įkeliamas į GitHub Releases tik jei
# jis geresnis už bazinį IR už dabartinį (paskutinį išleistą) modelį, abu įvertinus tais pačiais duomenimis.
RELEASE_RULES = {
    "min_test_queries": 50,      # mažiau testo užklausų – vertinimas per triukšmingas, neišleidžiama
    # Pagrindinė metrika palyginimui su dabartiniu: recall@10 kombinacijoms, kai pataikymas – bet kuris žinomas
    # teisingas atsakymas. Griežtas recall (vienas atsakymas iš ~14 žinomų) yra ~4 %: su ~110 testo užklausų tai
    # 4–5 pataikymai, ir skirtumas tarp modelių būna viena užklausa – triukšmas. Griežtas lieka NFR-29 (prieš
    # bazinį) ir kaip apsauga nuo suprastėjimo.
    "primary": "combos_any",
    "min_gain": 0.02,            # pagrindinė metrika turi padidėti bent tiek (≈ 2 užklausos iš 110)
    "max_p": 0.10,               # porinio bootstrap vienpusė p reikšmė: pagerėjimas ne atsitiktinis
    "tolerance": {               # kiek kitos metrikos gali nukristi, palyginti su dabartiniu modeliu
        f"recall@{RECALL_K}_manual": 0.04,          # ~50 porų: 2 poros
        f"recall@{RECALL_K}_combos": 0.02,          # griežtas
        f"recall@{RECALL_K}_manual_any": 0.04,
        f"recall@{RECALL_K}_combos_unseen": 0.03,
        "mrr_combos": 0.02,
        "threshold.test_f1": 0.03,                  # slenkstis (NFR-30) testavimo aibėje
    },
    "min_kind_queries": 10,      # sąveikos rūšys, turinčios bent tiek testo užklausų...
    "kind_tolerance": 0.10,      # ...negali nukristi daugiau nei tiek
}

_LLM_SERVICES = [
    {
        "name": "groq", "url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "openai/gpt-oss-120b", "key_env": "GROQ_API_KEY",
        # NFR-18: 30/min, bet nemokamas planas dar riboja ~8 000 žetonų/min – laukiama, kol jų atsilaisvins.
        "requests_per_minute": 8, "requests_per_day": 1000, "tokens_per_day": 200_000,
        "tokens_per_minute": 8000,
    },
    {
        "name": "cerebras", "url": "https://api.cerebras.ai/v1/chat/completions",
        "model": "gpt-oss-120b", "key_env": "CEREBRAS_API_KEY",
        "requests_per_minute": 5, "requests_per_day": 2400, "tokens_per_day": 1_000_000,
        "tokens_per_minute": None,
    },
]
# Papildomos komandos narių paskyros: raktas <KEY_ENV>_<VARDAS> (pvz., GROQ_API_KEY_KOSTAS).
# Kiekviena paskyra – atskiras teikėjas su savo limitais ir dienos sunaudojimu („groq-kostas“);
# naudojama tik tada, kai jos raktas nustatytas (`extra`).
LLM_KEY_OWNERS = ("KOSTAS", "ERNESTAS")
LLM_PROVIDERS = [*_LLM_SERVICES, *(
    {**service, "name": f"{service['name']}-{owner.lower()}",
     "key_env": f"{service['key_env']}_{owner}", "extra": True}
    for owner in LLM_KEY_OWNERS for service in _LLM_SERVICES
)]

# Automatizavimas (training-data.yml): laikas (Unix sekundėmis), iki kurio „label“ ir „confirm“
# baigia darbą tarp užklausų paketų, kad GitHub Actions nenutrauktų įrašymo per vidurį.
DEADLINE = float(os.environ.get("TRAINING_DATA_DEADLINE") or 0)
# Ankstesnė riba vien „label“ žingsniui, kad tame pačiame paleidime liktų laiko ir „confirm“
# (tripletai, taigi ir pirmas modelis, atsiranda anksčiau, nelaukiant visų porų pažymėjimo).
LABEL_DEADLINE = float(os.environ.get("LABEL_DEADLINE") or 0)
PROGRESS_FILE = WORK_DIR / "progress.jsonl"   # kiekvieno automatinio paleidimo eiga (ETA ataskaitai)


def time_is_up(deadline: float | None = None) -> bool:
    deadline = DEADLINE if deadline is None else deadline
    return bool(deadline) and time.time() >= deadline

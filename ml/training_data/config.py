from pathlib import Path

SEED = 24

ML_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = ML_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
WORK_DIR = DATA_DIR / "work"
PROCESSED_DIR = DATA_DIR / "processed"
MANUAL_PAIRS = DATA_DIR / "manual_test_pairs.jsonl"

SPELLBOOK_URL = "https://json.commanderspellbook.com/variants.json"

SPLIT_RATIOS = {"train": 0.8, "validation": 0.1, "test": 0.1}
ALWAYS_TRAIN_TOP_CARDS = 10
PAIR_TARGETS = {"train": 1400, "validation": 300, "test": 300}
MAX_PAIRS_PER_CARD = 10
MIN_TRAIN_PAIRS = 1000
EXTRA_PAIRS = 400

HARD_NEGATIVE_CANDIDATES = 5
BASE_MODEL = "BAAI/bge-small-en-v1.5"
LLM_RETRIES = 2
PAIRS_PER_REQUEST = 5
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

LLM_PROVIDERS = [
    {
        "name": "groq", "url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "openai/gpt-oss-120b", "key_env": "GROQ_API_KEY",
        "requests_per_minute": 30, "requests_per_day": 1000, "tokens_per_day": 200_000,
    },
    {
        "name": "cerebras", "url": "https://api.cerebras.ai/v1/chat/completions",
        "model": "gpt-oss-120b", "key_env": "CEREBRAS_API_KEY",
        "requests_per_minute": 5, "requests_per_day": None, "tokens_per_day": 1_000_000,
    },
]

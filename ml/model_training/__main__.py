"""Paleidimas iš ml/ aplanko: python -m model_training <train|evaluate|package|should-train>.

- train: bazinis BAAI/bge-small-en-v1.5 derinamas su MultipleNegativesRankingLoss
  (tripletai ir pradedančiojo sakinio bei panašios būsenos poros), CPU užtenka;
- evaluate: bazinis ir suderintas modeliai palyginami (recall@10), parenkamas slenkstis;
- package: modelis ir metrics.json supakuojami į model.tar.gz įkėlimui į GitHub Releases;
- should-train: ar verta pertreniruoti (pagausėjo tripletų nuo paskutinio karto).
"""

import argparse
import json
import logging
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from training_data import config  # noqa: E402
from training_data.jsonl import read_json, read_jsonl, write_json  # noqa: E402

from .evaluate import evaluate  # noqa: E402

LOG = logging.getLogger("model_training")
STATE = config.WORK_DIR / "model_state.json"   # saugoma ml-data šakoje kartu su duomenimis


def load_data() -> dict:
    p = config.PROCESSED_DIR
    return {name: list(read_jsonl(p / f"{name}.jsonl"))
            for name in ("train", "validation", "test", "test_manual")}


def corpus() -> list[str]:
    """Visų kombinacijų kortų kuriamos būsenos – paieškos aibė vertinant recall@10."""
    return sorted({s["text"] for card in read_jsonl(config.WORK_DIR / "cards.jsonl")
                   for s in card["states"] if s["kind"] == "creates"})


def encoder(model):
    return lambda texts: model.encode(list(texts), normalize_embeddings=True, convert_to_numpy=True,
                                      batch_size=64, show_progress_bar=False)


def train() -> Path:
    from datasets import Dataset
    from sentence_transformers import (
        SentenceTransformer, SentenceTransformerTrainer, SentenceTransformerTrainingArguments, losses,
    )
    from sentence_transformers.training_args import BatchSamplers

    data = load_data()
    rows = data["train"]
    if len(rows) < config.MIN_TRIPLETS_TO_TRAIN:
        raise SystemExit(f"Per mažai mokymo tripletų: {len(rows)} < {config.MIN_TRIPLETS_TO_TRAIN}")
    model = SentenceTransformer(config.BASE_MODEL)
    triplets = Dataset.from_dict({
        "anchor": [r["anchor"]["text"] for r in rows],
        "positive": [r["positive"]["text"] for r in rows],
        "negative": [r["negative"]["text"] for r in rows],
    })
    sentences = Dataset.from_dict({  # NFR-13: sakinys ir panaši būsena iš tų pačių eilučių
        "anchor": [r["sentence"] for r in rows],
        "positive": [r["positive"]["text"] for r in rows],
    })
    loss = losses.MultipleNegativesRankingLoss(model)
    output = config.MODEL_DIR / "current"
    args = SentenceTransformerTrainingArguments(
        output_dir=str(config.MODEL_DIR / "checkpoints"), num_train_epochs=config.TRAIN_EPOCHS,
        per_device_train_batch_size=config.TRAIN_BATCH_SIZE, learning_rate=config.TRAIN_LEARNING_RATE,
        warmup_ratio=0.1, batch_sampler=BatchSamplers.NO_DUPLICATES, seed=config.SEED,
        save_strategy="no", logging_steps=10, report_to="none",
    )
    trainer = SentenceTransformerTrainer(
        model=model, args=args, train_dataset={"triplets": triplets, "sentences": sentences},
        loss={"triplets": loss, "sentences": loss},
    )
    trainer.train()
    model.save(str(output))
    LOG.info("Suderintas modelis išsaugotas: %s (%d tripletų)", output, len(rows))
    return output


def run_evaluation() -> dict:
    from sentence_transformers import SentenceTransformer

    data, texts = load_data(), corpus()
    metrics = {
        "base_model": config.BASE_MODEL, "seed": config.SEED,
        "counts": {name: len(rows) for name, rows in data.items()},
        "base": evaluate(encoder(SentenceTransformer(config.BASE_MODEL)), data, texts, config.RECALL_K),
        "tuned": evaluate(encoder(SentenceTransformer(str(config.MODEL_DIR / "current"))),
                          data, texts, config.RECALL_K),
    }
    key = f"recall@{config.RECALL_K}_combos"
    base, tuned = metrics["base"][key], metrics["tuned"][key]
    metrics["better_than_base"] = base is None or (tuned is not None and tuned >= base)
    write_json(config.MODEL_DIR / "current" / "metrics.json", metrics)
    return metrics


def package() -> dict:
    """model.tar.gz ir versija; versija įrašoma į modelio aplanką (NFR-69)."""
    metrics = read_json(config.MODEL_DIR / "current" / "metrics.json")
    if metrics is None:
        raise SystemExit("Pirmiausia paleiskite evaluate")
    version = f"model-{datetime.now(UTC):%Y%m%d-%H%M}-t{metrics['counts']['train']}"
    (config.MODEL_DIR / "current" / "VERSION").write_text(version + "\n", encoding="utf-8")
    archive = config.MODEL_DIR / "model.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(config.MODEL_DIR / "current", arcname="model")
    write_json(STATE, {"version": version, "train_triplets": metrics["counts"]["train"],
                       "metrics": {"base": metrics["base"], "tuned": metrics["tuned"]}})
    return {"version": version, "archive": str(archive), "better_than_base": metrics["better_than_base"]}


def should_train() -> bool:
    count = sum(1 for _ in read_jsonl(config.PROCESSED_DIR / "train.jsonl"))
    last = (read_json(STATE) or {}).get("train_triplets", 0)
    return count >= config.MIN_TRIPLETS_TO_TRAIN and count - last >= config.RETRAIN_EVERY_TRIPLETS


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m model_training")
    parser.add_argument("step", choices=["train", "evaluate", "package", "should-train"])
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.step == "train":
        train()
    elif args.step == "evaluate":
        print(json.dumps(run_evaluation(), indent=2))
    elif args.step == "package":
        print(json.dumps(package()))
    else:
        print("true" if should_train() else "false")


if __name__ == "__main__":
    main()

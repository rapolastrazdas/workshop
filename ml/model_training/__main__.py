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
import shutil
import sys
import tarfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from training_data import config  # noqa: E402
from training_data.jsonl import read_json, read_jsonl, write_json  # noqa: E402

from .evaluate import (  # noqa: E402
    best_checkpoint, better_than_base, clean_negative, evaluate, known_positives, recall_any_at_k, share_over_limit,
)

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
    model.max_seq_length = config.MAX_SEQ_TOKENS  # ilgesni tekstai apkarpomi (NI-25 1)
    LOG.info("Būsenų, ilgesnių nei %d žetonų: %.1f %%", config.MAX_SEQ_TOKENS,
             100 * token_report(model)["share_over_limit"])
    # Neigiamas, kurio tekstas lygus teigiamam ar kitam tos pačios užklausos teisingam atsakymui, mokytų
    # modelį nutolti nuo teisingo teksto. Tokios eilutės naudojamos be neigiamo – kaip (anchor, positive)
    # poros; MNRL neigiamais vis tiek laiko kitus partijos pavyzdžius.
    known = known_positives(rows)
    clean = [r for r in rows if clean_negative(r, known)]
    unclean = [r for r in rows if not clean_negative(r, known)]
    train_sets = {}
    if clean:
        train_sets["triplets"] = Dataset.from_dict({
            "anchor": [r["anchor"]["text"] for r in clean],
            "positive": [r["positive"]["text"] for r in clean],
            "negative": [r["negative"]["text"] for r in clean],
        })
    if unclean:
        train_sets["pairs"] = Dataset.from_dict({
            "anchor": [r["anchor"]["text"] for r in unclean],
            "positive": [r["positive"]["text"] for r in unclean],
        })
    train_sets["sentences"] = Dataset.from_dict({  # NFR-13: sakinys ir panaši būsena iš tų pačių eilučių
        "anchor": [r["sentence"] for r in rows],
        "positive": [r["positive"]["text"] for r in rows],
    })
    LOG.info("Treniravimas: %d tripletų, %d porų be neigiamo (neigiamas – teisingas atsakymas), "
             "%d sakinių porų, %d epochos, partija %d, mokymosi greitis %g", len(clean), len(unclean),
             len(rows), config.TRAIN_EPOCHS, config.TRAIN_BATCH_SIZE, config.TRAIN_LEARNING_RATE)
    loss = losses.MultipleNegativesRankingLoss(model)
    output = config.MODEL_DIR / "current"
    shutil.rmtree(config.MODEL_DIR / "checkpoints", ignore_errors=True)  # tik šio paleidimo epochos
    args = SentenceTransformerTrainingArguments(
        output_dir=str(config.MODEL_DIR / "checkpoints"), num_train_epochs=config.TRAIN_EPOCHS,
        per_device_train_batch_size=config.TRAIN_BATCH_SIZE, learning_rate=config.TRAIN_LEARNING_RATE,
        warmup_ratio=0.1, batch_sampler=BatchSamplers.NO_DUPLICATES, seed=config.SEED,
        save_strategy="epoch", logging_steps=10, report_to="none",
    )
    trainer = SentenceTransformerTrainer(
        model=model, args=args, train_dataset=train_sets, loss={name: loss for name in train_sets},
    )
    trainer.train()
    best = select_best(model)
    if best == "final":
        model.save(str(output))
    else:
        SentenceTransformer(best).save(str(output))
    LOG.info("Suderintas modelis (%s) išsaugotas: %s (%d tripletų)", best, output, len(rows))
    return output


def token_report(model) -> dict:
    """Kiek būsenų (paieškos aibė ir mokymo tekstai) viršija MAX_SEQ_TOKENS (NI-25 1)."""
    texts = corpus() + [r["sentence"] for r in load_data()["train"]]
    lengths = [len(ids) for ids in model.tokenizer(texts, add_special_tokens=True)["input_ids"]]
    return {"max_seq_tokens": config.MAX_SEQ_TOKENS, "texts": len(lengths),
            "share_over_limit": share_over_limit(lengths, config.MAX_SEQ_TOKENS)}


def select_best(final_model) -> str:
    """Kiekvienos epochos modelis įvertinamas validacijos aibėje pagal recall@10 (NI-25 1); pataikymas –
    bet kuris mokymo ar validacijos duomenyse žinomas teisingas atsakymas tai pačiai užklausai."""
    from sentence_transformers import SentenceTransformer

    data, texts = load_data(), corpus()
    validation = data["validation"]
    known = known_positives(data["train"], validation)
    queries = [r["anchor"]["text"] for r in validation]
    targets = [known[q] for q in queries]
    scores = {}
    for path in sorted((config.MODEL_DIR / "checkpoints").glob("checkpoint-*"),
                       key=lambda p: int(p.name.split("-")[-1])):
        scores[str(path)] = recall_any_at_k(encoder(SentenceTransformer(str(path))), queries, targets,
                                            texts, config.RECALL_K)
    scores["final"] = recall_any_at_k(encoder(final_model), queries, targets, texts, config.RECALL_K)
    best = best_checkpoint(scores)
    for path, score in scores.items():
        LOG.info("Validacijos recall@%d: %.3f – %s", config.RECALL_K, score, path)
    LOG.info("Parinktas: %s", best)
    write_json(config.MODEL_DIR / "selection.json", {"validation_recall": scores, "best": best})
    return best


def run_evaluation() -> dict:
    from sentence_transformers import SentenceTransformer

    data, texts = load_data(), corpus()
    tuned_model = SentenceTransformer(str(config.MODEL_DIR / "current"))
    metrics = {
        "base_model": config.BASE_MODEL, "seed": config.SEED,
        "tokens": token_report(tuned_model),
        "selection": read_json(config.MODEL_DIR / "selection.json"),
        "counts": {name: len(rows) for name, rows in data.items()},
        "base": evaluate(encoder(SentenceTransformer(config.BASE_MODEL)), data, texts, config.RECALL_K),
        "tuned": evaluate(encoder(tuned_model), data, texts, config.RECALL_K),
    }
    metrics["better_than_base"] = better_than_base(metrics["base"], metrics["tuned"], config.RECALL_K)
    k = config.RECALL_K
    for name in ("base", "tuned"):
        m = metrics[name]
        LOG.info("%s: recall@%d kombinacijos %.3f (bet kuris teisingas %.3f), rankinės poros %.3f (%s), "
                 "slenkstis %.3f (F1 %.3f)", name, k, m[f"recall@{k}_combos"], m[f"recall@{k}_combos_any"],
                 m[f"recall@{k}_manual"], m[f"recall@{k}_manual_any"],
                 m["threshold"]["threshold"], m["threshold"]["f1"])
    LOG.info("Suderintas geresnis už bazinį: %s", metrics["better_than_base"])
    write_json(config.MODEL_DIR / "current" / "metrics.json", metrics)
    return metrics


def package() -> dict:
    """model.tar.gz ir versija; versija įrašoma į modelio aplanką (NFR-54)."""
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
    LOG.info("Supakuota: %s (%.1f MB), versija %s", archive, archive.stat().st_size / 1e6, version)
    return {"version": version, "archive": str(archive), "better_than_base": metrics["better_than_base"]}


def should_train(force: bool = False) -> bool:
    """Ar verta treniruoti: tripletų bent MIN_TRIPLETS_TO_TRAIN ir (be --force) pagausėjo bent
    RETRAIN_EVERY_TRIPLETS nuo paskutinio karto. Per mažai duomenų – niekada, net su --force."""
    count = sum(1 for _ in read_jsonl(config.PROCESSED_DIR / "train.jsonl"))
    if count < config.MIN_TRIPLETS_TO_TRAIN:
        LOG.warning("Mokymo tripletų %d < %d – treniravimas praleidžiamas", count, config.MIN_TRIPLETS_TO_TRAIN)
        return False
    last = (read_json(STATE) or {}).get("train_triplets", 0)
    if count < last:  # duomenys perkurti (reset-labels) – skaičiuojama nuo nulio
        LOG.info("Tripletų %d < %d paskutinio treniravimo metu – duomenys perkurti, skaičiuojama iš naujo",
                 count, last)
        last = 0
    return force or count - last >= config.RETRAIN_EVERY_TRIPLETS


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m model_training")
    parser.add_argument("step", choices=["train", "evaluate", "package", "should-train"])
    parser.add_argument("--force", action="store_true",
                        help="should-train: nelaukti RETRAIN_EVERY_TRIPLETS naujų tripletų")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.step == "train":
        train()
    elif args.step == "evaluate":
        print(json.dumps(run_evaluation(), indent=2))
    elif args.step == "package":
        print(json.dumps(package()))
    else:
        print("true" if should_train(args.force) else "false")


if __name__ == "__main__":
    main()

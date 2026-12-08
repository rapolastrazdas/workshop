"""Paleidimas iš ml/ aplanko: python -m model_training <train|evaluate|package|report|should-train>.

- train: bazinis BAAI/bge-small-en-v1.5 derinamas su MultipleNegativesRankingLoss
  (tripletai ir pradedančiojo sakinio bei panašios būsenos poros), CPU užtenka;
- evaluate [--champion model.tar.gz]: bazinis, dabartinis išleistas ir naujas modeliai įvertinami
  tais pačiais duomenimis, parenkamas slenkstis, nusprendžiama, ar išleisti (`release`);
- package: modelis ir metrics.json supakuojami į model.tar.gz įkėlimui į GitHub Releases;
- report: vertinimo ir išleidimo patikrų lentelė (Markdown) – workflow santraukai ir išleidimo aprašui;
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
    best_checkpoint, better_than_base, clean_negative, evaluate, evaluation_rows, fmt, known_positives, metric,
    recall_any_at_k, release_decision, share_over_limit,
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
    if best != "final":
        model = SentenceTransformer(best)
        model.max_seq_length = config.MAX_SEQ_TOKENS
    model.save(str(output))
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
    validation = evaluation_rows(data["validation"])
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
        LOG.info("Validacijos recall@%d: %s – %s", config.RECALL_K, fmt(score), path)
    LOG.info("Parinktas: %s", best)
    write_json(config.MODEL_DIR / "selection.json", {"validation_recall": scores, "best": best})
    return best


def sanity(model, dimension: int) -> dict[str, bool]:
    """Ar modelio artefaktas tinkamas serveriui: vektoriai baigtiniai, normuoti, pastovūs (tas pats tekstas –
    tas pats vektorius), dimensija tokia pati kaip bazinio (Qdrant kolekcija), ilgio riba išsaugota (NI-25 1)."""
    import numpy as np

    probe = corpus()[:64] or ["Requires: Whenever a creature dies", "Creates: Sacrifice a creature"]
    first, second = encoder(model)(probe), encoder(model)(probe)
    return {
        "finite": bool(np.isfinite(first).all()),
        "normalized": bool(np.allclose(np.linalg.norm(first, axis=1), 1.0, atol=1e-3)),
        "deterministic": bool(np.allclose(first, second, atol=1e-5)),
        "dimension": first.shape[1] == dimension,
        "max_seq_length": model.max_seq_length == config.MAX_SEQ_TOKENS,
    }


def load_champion(path: Path) -> tuple[Path, str]:
    """Dabartinis išleistas modelis: aplankas arba GitHub Releases model.tar.gz (išpakuojamas saugiai)."""
    path = Path(path)
    if path.is_file():
        target = config.MODEL_DIR / "champion"
        shutil.rmtree(target, ignore_errors=True)
        target.mkdir(parents=True)
        with tarfile.open(path) as tar:
            tar.extractall(target, filter="data")
        path = target / "model"
    version_file = path / "VERSION"
    if not (path / "config.json").exists() or not version_file.exists():
        raise SystemExit(f"Dabartinio modelio aplanke {path} nėra config.json ar VERSION")
    return path, version_file.read_text(encoding="utf-8").strip()


def run_evaluation(champion: Path | None = None) -> dict:
    from sentence_transformers import SentenceTransformer

    data, texts, k = load_data(), corpus(), config.RECALL_K
    tuned_model = SentenceTransformer(str(config.MODEL_DIR / "current"))
    base_model = SentenceTransformer(config.BASE_MODEL)
    metrics = {
        "base_model": config.BASE_MODEL, "seed": config.SEED,
        "tokens": token_report(tuned_model),
        "selection": read_json(config.MODEL_DIR / "selection.json"),
        "counts": {name: len(rows) for name, rows in data.items()},
        "base": evaluate(encoder(base_model), data, texts, k),
        "tuned": evaluate(encoder(tuned_model), data, texts, k),
    }
    champion_metrics = None
    if champion is not None:
        champion_dir, version = load_champion(champion)
        champion_metrics = {"version": version,
                            **evaluate(encoder(SentenceTransformer(str(champion_dir))), data, texts, k)}
        metrics["champion"] = champion_metrics
    else:
        LOG.warning("Dabartinio išleisto modelio nėra – lyginama tik su baziniu")
    dimension = base_model.get_sentence_embedding_dimension()
    metrics["sanity"] = sanity(tuned_model, dimension)
    metrics["better_than_base"] = better_than_base(metrics["base"], metrics["tuned"], k)
    metrics["release"] = release_decision(metrics["base"], metrics["tuned"], k, config.RELEASE_RULES,
                                          champion=champion_metrics, sanity=metrics["sanity"], seed=config.SEED)
    for name in ("base", "champion", "tuned"):
        m = metrics.get(name)
        if m is None:
            continue
        LOG.info("%s: recall@%d kombinacijos %s (bet kuris %s, nematytos %s), rankinės %s (bet kuris %s), "
                 "MRR %s, slenkstis %s (F1 validacijoje %s, teste %s)", m.get("version", name), k,
                 fmt(m[f"recall@{k}_combos"]), fmt(m[f"recall@{k}_combos_any"]),
                 fmt(m[f"recall@{k}_combos_unseen"]), fmt(m[f"recall@{k}_manual"]),
                 fmt(m[f"recall@{k}_manual_any"]), fmt(m["mrr_combos"]), fmt(metric(m, "threshold.threshold")),
                 fmt(metric(m, "threshold.f1")), fmt(metric(m, "threshold.test_f1")))
    for c in metrics["release"]["checks"]:
        LOG.log(logging.INFO if c["passed"] else logging.WARNING, "%s %s: %s",
                "OK " if c["passed"] else "NE ", c["check"], c["detail"])
    LOG.info("Išleisti: %s", metrics["release"]["release"])
    write_json(config.MODEL_DIR / "current" / "metrics.json", metrics)
    return metrics


def report() -> str:
    """Markdown: modelių metrikos greta ir kiekviena išleidimo patikra."""
    m = read_json(config.MODEL_DIR / "current" / "metrics.json")
    if m is None:
        return "Vertinimo nėra."
    k, decision = config.RECALL_K, m.get("release") or {}
    models = [("bazinis", m["base"])]
    if m.get("champion"):
        models.append((f"dabartinis `{m['champion']['version']}`", m["champion"]))
    models.append(("naujas", m["tuned"]))
    rows = [(f"recall@{k} kombinacijos", f"recall@{k}_combos"), (f"recall@{k} rankinės poros", f"recall@{k}_manual"),
            (f"recall@{k} kombinacijos, bet kuris teisingas", f"recall@{k}_combos_any"),
            (f"recall@{k} rankinės, bet kuris teisingas", f"recall@{k}_manual_any"),
            (f"recall@{k} mokyme nematytos užklausos", f"recall@{k}_combos_unseen"),
            ("recall@1 kombinacijos", "recall@1_combos"), ("MRR kombinacijos", "mrr_combos"),
            ("MRR rankinės poros", "mrr_manual"), ("slenkstis", "threshold.threshold"),
            ("slenksčio F1 (validacija)", "threshold.f1"), ("slenksčio F1 (testas)", "threshold.test_f1")]
    lines = [f"Išleidžiamas: **{'taip' if decision.get('release') else 'ne'}**", "",
             "| Metrika | " + " | ".join(name for name, _ in models) + " |", "|---|" + "---:|" * len(models)]
    lines += [f"| {label} | " + " | ".join(fmt(metric(values, path)) for _, values in models) + " |"
              for label, path in rows]
    lines += ["", "| Patikra | | Paaiškinimas |", "|---|---|---|"]
    lines += [f"| {c['check']} | {'✅' if c['passed'] else '❌'} | {c['detail']} |" for c in decision.get("checks", [])]
    return "\n".join(lines)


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
                       "released": bool((metrics.get("release") or {}).get("release")),
                       "champion": (metrics.get("champion") or {}).get("version"),
                       "metrics": {name: {key: value for key, value in metrics[name].items()
                                          if not key.startswith("hits@")}
                                   for name in ("base", "champion", "tuned") if metrics.get(name)}})
    LOG.info("Supakuota: %s (%.1f MB), versija %s", archive, archive.stat().st_size / 1e6, version)
    return {"version": version, "archive": str(archive), "better_than_base": metrics["better_than_base"],
            "release": bool((metrics.get("release") or {}).get("release"))}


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
    parser.add_argument("step", choices=["train", "evaluate", "package", "report", "should-train"])
    parser.add_argument("--force", action="store_true",
                        help="should-train: nelaukti RETRAIN_EVERY_TRIPLETS naujų tripletų")
    parser.add_argument("--champion", type=Path,
                        help="evaluate: dabartinio išleisto modelio model.tar.gz arba aplankas palyginimui")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.step == "train":
        train()
    elif args.step == "evaluate":
        print(json.dumps(run_evaluation(args.champion), indent=2))
    elif args.step == "package":
        print(json.dumps(package()))
    elif args.step == "report":
        print(report())
    else:
        print("true" if should_train(args.force) else "false")


if __name__ == "__main__":
    main()

"""NI-25 modelio derinimo ir vertinimo testai (TS-28)."""

import json
import tarfile

import numpy as np
import pytest

from model_training.evaluate import (
    best_checkpoint, better_than_base, choose_threshold, clean_negative, evaluate, known_positives, recall_any_at_k,
    recall_at_k, share_over_limit, threshold_pairs,
)
from training_data import config


def encoder(vectors: dict):
    def encode(texts):
        rows = np.array([vectors[t] for t in texts], float)
        return rows / np.linalg.norm(rows, axis=1, keepdims=True)
    return encode


VECTORS = {
    "Requires: Whenever a creature dies": [1, 0, 0],
    "Creates: Sacrifice a creature": [0.9, 0.1, 0],
    "Creates: Draw a card": [0, 1, 0],
    "Creates: Gain 1 life": [0, 0, 1],
    "Requires: Whenever you gain life": [0, 0.2, 1],
}
CREATES = [t for t in VECTORS if t.startswith("Creates")]
TRIPLET = {"kind": "dies_or_leaves", "negative_source": "model",
           "anchor": {"text": "Requires: Whenever a creature dies"},
           "positive": {"text": "Creates: Sacrifice a creature"},
           "negative": {"text": "Creates: Draw a card"}}
MANUAL = {"kind": "life", "requires": {"text": "Requires: Whenever you gain life"},
          "creates": {"text": "Creates: Gain 1 life"}}


@pytest.mark.ta("TA-213")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_recall_at_k_counts_hits_in_top_k():
    encode = encoder(VECTORS)
    corpus = ["Creates: Draw a card", "Creates: Gain 1 life"]
    queries = ["Requires: Whenever a creature dies", "Requires: Whenever you gain life"]
    relevant = ["Creates: Sacrifice a creature", "Creates: Draw a card"]
    assert recall_at_k(encode, queries, relevant, corpus, k=1) == 0.5
    assert recall_at_k(encode, queries, relevant, corpus, k=3) == 1.0
    assert recall_at_k(encode, [], [], corpus, k=1) is None


@pytest.mark.ta("TA-213", "TA-216")
@pytest.mark.req("NI-25.2", "NI-25.4", "NFR-29", "NFR-55")
def test_evaluate_reports_combos_manual_by_kind_and_threshold():
    result = evaluate(encoder(VECTORS), {"test": [TRIPLET], "test_manual": [MANUAL], "validation": [TRIPLET]},
                      CREATES, k=1)
    assert result["recall@1_combos"] == 1.0
    assert result["recall@1_manual"] == 1.0
    assert result["recall@1_by_kind"] == {"dies_or_leaves": 1.0, "life": 1.0}
    assert result["recall@1_combos_any"] == 1.0 and result["recall@1_manual_any"] == 1.0
    assert result["threshold"]["f1"] == 1.0


# Ta pati užklausa, du teisingi atsakymai skirtingose eilutėse; antroje eilutėje neigiamas – pirmos teisingas.
SAME_QUERY = [TRIPLET, {**TRIPLET, "positive": {"text": "Creates: Draw a card"},
                        "negative": {"text": "Creates: Sacrifice a creature"}}]


@pytest.mark.ta("TA-213")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_recall_any_counts_any_known_correct_answer():
    encode = encoder(VECTORS)
    query = ["Requires: Whenever a creature dies"]
    corpus = ["Creates: Draw a card", "Creates: Gain 1 life"]
    assert recall_at_k(encode, query, ["Creates: Gain 1 life"], corpus, k=1) == 0.0
    assert recall_any_at_k(encode, query, [{"Creates: Gain 1 life", "Creates: Sacrifice a creature"}],
                           corpus, k=1) == 1.0
    assert recall_any_at_k(encode, [], [], corpus, k=1) is None
    known = known_positives(SAME_QUERY, [MANUAL])
    assert known["Requires: Whenever a creature dies"] == {"Creates: Sacrifice a creature", "Creates: Draw a card"}
    assert known["Requires: Whenever you gain life"] == {"Creates: Gain 1 life"}


@pytest.mark.ta("TA-210")
@pytest.mark.req("NI-25.1")
def test_negative_equal_to_a_correct_answer_is_not_clean():
    known = known_positives(SAME_QUERY)
    assert clean_negative(TRIPLET, known_positives([TRIPLET]))
    assert not clean_negative(SAME_QUERY[0], known)        # neigiamas – kitos eilutės teisingas atsakymas
    same_text = {**TRIPLET, "negative": {"text": TRIPLET["positive"]["text"]}}
    assert not clean_negative(same_text, known_positives([same_text]))   # pažodžiui lygus teigiamam


@pytest.mark.ta("TA-215")
@pytest.mark.req("NI-25.3", "NFR-30")
def test_threshold_never_uses_a_correct_answer_as_negative():
    positives, negatives = threshold_pairs(SAME_QUERY, CREATES, seed=24)
    assert len(positives) == 2 and negatives == []        # abu sunkūs neigiami – teisingi atsakymai
    known = known_positives(SAME_QUERY)
    validation = [TRIPLET, {**TRIPLET, "negative": {"text": "Creates: Gain 1 life"}}]
    _, negatives = threshold_pairs(validation, CREATES, seed=24, known=known)
    assert negatives and all(pair[1] not in known[pair[0]] for pair in negatives)


@pytest.mark.ta("TA-213")
@pytest.mark.req("NI-25.2", "NFR-29")
@pytest.mark.parametrize(("base", "tuned", "expected"), [
    ({"recall@10_combos": 0.4, "recall@10_manual": 0.3}, {"recall@10_combos": 0.5, "recall@10_manual": 0.4}, True),
    ({"recall@10_combos": 0.4, "recall@10_manual": 0.3}, {"recall@10_combos": 0.5, "recall@10_manual": 0.3}, False),
    ({"recall@10_combos": 0.4, "recall@10_manual": 0.3}, {"recall@10_combos": 0.4, "recall@10_manual": 0.9}, False),
    ({"recall@10_combos": 0.4, "recall@10_manual": None}, {"recall@10_combos": 0.5, "recall@10_manual": None}, True),
    ({"recall@10_combos": None}, {"recall@10_combos": None}, False),
])
def test_tuned_model_must_beat_base_on_combos_and_manual_pairs(base, tuned, expected):
    """Jei suderintas nėra griežtai geresnis abiem atvejais, jis neišleidžiamas (diegiamas bazinis)."""
    assert better_than_base(base, tuned, 10) is expected


@pytest.mark.ta("TA-215")
@pytest.mark.req("NI-25.3", "NFR-30")
def test_threshold_uses_hard_and_equal_number_of_random_negatives():
    validation = [TRIPLET, {**TRIPLET, "negative_source": "random"}]
    positives, negatives = threshold_pairs(validation, CREATES, seed=24)
    assert len(positives) == 2
    hard = [pair for pair in negatives if pair[1] == "Creates: Draw a card"]
    assert len(negatives) == 2 and len(hard) >= 1  # 1 patvirtintas sunkus + 1 atsitiktinis
    assert all(pair[1] != "Creates: Sacrifice a creature" for pair in negatives[1:])
    assert threshold_pairs(validation, CREATES, seed=24) == (positives, negatives)


@pytest.mark.ta("TA-215")
@pytest.mark.req("NI-25.3", "NFR-30")
def test_threshold_maximises_f1():
    best = choose_threshold(encoder(VECTORS),
                            [("Requires: Whenever a creature dies", "Creates: Sacrifice a creature")] * 2,
                            [("Requires: Whenever a creature dies", "Creates: Draw a card")] * 2)
    assert best["f1"] == 1.0 and 0 < best["threshold"] <= 0.995
    assert best["positive_pairs"] == 2 and best["negative_pairs"] == 2
    assert choose_threshold(encoder(VECTORS), [], []) is None


@pytest.mark.ta("TA-211")
@pytest.mark.req("NI-25.1")
def test_share_of_states_over_token_limit():
    assert config.MAX_SEQ_TOKENS == 128
    assert share_over_limit([10, 128, 129, 400], 128) == 0.5
    assert share_over_limit([], 128) == 0.0


@pytest.mark.ta("TA-212")
@pytest.mark.req("NI-25.1")
def test_best_epoch_is_chosen_by_validation_recall():
    scores = {"checkpoint-10": 0.31, "checkpoint-20": 0.42, "checkpoint-30": 0.42, "final": 0.40}
    assert best_checkpoint(scores) == "checkpoint-20"  # lygybė – mažiau epochų
    assert best_checkpoint({"checkpoint-10": None, "final": 0.1}) == "final"


@pytest.mark.ta("TA-217")
@pytest.mark.req("NI-25.7", "NFR-46", "NFR-54")
def test_package_writes_version_into_model_and_archive(tmp_path, monkeypatch):
    import model_training.__main__ as cli

    monkeypatch.setattr(config, "MODEL_DIR", tmp_path / "model")
    monkeypatch.setattr(cli, "STATE", tmp_path / "work" / "model_state.json")
    current = config.MODEL_DIR / "current"
    current.mkdir(parents=True)
    (current / "config.json").write_text("{}")
    metrics = {"counts": {"train": 1234}, "base": {}, "tuned": {}, "better_than_base": True}
    (current / "metrics.json").write_text(json.dumps(metrics))

    result = cli.package()
    assert result["version"].startswith("model-") and result["version"].endswith("-t1234")
    assert (current / "VERSION").read_text().strip() == result["version"]
    with tarfile.open(result["archive"]) as tar:
        assert {"model/VERSION", "model/metrics.json"} <= set(tar.getnames())
    state = json.loads(cli.STATE.read_text())
    assert state["version"] == result["version"] and state["train_triplets"] == 1234


def test_training_is_skipped_without_enough_triplets_even_when_forced(tmp_path, monkeypatch):
    import model_training.__main__ as cli

    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path)
    monkeypatch.setattr(cli, "STATE", tmp_path / "model_state.json")
    rows = lambda n: "".join(json.dumps({"id": i}) + "\n" for i in range(n))  # noqa: E731
    (tmp_path / "train.jsonl").write_text(rows(config.MIN_TRIPLETS_TO_TRAIN - 1), encoding="utf-8")
    assert not cli.should_train() and not cli.should_train(force=True)

    (tmp_path / "train.jsonl").write_text(rows(config.MIN_TRIPLETS_TO_TRAIN), encoding="utf-8")
    (tmp_path / "model_state.json").write_text(
        json.dumps({"train_triplets": config.MIN_TRIPLETS_TO_TRAIN}), encoding="utf-8")
    assert not cli.should_train() and cli.should_train(force=True)    # nepagausėjo, bet priverstinai

    big = config.MIN_TRIPLETS_TO_TRAIN + config.RETRAIN_EVERY_TRIPLETS
    (tmp_path / "train.jsonl").write_text(rows(big), encoding="utf-8")
    (tmp_path / "model_state.json").write_text(json.dumps({"train_triplets": big + 5000}), encoding="utf-8")
    assert cli.should_train()                                          # duomenys perkurti – nuo nulio


@pytest.mark.slow
@pytest.mark.ta("TA-210")
@pytest.mark.req("NI-25.1")
def test_training_smoke_with_tiny_model(tmp_path, monkeypatch):
    """Lėtas dūmų testas: tikras MNRL mokymas su mažyčiu modeliu ir 20 tripletų (pytest -m slow)."""
    pytest.importorskip("sentence_transformers")
    import model_training.__main__ as cli
    from training_data.jsonl import write_jsonl

    monkeypatch.setattr(config, "BASE_MODEL", "sentence-transformers/paraphrase-MiniLM-L3-v2")
    monkeypatch.setattr(config, "MODEL_DIR", tmp_path / "model")
    monkeypatch.setattr(config, "PROCESSED_DIR", tmp_path / "processed")
    monkeypatch.setattr(config, "WORK_DIR", tmp_path / "work")
    monkeypatch.setattr(config, "TRAIN_EPOCHS", 1)
    monkeypatch.setattr(config, "MIN_TRIPLETS_TO_TRAIN", 1)
    rows = [{**TRIPLET, "sentence": "I need creatures to die.", "split": "train", "id": str(i),
             "anchor": {"text": f"Requires: Whenever creature number {i} dies"}} for i in range(20)]
    write_jsonl(config.PROCESSED_DIR / "train.jsonl", rows)
    write_jsonl(config.PROCESSED_DIR / "validation.jsonl", rows[:5])
    write_jsonl(config.WORK_DIR / "cards.jsonl", [{"states": [{"kind": "creates", "text": t} for t in CREATES]}])

    output = cli.train()
    assert (output / "config.json").exists()
    selection = json.loads((config.MODEL_DIR / "selection.json").read_text())
    assert selection["best"] in selection["validation_recall"]

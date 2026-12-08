"""NI-25 modelio derinimo ir vertinimo testai (TS-28)."""

import json
import tarfile

import numpy as np
import pytest

from model_training.evaluate import (
    best_checkpoint, better_than_base, choose_threshold, clean_negative, evaluate, known_positives, paired_bootstrap,
    ranks, recall_any_at_k, recall_at_k, release_decision, share_over_limit, threshold_pairs,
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


@pytest.mark.ta("TA-214")
@pytest.mark.req("NI-25.2")
def test_evaluate_excludes_mana_only_requirements_from_all_metrics():
    mixed_text = "Requires: {1}, Sacrifice a creature"
    mixed = {**TRIPLET, "kind": "mana", "anchor": {"text": mixed_text}}
    encode = encoder({**VECTORS, mixed_text: VECTORS[TRIPLET["anchor"]["text"]]})
    data = {"test": [TRIPLET, mixed], "test_manual": [MANUAL], "validation": [TRIPLET]}
    expected = evaluate(encode, data, CREATES, k=1)
    assert expected["recall@1_by_kind_n"] == {"dies_or_leaves": 1, "life": 1, "mana": 1}

    pure_cost = {**TRIPLET, "kind": "mana", "anchor": {"text": "Requires: {1}, {T}"}}
    casting = {**TRIPLET, "kind": "mana", "anchor": {"text": "Requires: casting an artifact spell with mana cost {R}"}}
    manual = {**MANUAL, "kind": "mana", "requires": {"text": "Requires: {R}"}}
    assert evaluate(encode, {
        "test": [*data["test"], pure_cost],
        "validation": [*data["validation"], casting],
        "test_manual": [*data["test_manual"], manual],
    }, CREATES, k=1) == expected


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


# --- Išleidimo vartai: naujas modelis turi pralenkti ir bazinį, ir dabartinį išleistą (TA-232, TA-233) ---

RULES = {"min_test_queries": 10, "primary": "combos", "min_gain": 0.01, "max_p": 0.10,
         "tolerance": {"recall@10_manual": 0.04, "threshold.test_f1": 0.03},
         "min_kind_queries": 10, "kind_tolerance": 0.10}


def scored(hits: list[int], manual: float = 0.5, f1: float = 0.8, by_kind: dict | None = None) -> dict:
    """Vertinimo rezultatas su žinomais kiekvienos užklausos pataikymais."""
    return {"recall@10_combos": sum(hits) / len(hits), "recall@10_manual": manual,
            "threshold": {"threshold": 0.7, "f1": f1, "test_f1": f1},
            "recall@10_by_kind": by_kind or {"tokens": 0.5}, "recall@10_by_kind_n": {"tokens": len(hits)},
            "hits@10": {"combos": hits, "manual": []}}


BASE = scored([0] * 70 + [1] * 30, manual=0.3)
CHAMPION = {"version": "model-20261205-1417-t1180", **scored([0] * 60 + [1] * 40)}


def checks(decision: dict) -> dict[str, bool]:
    return {c["check"]: c["passed"] for c in decision["checks"]}


@pytest.mark.ta("TA-232")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_paired_bootstrap_detects_real_improvement_but_not_noise():
    old = [0] * 60 + [1] * 40
    clear = paired_bootstrap(old, [0] * 45 + [1] * 55)            # +15 užklausų iš 100
    assert clear["diff"] == 0.15 and clear["p"] < 0.01 and clear["ci90"][0] > 0
    noise = paired_bootstrap(old, [0] * 59 + [1] * 41)            # +1 užklausa – atsitiktinumas
    assert noise["diff"] == 0.01 and noise["p"] > 0.10
    assert paired_bootstrap(old, old)["p"] == 1.0                  # tas pats modelis – ne geresnis
    assert paired_bootstrap([], []) is None and paired_bootstrap([1], [1, 0]) is None


@pytest.mark.ta("TA-232")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_model_is_released_only_when_clearly_better_than_the_current_one():
    better = scored([0] * 45 + [1] * 55)
    decision = release_decision(BASE, better, 10, RULES, champion=CHAMPION)
    assert decision["release"] and decision["champion"] == CHAMPION["version"]
    assert checks(decision)["beats_champion"] and checks(decision)["better_than_base"]

    slightly = scored([0] * 59 + [1] * 41)                          # geresnis už bazinį, bet ne už dabartinį
    decision = release_decision(BASE, slightly, 10, RULES, champion=CHAMPION)
    assert not decision["release"] and checks(decision) == {**checks(decision), "beats_champion": False}
    assert checks(decision)["better_than_base"]

    worse = scored([0] * 65 + [1] * 35)
    assert not release_decision(BASE, worse, 10, RULES, champion=CHAMPION)["release"]
    # Be dabartinio modelio (pirmas išleidimas) užtenka pralenkti bazinį.
    assert release_decision(BASE, slightly, 10, RULES)["release"]


@pytest.mark.ta("TA-232")
@pytest.mark.req("NI-25.2", "NI-25.4", "NFR-29")
def test_release_is_blocked_by_regressions_small_test_set_and_broken_artifact():
    better = [0] * 45 + [1] * 55
    manual_drop = scored(better, manual=0.40)                       # dabartinis 0.50, leidžiama -0.04
    assert checks(release_decision(BASE, manual_drop, 10, RULES, champion=CHAMPION))[
        "no_regression:recall@10_manual"] is False
    f1_drop = scored(better, f1=0.70)
    assert not release_decision(BASE, f1_drop, 10, RULES, champion=CHAMPION)["release"]
    kind_drop = scored(better, by_kind={"tokens": 0.30})            # 100 užklausų rūšis nukrito 0.20
    decision = release_decision(BASE, kind_drop, 10, RULES, champion=CHAMPION)
    assert not checks(decision)["no_regression:by_kind"] and "tokens" in decision["checks"][-1]["detail"]

    tiny = {**RULES, "min_test_queries": 500}
    assert not checks(release_decision(BASE, scored(better), 10, tiny, champion=CHAMPION))["test_size"]
    broken = release_decision(BASE, scored(better), 10, RULES, champion=CHAMPION,
                              sanity={"finite": True, "dimension": False})
    assert not broken["release"] and checks(broken)["sanity:dimension"] is False


@pytest.mark.ta("TA-233")
@pytest.mark.req("NI-25.2", "NI-25.4", "NFR-55")
def test_evaluation_reports_mrr_unseen_queries_test_threshold_and_hits():
    seen = {**TRIPLET, "anchor": {"text": "Requires: Whenever you gain life"}, "kind": "life",
            "positive": {"text": "Creates: Gain 1 life"}}
    data = {"train": [seen], "test": [TRIPLET, seen], "test_manual": [MANUAL], "validation": [TRIPLET]}
    result = evaluate(encoder(VECTORS), data, CREATES, k=1)
    assert result["hits@1"] == {"combos": [1, 1], "combos_any": [1, 1], "manual": [1]}
    assert result["unseen_queries"] == 1 and result["recall@1_combos_unseen"] == 1.0   # tik TRIPLET
    assert result["mrr_combos"] == 1.0 and result["mrr_manual"] == 1.0
    assert result["recall@1_by_kind_n"] == {"dies_or_leaves": 1, "life": 2}
    # Slenkstis parinktas validacijoje (tik TRIPLET); teste „gain life“ pora jo nepasiekia: F1 = 2/3.
    assert result["threshold"]["f1"] == 1.0 and result["threshold"]["test_f1"] == 0.6667


@pytest.mark.ta("TA-233")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_ranks_count_ties_against_the_model():
    encode = encoder(VECTORS)
    corpus = ["Creates: Draw a card", "Creates: Gain 1 life"]       # abu statmeni užklausai – lygūs balai
    assert ranks(encode, ["Requires: Whenever a creature dies"], [{"Creates: Gain 1 life"}], corpus) == [2]
    assert ranks(encode, ["Requires: Whenever a creature dies"], [{"Creates: Sacrifice a creature"}],
                 corpus) == [1]


@pytest.mark.ta("TA-233")
@pytest.mark.req("NI-25.1", "NFR-29")
def test_sanity_checks_catch_unnormalized_or_wrong_size_vectors(monkeypatch):
    import model_training.__main__ as cli

    class Model:
        max_seq_length = config.MAX_SEQ_TOKENS

        def __init__(self, vectors):
            self.vectors = np.asarray(vectors, float)

        def encode(self, texts, **_):
            return self.vectors[:len(texts)]

    monkeypatch.setattr(cli, "corpus", lambda: ["a", "b"])
    assert all(cli.sanity(Model([[1, 0, 0], [0, 1, 0]]), 3).values())
    result = cli.sanity(Model([[2, 0], [0, 1]]), 3)
    assert not result["normalized"] and not result["dimension"] and result["finite"]


@pytest.mark.ta("TA-232")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_champion_archive_is_unpacked_and_compared_in_report(tmp_path, monkeypatch):
    import model_training.__main__ as cli

    monkeypatch.setattr(config, "MODEL_DIR", tmp_path / "model")
    source = tmp_path / "src" / "model"
    source.mkdir(parents=True)
    (source / "config.json").write_text("{}")
    (source / "VERSION").write_text(CHAMPION["version"] + "\n")
    archive = tmp_path / "model.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        tar.add(source, arcname="model")
    path, version = cli.load_champion(archive)
    assert version == CHAMPION["version"] and (path / "config.json").exists()

    tuned = scored([0] * 45 + [1] * 55)
    metrics = {"base": BASE, "champion": CHAMPION, "tuned": tuned,
               "release": release_decision(BASE, tuned, 10, RULES, champion=CHAMPION)}
    (config.MODEL_DIR / "current").mkdir(parents=True)
    (config.MODEL_DIR / "current" / "metrics.json").write_text(json.dumps(metrics))
    text = cli.report()
    assert text.startswith("Išleidžiamas: **taip**")
    assert f"dabartinis `{CHAMPION['version']}`" in text and "| beats_champion | ✅ |" in text
    assert "| recall@10 kombinacijos | 0.300 | 0.400 | 0.550 |" in text


@pytest.mark.ta("TA-232")
@pytest.mark.req("NI-25.2", "NFR-29")
def test_champion_comparison_uses_configured_primary_metric():
    """Numatytai lyginama pagal „bet kuris teisingas“: griežto recall skirtumas – viena užklausa (triukšmas)."""
    def model(strict, any_hits):
        return {**scored(strict), "recall@10_combos_any": sum(any_hits) / len(any_hits),
                "hits@10": {"combos": strict, "combos_any": any_hits, "manual": []}}
    champion = {"version": "model-a", **model([0] * 96 + [1] * 4, [0] * 78 + [1] * 22)}
    tuned = model([0] * 95 + [1] * 5, [0] * 67 + [1] * 33)
    strict_rules = RULES
    any_rules = {**RULES, "primary": "combos_any"}
    assert not checks(release_decision(BASE, tuned, 10, strict_rules, champion=champion))["beats_champion"]
    decision = release_decision(BASE, tuned, 10, any_rules, champion=champion)
    beats = next(c for c in decision["checks"] if c["check"] == "beats_champion")
    assert beats["passed"] and beats["detail"].startswith("recall@10_combos_any 0.220 → 0.330")
    assert config.RELEASE_RULES["primary"] == "combos_any"

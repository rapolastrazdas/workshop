import numpy as np

from model_training.evaluate import choose_threshold, evaluate, recall_at_k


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


def test_recall_at_k_counts_hits_in_top_k():
    encode = encoder(VECTORS)
    corpus = ["Creates: Draw a card", "Creates: Gain 1 life"]
    queries = ["Requires: Whenever a creature dies", "Requires: Whenever you gain life"]
    relevant = ["Creates: Sacrifice a creature", "Creates: Draw a card"]
    assert recall_at_k(encode, queries, relevant, corpus, k=1) == 0.5
    assert recall_at_k(encode, queries, relevant, corpus, k=3) == 1.0
    assert recall_at_k(encode, [], [], corpus, k=1) is None


def test_threshold_separates_positive_and_negative_pairs():
    encode = encoder(VECTORS)
    best = choose_threshold(encode, ["Requires: Whenever a creature dies"] * 2,
                            ["Creates: Sacrifice a creature"] * 2, ["Creates: Draw a card"] * 2)
    assert best["f1"] == 1.0 and 0 < best["threshold"] <= 0.995


def test_evaluate_reports_combos_manual_and_threshold():
    encode = encoder(VECTORS)
    triplet = {"kind": "dies_or_leaves", "anchor": {"text": "Requires: Whenever a creature dies"},
               "positive": {"text": "Creates: Sacrifice a creature"},
               "negative": {"text": "Creates: Draw a card"}}
    manual = {"kind": "life", "requires": {"text": "Requires: Whenever you gain life"},
              "creates": {"text": "Creates: Gain 1 life"}}
    result = evaluate(encode, {"test": [triplet], "test_manual": [manual], "validation": [triplet]},
                      [t for t in VECTORS if t.startswith("Creates")], k=1)
    assert result["recall@1_combos"] == 1.0
    assert result["recall@1_manual"] == 1.0
    assert result["threshold"]["f1"] == 1.0
    assert result["recall@1_by_kind"] == {"dies_or_leaves": 1.0, "life": 1.0}

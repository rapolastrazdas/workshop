"""Vertinimas: recall@10 testavimo aibėje ir sinergijos slenkstis validacijos aibėje.

recall@10 – dalis ankerinių (reikalaujamų) būsenų, kurioms tikroji kuriama būsena patenka tarp
10 artimiausių visų kombinacijų kortų kuriamų būsenų. Skaičiuojama atskirai kombinacijų
tripletams ir rankiniu būdu pažymėtoms poroms.
"""

import numpy as np


def recall_at_k(encode, queries: list[str], relevant: list[str], corpus: list[str], k: int) -> float | None:
    if not queries:
        return None
    texts = sorted(set(corpus) | set(relevant))
    position = {text: i for i, text in enumerate(texts)}
    corpus_vectors = np.asarray(encode(texts))
    query_vectors = np.asarray(encode(queries))
    scores = query_vectors @ corpus_vectors.T
    top = np.argsort(-scores, axis=1)[:, :k]
    hits = [position[target] in row for target, row in zip(relevant, top, strict=True)]
    return float(np.mean(hits))


def choose_threshold(encode, anchors: list[str], positives: list[str], negatives: list[str]) -> dict | None:
    """Slenkstis, kuriam F1 tarp teigiamų ir neigiamų porų didžiausias."""
    if not anchors:
        return None
    a, p, n = (np.asarray(encode(texts)) for texts in (anchors, positives, negatives))
    pos, neg = np.sum(a * p, axis=1), np.sum(a * n, axis=1)
    best = {"threshold": 0.5, "f1": -1.0}
    for threshold in np.unique(np.concatenate([pos, neg])):
        tp, fp = float(np.sum(pos >= threshold)), float(np.sum(neg >= threshold))
        fn = len(pos) - tp
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        if f1 > best["f1"]:
            best = {"threshold": round(float(threshold), 4), "f1": round(f1, 4)}
    return best


def recall_by_kind(encode, rows: list[dict], query, target, corpus: list[str], k: int) -> dict:
    """recall@k atskirai kiekvienai sąveikos rūšiai – NI-25: kurias rūšis modelis atpažįsta prastai."""
    kinds = sorted({row["kind"] for row in rows})
    return {kind: recall_at_k(encode, [query(r) for r in rows if r["kind"] == kind],
                              [target(r) for r in rows if r["kind"] == kind], corpus, k) for kind in kinds}


def evaluate(encode, data: dict, corpus: list[str], k: int) -> dict:
    test, manual, validation = data["test"], data["test_manual"], data["validation"]
    return {
        f"recall@{k}_by_kind": recall_by_kind(
            encode, test + [{"kind": r["kind"], "anchor": r["requires"], "positive": r["creates"]} for r in manual],
            lambda r: r["anchor"]["text"], lambda r: r["positive"]["text"], corpus, k),
        f"recall@{k}_combos": recall_at_k(encode, [r["anchor"]["text"] for r in test],
                                          [r["positive"]["text"] for r in test], corpus, k),
        f"recall@{k}_manual": recall_at_k(encode, [r["requires"]["text"] for r in manual],
                                          [r["creates"]["text"] for r in manual], corpus, k),
        "threshold": choose_threshold(encode, [r["anchor"]["text"] for r in validation],
                                      [r["positive"]["text"] for r in validation],
                                      [r["negative"]["text"] for r in validation]),
    }

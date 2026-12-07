"""Vertinimas: recall@10 testavimo aibėje ir sinergijos slenkstis validacijos aibėje.

recall@10 – dalis ankerinių (reikalaujamų) būsenų, kurioms tikroji kuriama būsena patenka tarp
10 artimiausių visų kombinacijų kortų kuriamų būsenų. Skaičiuojama atskirai kombinacijų
tripletams ir rankiniu būdu pažymėtoms poroms.
"""

import random
from collections import defaultdict

import numpy as np


def known_positives(*row_sets: list[dict]) -> dict[str, set[str]]:
    """Visi žinomi teisingi atsakymai (kuriamų būsenų tekstai) kiekvienam reikalaujamos būsenos tekstui.

    Daug kortų turi pažodžiui vienodas būsenas („When this card enters“), todėl vienai užklausai
    duomenyse būna keli teisingi atsakymai. Eilutės – tripletai (anchor/positive) arba rankinės
    poros (requires/creates)."""
    known: dict[str, set[str]] = defaultdict(set)
    for rows in row_sets:
        for row in rows:
            if "anchor" in row:
                known[row["anchor"]["text"]].add(row["positive"]["text"])
            else:
                known[row["requires"]["text"]].add(row["creates"]["text"])
    return known


def clean_negative(row: dict, known: dict[str, set[str]]) -> bool:
    """Ar tripleto neigiamas pavyzdys tikrai neigiamas: jo tekstas nesutampa su teisingu atsakymu ir
    nėra žinomas teisingas atsakymas tai pačiai užklausai (`mine` kandidatus atmeta pagal kortą,
    ne pagal tekstą, todėl neigiamas kartais pažodžiui lygus teigiamam)."""
    negative = row["negative"]["text"]
    return negative != row["positive"]["text"] and negative not in known.get(row["anchor"]["text"], ())


def recall_any_at_k(encode, queries: list[str], relevant: list[set[str]], corpus: list[str],
                    k: int) -> float | None:
    """Dalis užklausų, kurių bent vienas teisingas atsakymas patenka tarp k artimiausių."""
    if not queries:
        return None
    texts = sorted(set(corpus).union(*relevant))
    position = {text: i for i, text in enumerate(texts)}
    corpus_vectors = np.asarray(encode(texts))
    query_vectors = np.asarray(encode(queries))
    scores = query_vectors @ corpus_vectors.T
    top = np.argsort(-scores, axis=1)[:, :k]
    hits = [any(position[target] in row for target in targets) for targets, row in zip(relevant, top, strict=True)]
    return float(np.mean(hits))


def recall_at_k(encode, queries: list[str], relevant: list[str], corpus: list[str], k: int) -> float | None:
    """Griežtas recall@k: kiekviena užklausa turi vieną teisingą atsakymą (tos pačios eilutės)."""
    return recall_any_at_k(encode, queries, [{target} for target in relevant], corpus, k)


def choose_threshold(encode, positive_pairs: list[tuple[str, str]],
                     negative_pairs: list[tuple[str, str]]) -> dict | None:
    """Slenkstis, kuriam F1 tarp teigiamų ir neigiamų būsenų porų didžiausias (NFR-30)."""
    if not positive_pairs:
        return None

    def similarities(pairs):
        if not pairs:
            return np.zeros(0)
        a = np.asarray(encode([x for x, _ in pairs]))
        b = np.asarray(encode([y for _, y in pairs]))
        return np.sum(a * b, axis=1)

    pos, neg = similarities(positive_pairs), similarities(negative_pairs)
    best = {"threshold": 0.5, "f1": -1.0}
    for threshold in np.unique(np.concatenate([pos, neg])):
        tp, fp = float(np.sum(pos >= threshold)), float(np.sum(neg >= threshold))
        fn = len(pos) - tp
        f1 = 2 * tp / (2 * tp + fp + fn) if tp else 0.0
        if f1 > best["f1"]:
            best = {"threshold": round(float(threshold), 4), "f1": round(f1, 4)}
    return {**best, "positive_pairs": len(pos), "negative_pairs": len(neg)}


def threshold_pairs(validation: list[dict], corpus: list[str], seed: int,
                    known: dict[str, set[str]] | None = None):
    """NFR-30: teigiami – LLM susietos būsenų poros; neigiami – patvirtinti sunkūs nepanašūs
    ir tiek pat atsitiktinių kuriamų būsenų. Neigiamu nelaikomas joks tai užklausai žinomas
    teisingas atsakymas (`known`; numatytai – iš pačios validacijos aibės)."""
    known = known if known is not None else known_positives(validation)
    rng = random.Random(seed)
    positives = [(r["anchor"]["text"], r["positive"]["text"]) for r in validation]
    hard = [(r["anchor"]["text"], r["negative"]["text"]) for r in validation
            if r.get("negative_source") == "model" and clean_negative(r, known)]
    rows = list(validation)
    rng.shuffle(rows)
    randoms = []
    for row in rows[:len(hard)]:
        correct = known.get(row["anchor"]["text"], set()) | {row["positive"]["text"]}
        options = [text for text in corpus if text not in correct]
        if options:
            randoms.append((row["anchor"]["text"], rng.choice(options)))
    return positives, hard + randoms


def better_than_base(base: dict, tuned: dict, k: int) -> bool:
    """NI-25 2, NFR-29: suderintas modelis turi būti geresnis atskirai kombinacijoms ir rankinėms poroms."""
    for key in (f"recall@{k}_combos", f"recall@{k}_manual"):
        if base.get(key) is None or tuned.get(key) is None:
            continue  # rankinių porų gali nebūti
        if tuned[key] <= base[key]:
            return False
    return tuned.get(f"recall@{k}_combos") is not None


def share_over_limit(lengths: list[int], limit: int) -> float:
    """Kokia būsenų dalis viršija didžiausią ilgį žetonais (NI-25 1)."""
    return round(sum(length > limit for length in lengths) / len(lengths), 4) if lengths else 0.0


def best_checkpoint(scores: dict[str, float | None]) -> str:
    """Geriausias kandidatas pagal validacijos recall@10; lygių atveju – mažiau epochų (pirmas)."""
    ranked = [(score if score is not None else -1.0, -index, name)
              for index, (name, score) in enumerate(scores.items())]
    return max(ranked)[2]


def recall_by_kind(encode, rows: list[dict], query, target, corpus: list[str], k: int) -> dict:
    """recall@k atskirai kiekvienai sąveikos rūšiai – NI-25: kurias rūšis modelis atpažįsta prastai."""
    kinds = sorted({row["kind"] for row in rows})
    return {kind: recall_at_k(encode, [query(r) for r in rows if r["kind"] == kind],
                              [target(r) for r in rows if r["kind"] == kind], corpus, k) for kind in kinds}


def evaluate(encode, data: dict, corpus: list[str], k: int, seed: int = 24) -> dict:
    """recall@k (griežtas ir „bet kuris teisingas“) testavimo aibėje ir slenkstis validacijos aibėje.

    `_any` metrikose pataikymas – bet kuris duomenyse žinomas teisingas atsakymas tai pačiai
    užklausai (iš visų aibių; tai tik vertinimas, mokymui šios žymės nenaudojamos)."""
    train, test, manual, validation = data.get("train", []), data["test"], data["test_manual"], data["validation"]
    positives, negatives = threshold_pairs(validation, corpus, seed, known_positives(train, validation))
    known = known_positives(train, validation, test, manual)
    return {
        f"recall@{k}_by_kind": recall_by_kind(
            encode, test + [{"kind": r["kind"], "anchor": r["requires"], "positive": r["creates"]} for r in manual],
            lambda r: r["anchor"]["text"], lambda r: r["positive"]["text"], corpus, k),
        f"recall@{k}_combos": recall_at_k(encode, [r["anchor"]["text"] for r in test],
                                          [r["positive"]["text"] for r in test], corpus, k),
        f"recall@{k}_manual": recall_at_k(encode, [r["requires"]["text"] for r in manual],
                                          [r["creates"]["text"] for r in manual], corpus, k),
        f"recall@{k}_combos_any": recall_any_at_k(encode, [r["anchor"]["text"] for r in test],
                                                  [known[r["anchor"]["text"]] for r in test], corpus, k),
        f"recall@{k}_manual_any": recall_any_at_k(encode, [r["requires"]["text"] for r in manual],
                                                  [known[r["requires"]["text"]] for r in manual], corpus, k),
        "threshold": choose_threshold(encode, positives, negatives),
    }

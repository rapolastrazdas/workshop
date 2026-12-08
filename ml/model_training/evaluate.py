"""Vertinimas: recall@10 testavimo aibėje, sinergijos slenkstis ir išleidimo vartai.

recall@10 – dalis ankerinių (reikalaujamų) būsenų, kurioms tikroji kuriama būsena patenka tarp
10 artimiausių visų kombinacijų kortų kuriamų būsenų. Skaičiuojama atskirai kombinacijų
tripletams ir rankiniu būdu pažymėtoms poroms. Be jo – MRR, recall@1, recall užklausoms, kurių
mokymo aibėje nebuvo, ir slenksčio F1 testavimo aibėje (slenkstis parenkamas validacijos aibėje).

Išleidimo vartai (`release_decision`): naujas modelis išleidžiamas tik jei jis geresnis už bazinį
(NFR-29) ir statistiškai patikimai geresnis už dabartinį išleistą modelį, o kitos metrikos ir
sąveikų rūšys nesuprastėja daugiau nei leidžiama.
"""

import math
import random
from collections import Counter, defaultdict

import numpy as np

from training_data.sources import is_mana_requirement


def evaluation_rows(rows: list[dict], query_field: str = "anchor") -> list[dict]:
    """NI-25.2: grynai manos ryšiai vertinami taisyklėmis ir į modelio metrikas nepatenka."""
    return [row for row in rows if not is_mana_requirement(row[query_field]["text"])]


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


def cached(encode):
    """Koduotuvas, kuris kiekvieną tekstą koduoja vieną kartą (paieškos aibė naudojama daug kartų)."""
    cache: dict[str, np.ndarray] = {}

    def wrapped(texts):
        texts = list(texts)
        missing = [t for t in dict.fromkeys(texts) if t not in cache]
        if missing:
            for text, vector in zip(missing, np.asarray(encode(missing)), strict=True):
                cache[text] = vector
        return np.stack([cache[t] for t in texts]) if texts else np.zeros((0, 0))
    return wrapped


def ranks(encode, queries: list[str], relevant: list[set[str]], corpus: list[str]) -> list[int]:
    """Aukščiausiai įvertinto teisingo atsakymo vieta (nuo 1) kiekvienai užklausai. Lygūs balai su
    neteisingais tekstais skaičiuojami prieš modelį (griežtas vertinimas, nepriklauso nuo rikiavimo)."""
    if not queries:
        return []
    texts = sorted(set(corpus).union(*relevant))
    position = {text: i for i, text in enumerate(texts)}
    scores = np.asarray(encode(queries)) @ np.asarray(encode(texts)).T
    result = []
    for row, targets in zip(scores, relevant, strict=True):
        best = max(row[position[target]] for target in targets)
        wrong = np.ones(len(texts), bool)
        wrong[[position[target] for target in targets]] = False
        result.append(int(np.sum(row[wrong] >= best)) + 1)
    return result


def hit_rate(ranked: list[int], k: int) -> float | None:
    return float(np.mean([rank <= k for rank in ranked])) if ranked else None


def mean_reciprocal_rank(ranked: list[int]) -> float | None:
    return round(float(np.mean([1 / rank for rank in ranked])), 4) if ranked else None


def recall_any_at_k(encode, queries: list[str], relevant: list[set[str]], corpus: list[str],
                    k: int) -> float | None:
    """Dalis užklausų, kurių bent vienas teisingas atsakymas patenka tarp k artimiausių."""
    return hit_rate(ranks(encode, queries, relevant, corpus), k)


def recall_at_k(encode, queries: list[str], relevant: list[str], corpus: list[str], k: int) -> float | None:
    """Griežtas recall@k: kiekviena užklausa turi vieną teisingą atsakymą (tos pačios eilutės)."""
    return recall_any_at_k(encode, queries, [{target} for target in relevant], corpus, k)


def _similarities(encode, pairs: list[tuple[str, str]]) -> np.ndarray:
    if not pairs:
        return np.zeros(0)
    a = np.asarray(encode([x for x, _ in pairs]))
    b = np.asarray(encode([y for _, y in pairs]))
    return np.sum(a * b, axis=1)


def _f1(pos: np.ndarray, neg: np.ndarray, threshold: float) -> float:
    tp, fp = float(np.sum(pos >= threshold)), float(np.sum(neg >= threshold))
    fn = len(pos) - tp
    return 2 * tp / (2 * tp + fp + fn) if tp else 0.0


def choose_threshold(encode, positive_pairs: list[tuple[str, str]],
                     negative_pairs: list[tuple[str, str]]) -> dict | None:
    """Slenkstis, kuriam F1 tarp teigiamų ir neigiamų būsenų porų didžiausias (NFR-30)."""
    if not positive_pairs:
        return None
    pos, neg = _similarities(encode, positive_pairs), _similarities(encode, negative_pairs)
    best = {"threshold": 0.5, "f1": -1.0}
    for threshold in np.unique(np.concatenate([pos, neg])):
        f1 = _f1(pos, neg, threshold)
        if f1 > best["f1"]:
            # Žemyn, ne round(): suapvalinus aukštyn ribinė pora atsidurtų žemiau slenksčio.
            best = {"threshold": math.floor(float(threshold) * 1e4) / 1e4, "f1": round(f1, 4)}
    return {**best, "positive_pairs": len(pos), "negative_pairs": len(neg)}


def f1_at_threshold(encode, positive_pairs: list[tuple[str, str]], negative_pairs: list[tuple[str, str]],
                    threshold: float) -> float | None:
    """F1 su jau parinktu slenksčiu kitoje aibėje – ar slenkstis tinka ne tik tai aibei, kurioje parinktas."""
    if not positive_pairs:
        return None
    return round(_f1(_similarities(encode, positive_pairs), _similarities(encode, negative_pairs), threshold), 4)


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
    """recall@k (griežtas ir „bet kuris teisingas“), MRR ir slenkstis.

    `_any` metrikose pataikymas – bet kuris duomenyse žinomas teisingas atsakymas tai pačiai
    užklausai (iš visų aibių; tai tik vertinimas, mokymui šios žymės nenaudojamos).
    `_unseen` – tik testo užklausos, kurių tekstas mokymo aibėje nepasitaiko (be „išmoktų“ užklausų).
    `hits@k` – kiekvienos testo užklausos pataikymas (0/1), modelių poriniam palyginimui."""
    encode = cached(encode)
    train = data.get("train", [])
    test = evaluation_rows(data["test"])
    manual = evaluation_rows(data["test_manual"], "requires")
    validation = evaluation_rows(data["validation"])
    positives, negatives = threshold_pairs(validation, corpus, seed, known_positives(train, validation))
    known = known_positives(train, validation, test, manual)
    combo_queries = [r["anchor"]["text"] for r in test]
    manual_queries = [r["requires"]["text"] for r in manual]
    combo_ranks = ranks(encode, combo_queries, [{r["positive"]["text"]} for r in test], corpus)
    combo_any_ranks = ranks(encode, combo_queries, [known[q] for q in combo_queries], corpus)
    manual_ranks = ranks(encode, manual_queries, [{r["creates"]["text"]} for r in manual], corpus)
    seen = {r["anchor"]["text"] for r in train}
    unseen = [rank for query, rank in zip(combo_queries, combo_ranks, strict=True) if query not in seen]
    kind_rows = test + [{"kind": r["kind"], "anchor": r["requires"], "positive": r["creates"]} for r in manual]
    threshold = choose_threshold(encode, positives, negatives)
    if threshold is not None:
        test_pos, test_neg = threshold_pairs(test, corpus, seed, known_positives(train, validation, test))
        threshold["test_f1"] = f1_at_threshold(encode, test_pos, test_neg, threshold["threshold"])
    return {
        f"recall@{k}_by_kind": recall_by_kind(encode, kind_rows, lambda r: r["anchor"]["text"],
                                              lambda r: r["positive"]["text"], corpus, k),
        f"recall@{k}_by_kind_n": dict(sorted(Counter(r["kind"] for r in kind_rows).items())),
        f"recall@{k}_combos": hit_rate(combo_ranks, k),
        f"recall@{k}_manual": hit_rate(manual_ranks, k),
        f"recall@{k}_combos_any": hit_rate(combo_any_ranks, k),
        f"recall@{k}_manual_any": recall_any_at_k(encode, manual_queries, [known[q] for q in manual_queries],
                                                  corpus, k),
        f"recall@{k}_combos_unseen": hit_rate(unseen, k),
        "unseen_queries": len(unseen),
        "recall@1_combos": hit_rate(combo_ranks, 1),
        "mrr_combos": mean_reciprocal_rank(combo_ranks),
        "mrr_manual": mean_reciprocal_rank(manual_ranks),
        "threshold": threshold,
        f"hits@{k}": {"combos": [int(rank <= k) for rank in combo_ranks],
                      "combos_any": [int(rank <= k) for rank in combo_any_ranks],
                      "manual": [int(rank <= k) for rank in manual_ranks]},
    }


# --- Išleidimo vartai ---

def metric(metrics: dict | None, path: str):
    """Metrika pagal kelią su taškais, pvz., „threshold.test_f1“; nėra – None."""
    value = metrics
    for part in path.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    return value


def fmt(value) -> str:
    return "–" if value is None else f"{value:.3f}"


def paired_bootstrap(old: list[int], new: list[int], seed: int = 24, rounds: int = 10_000) -> dict | None:
    """Porinis bootstrap tų pačių užklausų pataikymams: vidutinis skirtumas (new − old), 90 % pasikliautinasis
    intervalas ir vienpusė p reikšmė – tikimybė, kad naujas modelis iš tikrųjų nėra geresnis."""
    if not old or len(old) != len(new):
        return None
    diff = np.asarray(new, float) - np.asarray(old, float)
    rng = np.random.default_rng(seed)
    means = np.concatenate([diff[rng.integers(0, len(diff), size=(min(1000, rounds - done), len(diff)))].mean(axis=1)
                            for done in range(0, rounds, 1000)])
    return {"diff": round(float(diff.mean()), 4),
            "ci90": [round(float(np.quantile(means, 0.05)), 4), round(float(np.quantile(means, 0.95)), 4)],
            "p": round(float(np.mean(means <= 0)), 4), "queries": len(diff)}


def release_decision(base: dict, tuned: dict, k: int, rules: dict, champion: dict | None = None,
                     sanity: dict[str, bool] | None = None, seed: int = 24) -> dict:
    """Ar išleisti naują modelį. Visos patikros turi praeiti:

    - testo aibėje pakankamai užklausų, modelio artefaktas tvarkingas (`sanity`);
    - geresnis už bazinį (NFR-29, griežtas recall kombinacijoms ir rankinėms poroms);
    - jei yra dabartinis išleistas modelis (`champion`, įvertintas tais pačiais duomenimis):
      pagrindinė metrika (`primary`, numatytai recall@k kombinacijoms „bet kuris teisingas“) padidėjo
      bent `min_gain` ir porinio bootstrap p ≤ `max_p`;
      kitos metrikos nenukrito daugiau nei `tolerance`; nė viena sąveikos rūšis su bent
      `min_kind_queries` užklausų nenukrito daugiau nei `kind_tolerance`."""
    checks = []

    def check(name: str, passed: bool, detail: str) -> None:
        checks.append({"check": name, "passed": bool(passed), "detail": detail})

    combos, manual, hits = f"recall@{k}_combos", f"recall@{k}_manual", f"hits@{k}"
    n = len(metric(tuned, f"{hits}.combos") or [])
    check("test_size", n >= rules["min_test_queries"],
          f"{n} testo užklausų (reikia ≥ {rules['min_test_queries']})")
    for name, ok in (sanity or {}).items():
        check(f"sanity:{name}", ok, "modelio artefakto patikra")
    check("better_than_base", better_than_base(base, tuned, k),
          f"{combos} {fmt(base.get(combos))} → {fmt(tuned.get(combos))}; "
          f"{manual} {fmt(base.get(manual))} → {fmt(tuned.get(manual))} (abu turi padidėti)")
    bootstrap = None
    if champion is not None:
        primary = rules.get("primary", "combos")
        key = f"recall@{k}_{primary}"
        bootstrap = paired_bootstrap(metric(champion, f"{hits}.{primary}") or [],
                                     metric(tuned, f"{hits}.{primary}") or [], seed)
        old, new = champion.get(key), tuned.get(key)
        gain = new - old if old is not None and new is not None else None
        check("beats_champion",
              bootstrap is not None and gain is not None and gain >= rules["min_gain"]
              and bootstrap["p"] <= rules["max_p"],
              f"{key} {fmt(old)} → {fmt(new)}"
              + (f" ({gain:+.3f}, 90 % PI [{bootstrap['ci90'][0]:+.3f}; {bootstrap['ci90'][1]:+.3f}], "
                 f"p = {bootstrap['p']:.3f})" if bootstrap and gain is not None else " (nepalyginama)")
              + f"; reikia ≥ {rules['min_gain']:+.3f} ir p ≤ {rules['max_p']}")
        for path, tolerance in rules["tolerance"].items():
            old, new = metric(champion, path), metric(tuned, path)
            if old is None or new is None:
                continue
            check(f"no_regression:{path}", new >= old - tolerance,
                  f"{fmt(old)} → {fmt(new)} (leistinas kritimas {tolerance})")
        drops = []
        for kind, count in (tuned.get(f"recall@{k}_by_kind_n") or {}).items():
            old, new = metric(champion, f"recall@{k}_by_kind.{kind}"), metric(tuned, f"recall@{k}_by_kind.{kind}")
            if count >= rules["min_kind_queries"] and old is not None and new is not None \
                    and new < old - rules["kind_tolerance"]:
                drops.append(f"{kind} {old:.2f} → {new:.2f} ({count} užkl.)")
        check("no_regression:by_kind", not drops, "; ".join(drops) or
              f"nė viena rūšis (≥ {rules['min_kind_queries']} užkl.) nenukrito daugiau nei {rules['kind_tolerance']}")
    return {"release": all(c["passed"] for c in checks),
            "champion": champion.get("version") if champion else None,
            "bootstrap": bootstrap, "checks": checks}

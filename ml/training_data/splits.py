import random
from collections import Counter

from . import config

SPLITS = ("train", "validation", "test")
_RANK = {"train": 0, "validation": 1, "test": 2}


def assign_cards(cards: dict[str, dict], pairs: dict[tuple[str, str], list[str]],
                 functional_key, manual_cards: set[str], seed: int = config.SEED) -> dict[str, str]:
    degree = Counter(card for pair in pairs for card in pair)
    groups: dict[tuple, list[str]] = {}
    for card_id in sorted(cards):
        groups.setdefault(functional_key(cards[card_id]), []).append(card_id)

    top = {card for card, _ in sorted(degree.items(), key=lambda item: (-item[1], item[0]))
           [:config.ALWAYS_TRAIN_TOP_CARDS]}
    assignment: dict[str, str] = {}
    free_groups = []
    for members in groups.values():
        if any(card in manual_cards for card in members):
            fixed = "test"
        elif any(card in top for card in members):
            fixed = "train"
        else:
            free_groups.append(members)
            continue
        assignment.update(dict.fromkeys(members, fixed))

    rng = random.Random(seed)
    rng.shuffle(free_groups)
    total = sum(len(members) for members in groups.values())
    targets = {name: ratio * total for name, ratio in config.SPLIT_RATIOS.items()}
    sizes = Counter(assignment.values())
    for members in free_groups:
        split = max(SPLITS, key=lambda name: (targets[name] - sizes[name]) / targets[name])
        assignment.update(dict.fromkeys(members, split))
        sizes[split] += len(members)
    return assignment


def pair_split(pair: tuple[str, str], assignment: dict[str, str]) -> str:
    return max((assignment[card] for card in pair), key=_RANK.__getitem__)


def sample_pairs(pairs: list[tuple[str, str]], assignment: dict[str, str],
                 targets: dict[str, int] = config.PAIR_TARGETS,
                 used: dict[str, int] | None = None, exclude: set | None = None,
                 seed: int = config.SEED) -> list[dict]:
    rng = random.Random(seed)
    per_card = Counter(used or {})
    exclude = exclude or set()
    by_split: dict[str, list[tuple[str, str]]] = {name: [] for name in SPLITS}
    for pair in sorted(pairs):
        if pair not in exclude:
            by_split[pair_split(pair, assignment)].append(pair)
    chosen = []
    for split in SPLITS:
        candidates = by_split[split]
        rng.shuffle(candidates)
        taken = 0
        for a, b in candidates:
            if taken >= targets.get(split, 0):
                break
            if per_card[a] >= config.MAX_PAIRS_PER_CARD or per_card[b] >= config.MAX_PAIRS_PER_CARD:
                continue
            per_card[a] += 1
            per_card[b] += 1
            taken += 1
            chosen.append({"pair": [a, b], "split": split})
    return chosen

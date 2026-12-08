"""Kortų pridėjimo rekomendacijų atranka ir rikiavimas (FR-23, FR-26)."""

from collections import defaultdict
from dataclasses import dataclass, field

import httpx

from ..data import vector
from .card_catalog import MANA_COLORS
from .decks import DeckCardPreviewOut
from .mana_match import is_mana_sink, mana_cost
from .state_match import enables_requirement
from .state_split import CREATES, REQUIRES
from .synergy_graph import SynergyGraph


@dataclass
class AdditionLinks:
    regular: set[str] = field(default_factory=set)
    mana: set[str] = field(default_factory=set)


def find_addition_links(client: httpx.Client, collection: str, graph: SynergyGraph,
                        deck_colors: set[str]) -> dict[str, AdditionLinks]:
    queries: dict[tuple[tuple[float, ...], str, bool], set[str]] = defaultdict(set)
    for index, state in enumerate(graph.states):
        if state.kind != REQUIRES:
            continue
        cost = mana_cost(state.text) if state.mana_only else None
        if state.mana_only:
            if cost is None or not (cost.types or cost.generic) or not is_mana_sink(state.text):
                continue
        elif state.rule_self_satisfied or index in graph.self_matched:
            continue
        key = (tuple(graph.vectors[index].tolist()), state.text, state.mana_only)
        queries[key].add(state.card_id)

    excluded = [{"key": "card_id", "match": {"any": list(graph.card_ids)}}]
    other_colors = sorted(set(MANA_COLORS) - deck_colors)
    if other_colors:
        excluded.append({"key": "colors", "match": {"any": other_colors}})
    creations = {"key": "kind", "match": {"value": CREATES}}
    matches: dict[str, AdditionLinks] = defaultdict(AdditionLinks)
    for (embedding, requirement, mana_only), card_ids in queries.items():
        must = [creations]
        if mana_only:
            must.append({"key": "text", "match": {"text": "add"}})
        points = vector.matching_points(
            client, collection, list(embedding), graph.threshold, {"must": must, "must_not": excluded},
            ["card_id", "text"],
        )
        for point in points:
            payload = point["payload"]
            if enables_requirement(payload["text"], requirement, mana_only):
                links = matches[payload["card_id"]]
                (links.mana if mana_only else links.regular).update(card_ids)
    return matches


def rank_additions(matches: dict[str, AdditionLinks], cards: dict[str, DeckCardPreviewOut]) -> list[str]:
    def by_rank(card_id: str):
        links = matches[card_id]
        card = cards[card_id]
        # Manos ryšys su ta pačia korta nevertinamas antrą kartą.
        mana_count = 0 if card.is_land else len(links.mana - links.regular)
        return (-len(links.regular), -mana_count, (card.name or "").casefold(), card_id)

    eligible = (key for key, card in cards.items() if matches[key].regular or (matches[key].mana and not card.is_land))
    return sorted(eligible, key=by_rank)[:10]

"""Kortų pridėjimo rekomendacijų atranka ir rikiavimas (FR-23, FR-26)."""

from collections import defaultdict
from dataclasses import dataclass, field

import httpx

from ..data import vector
from .card_catalog import MANA_COLORS
from .decks import DeckCardPreviewOut
from .mana_match import ManaCost, can_contribute_mana, mana_cost
from .state_split import CREATES, REQUIRES
from .synergy_graph import Related, SynergyGraph


@dataclass
class AdditionLinks:
    regular: set[str] = field(default_factory=set)
    mana: set[str] = field(default_factory=set)


def find_addition_links(client: httpx.Client, collection: str, graph: SynergyGraph,
                        deck_colors: set[str]) -> dict[str, AdditionLinks]:
    queries: dict[tuple[tuple[float, ...], ManaCost | None], set[str]] = defaultdict(set)
    for index, state in enumerate(graph.states):
        if state.kind != REQUIRES:
            continue
        cost = mana_cost(state.text) if state.mana_only else None
        if state.mana_only:
            if cost is None or not (cost.types or cost.generic):
                continue
        elif state.rule_self_satisfied or index in graph.self_matched:
            continue
        key = (tuple(graph.vectors[index].tolist()), cost)
        queries[key].add(state.card_id)

    excluded = [{"key": "card_id", "match": {"any": list(graph.card_ids)}}]
    other_colors = sorted(set(MANA_COLORS) - deck_colors)
    if other_colors:
        excluded.append({"key": "colors", "match": {"any": other_colors}})
    creations = {"key": "kind", "match": {"value": CREATES}}
    matches: dict[str, AdditionLinks] = defaultdict(AdditionLinks)
    for (embedding, cost), card_ids in queries.items():
        must = [creations]
        fields = ["card_id"]
        if cost:
            must.append({"key": "text", "match": {"text": "add"}})
            fields.append("text")
        points = vector.matching_points(
            client, collection, list(embedding), graph.threshold, {"must": must, "must_not": excluded}, fields,
        )
        for point in points:
            payload = point["payload"]
            if cost is None:
                matches[payload["card_id"]].regular.update(card_ids)
            elif can_contribute_mana(payload["text"], cost):
                matches[payload["card_id"]].mana.update(card_ids)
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


def addition_enablers(links: tuple[Related, ...]) -> AdditionLinks:
    result = AdditionLinks()
    for link in links:
        for pair in link.pairs:
            cost = mana_cost(pair.target_state)
            if cost is None:
                result.regular.add(link.card_id)
            elif can_contribute_mana(pair.source_state, cost):
                result.mana.add(link.card_id)
    return result

"""Vienetų testai (V): be duomenų bazių ir tinklo.

Scenarijai: TS-20 Kaladės išgryninimas.
Atvejai aprašyti docs/testavimas/scenarijai.yml; kiekvienam atvejui – bent vienas testas su žymėmis:

    @pytest.mark.ta("TA-xxx")
    @pytest.mark.req("FR-xx", ...)   # tik iš atvejo reikalavimų
"""

from itertools import combinations

import networkx as nx
import pytest

from app.domain.synergy import (
    ISOLATED_REASON, NO_COMMUNITY_REASON, SELF_SUFFICIENT_REASON, configured_community_k,
    purification_suggestions,
)
from app.domain.synergy_graph import CardSynergy, Related, build_graph, find_communities, undirected_synergy


def deck_graph(edges: list[tuple[str, str]], statuses: dict[str, str] | None = None, mana: set = frozenset()):
    """Sinergijų grafas iš kryptinių ryšių; kortų būsenos – „connected“, jei nenurodyta kitaip."""
    statuses = statuses or {}
    directed = nx.DiGraph()
    directed.add_nodes_from(statuses)
    for source, target in edges:
        directed.add_edge(source, target, pairs=(), mana=(source, target) in mana)
    graph = build_graph([], [], 0.8, "test-model")
    graph.graph = directed
    graph.card_ids = tuple(sorted(directed.nodes))
    for card_id in graph.card_ids:
        links = tuple(Related(other, False, ()) for other in nx.all_neighbors(directed, card_id))
        status = statuses.get(card_id, "connected" if links else "isolated")
        graph.cards[card_id] = CardSynergy(card_id, status, status == "self_sufficient", len(links), 0,
                                           links, (), ())
    return graph


def clique(prefix: str, size: int) -> list[tuple[str, str]]:
    return list(combinations([f"{prefix}{i}" for i in range(size)], 2))


@pytest.mark.ta("TA-129")
@pytest.mark.req("FR-28", "NFR-56")
def test_graph_becomes_undirected_without_mana_and_self_links_and_k_comes_from_configuration(monkeypatch):
    directed = nx.DiGraph()
    directed.add_edge("a", "b", mana=False)
    directed.add_edge("b", "a", mana=False)      # abi kryptys – viena briauna
    directed.add_edge("b", "c", mana=False)
    directed.add_edge("c", "a", mana=True)       # manos ryšys neįskaičiuojamas
    directed.add_edge("c", "c", mana=False)      # ryšys su pačia savimi neįskaičiuojamas
    undirected = undirected_synergy(directed)
    assert not undirected.is_directed()
    assert sorted(map(sorted, undirected.edges)) == [["a", "b"], ["b", "c"]]
    assert find_communities(directed) == ()      # be manos ryšio trikampio nėra

    directed.add_edge("a", "c", mana=False)      # ne manos ryšys kita kryptimi sudaro briauną
    assert [c.card_ids for c in find_communities(directed)] == [("a", "b", "c")]

    monkeypatch.delenv("COMMUNITY_K", raising=False)
    assert configured_community_k() == 3
    monkeypatch.setenv("COMMUNITY_K", "4")
    assert configured_community_k() == 4
    assert find_communities(directed, configured_community_k()) == ()
    monkeypatch.setenv("COMMUNITY_K", "1")
    with pytest.raises(ValueError):
        configured_community_k()


@pytest.mark.ta("TA-130")
@pytest.mark.req("FR-28")
def test_five_largest_communities_are_returned_with_their_most_connected_cards():
    edges = [edge for size, prefix in zip(range(3, 10), "ghijklm") for edge in clique(prefix, size)]
    # Didžiausiame potinklyje (m: 9 kortos) korta „m9“ susijusi tik su m0 ir m1.
    edges += [("m9", "m0"), ("m1", "m9")]
    found = find_communities(deck_graph(edges).graph)
    assert [c.number for c in found] == [1, 2, 3, 4, 5]
    assert [len(c.card_ids) for c in found] == [10, 8, 7, 6, 5]
    assert [c.card_ids[0][0] for c in found] == ["m", "l", "k", "j", "i"]
    assert found[0].top_card_ids == ("m0", "m1", "m2", "m3", "m4")
    assert all(len(c.top_card_ids) == 5 for c in found)
    assert find_communities(deck_graph(edges).graph) == found     # ta pati tvarka (NFR-28)


@pytest.mark.ta("TA-131")
@pytest.mark.req("FR-28")
def test_card_shared_with_the_selected_community_is_not_suggested():
    graph = deck_graph([("a", "b"), ("b", "c"), ("c", "a"), ("c", "d"), ("d", "e"), ("e", "c")])
    found = find_communities(graph.graph)
    assert [c.card_ids for c in found] == [("a", "b", "c"), ("c", "d", "e")]
    names = {card: card.upper() for card in "abcde"}
    assert purification_suggestions(graph, found, 1, names) == [
        ("d", "Priklauso potinkliui 2."), ("e", "Priklauso potinkliui 2.")]
    assert [card for card, _ in purification_suggestions(graph, found, 2, names)] == ["a", "b"]


@pytest.mark.ta("TA-132")
@pytest.mark.req("FR-28")
def test_suggestions_exclude_lands_and_explain_why_each_card_does_not_belong():
    edges = clique("a", 4) + [("x", "y"), ("y", "z"), ("z", "x"), ("x", "w"), ("w", "z"),
                              ("y", "v"), ("v", "z"), ("p", "a0"), ("a0", "a-linked")]
    statuses = {"lonely": "isolated", "solo": "self_sufficient", "a-linked": "self_sufficient",
                "plains": "isolated"}
    graph = deck_graph(edges, statuses)
    found = find_communities(graph.graph, 3)
    assert [c.card_ids for c in found] == [("v", "w", "x", "y", "z"), ("a0", "a1", "a2", "a3")]
    eligible = {card: card for card in graph.card_ids if card != "plains"}    # žemės nesiūlomos
    suggestions = purification_suggestions(graph, found, 2, eligible)
    assert suggestions == [
        ("lonely", ISOLATED_REASON),
        ("v", "Priklauso potinkliui 1."), ("w", "Priklauso potinkliui 1."), ("x", "Priklauso potinkliui 1."),
        ("y", "Priklauso potinkliui 1."), ("z", "Priklauso potinkliui 1."),
        ("p", NO_COMMUNITY_REASON),
        ("a-linked", "Korta veikia savarankiškai. Ryšių su kitomis kaladės kortomis: 1 (įgalina 0, įgalinama 1)."),
        ("solo", SELF_SUFFICIENT_REASON),                                     # savarankiškos – gale
    ]
    assert "plains" not in dict(suggestions)

    # Korta, priklausanti keliems nepasirinktiems potinkliams.
    shared = deck_graph(clique("a", 3) + list(combinations(["b1", "b2", "b3", "s"], 2))
                        + list(combinations(["d1", "d2", "d3", "s"], 2)))
    found = find_communities(shared.graph)
    assert len(found) == 3
    selected = next(c.number for c in found if "a0" in c.card_ids)
    reasons = dict(purification_suggestions(shared, found, selected, {c: c for c in shared.card_ids}))
    others = sorted(c.number for c in found if "s" in c.card_ids)
    assert reasons["s"] == f"Priklauso potinkliams {others[0]}, {others[1]}."


@pytest.mark.ta("TA-133")
@pytest.mark.req("FR-28")
def test_card_outside_every_three_clique_is_suggested_with_no_community_reason():
    graph = deck_graph(clique("a", 3) + [("a0", "tail")])
    found = find_communities(graph.graph)
    assert [c.card_ids for c in found] == [("a0", "a1", "a2")]
    assert purification_suggestions(graph, found, 1, {c: c for c in graph.card_ids}) == [
        ("tail", NO_COMMUNITY_REASON)]


@pytest.mark.req("FR-28", "NFR-56")
def test_dense_deck_is_split_instead_of_becoming_one_community():
    # Dvi temos (po 6 kortas), sujungtos keliais ryšiais per kortas „a0“ ir „b0“, ir žemė, susijusi su visomis.
    cards = [f"a{i}" for i in range(6)] + [f"b{i}" for i in range(6)]
    edges = clique("a", 6) + clique("b", 6) + [("a0", "b0"), ("a0", "b1"), ("a1", "b0"), ("a1", "b1")]
    edges += [("land", card) for card in cards]
    graph = deck_graph(edges).graph
    found = find_communities(graph, 3, exclude={"land"})
    assert [set(c.card_ids) for c in found] == [{f"a{i}" for i in range(6)}, {f"b{i}" for i in range(6)}]
    assert all("land" not in c.card_ids for c in found)
    assert len(found) == 2
    # Vientisa kaladė lieka vienu potinkliu.
    assert [len(c.card_ids) for c in find_communities(deck_graph(clique("a", 6)).graph)] == [6]

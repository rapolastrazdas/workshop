"""Sinergijų grafas (FR-22, SA-02–SA-04, NFR-28, NFR-41).

Grafas sudaromas iš kortų būsenų, kurių vektoriai jau apskaičiuoti (NFR-39): ryšys „A įgalina B“
sudaromas, kai bent vienos A kuriamos ir bent vienos B reikalaujamos būsenos panašumas pasiekia
slenkstį (NFR-30). Kortos ryšys su pačia savimi į grafą neįtraukiamas: jis naudojamas tik
savarankiškumui nustatyti. Ryšys, kurį sudaro tik manos gamybos būsenos, patenkinančios vien manos
reikalavimus, pažymimas kaip manos ryšys ir į ryšių skaičius neįskaičiuojamas (FR-29). Kortos manos
kaina (be {X}) manos ryšio nesudaro: manos ryšys galimas tik su aktyvuojamo gebėjimo manos kaina ar burtu
su {X} kaina (`is_mana_sink`).
"""

import threading
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from typing import Callable, Hashable, Iterable

import networkx as nx
import numpy as np

from .mana_match import is_mana_sink
from .state_match import enables_requirement
from .state_split import BODY_ABILITY, CREATES, REQUIRES

STATE_FIELDS = ["card_id", "key", "kind", "text", "ability_text", "mana_only", "rule_self_satisfied"]

STATUSES = ("unknown", "self_sufficient", "isolated", "useless", "unenabled", "connected")


@dataclass(frozen=True)
class State:
    id: str
    card_id: str
    kind: str
    text: str
    ability_text: str
    ability: str          # „pusė:gebėjimas“ iš būsenos rakto
    mana_only: bool
    rule_self_satisfied: bool

    @property
    def is_body(self) -> bool:
        return self.ability.split(":")[1] == str(BODY_ABILITY)

    @classmethod
    def from_point(cls, point: dict) -> "State":
        payload = point.get("payload") or {}
        face, ability, *_ = str(payload["key"]).split(":")
        return cls(
            id=str(point["id"]), card_id=str(payload["card_id"]), kind=str(payload["kind"]),
            text=str(payload.get("text") or ""), ability_text=str(payload.get("ability_text") or ""),
            ability=f"{face}:{ability}", mana_only=bool(payload.get("mana_only")),
            rule_self_satisfied=bool(payload.get("rule_self_satisfied")),
        )


@dataclass(frozen=True)
class Pair:
    """Viena ryšį sudaranti būsenų pora: A kuriama → B reikalaujama."""
    source_ability: str
    target_ability: str
    source_state: str
    target_state: str
    similarity: float
    mana: bool
    source_is_body: bool
    target_is_casting_cost: bool


@dataclass(frozen=True)
class Related:
    card_id: str
    mana: bool
    pairs: tuple[Pair, ...]


@dataclass(frozen=True)
class Ability:
    ability_text: str
    needs_other_cards: bool   # turi reikalavimą, kurio korta nepatenkina pati (MSG-37)
    works: bool               # gali veikti šioje kaladėje


@dataclass(frozen=True)
class CardSynergy:
    card_id: str
    status: str
    self_sufficient: bool
    enabled_by_count: int
    enables_count: int
    enabled_by: tuple[Related, ...]
    enables: tuple[Related, ...]
    abilities: tuple[Ability, ...]


@dataclass
class SynergyGraph:
    """Kryptinis kaladės sinergijų grafas („NetworkX“ DiGraph, NFR-24)."""
    model_version: str
    threshold: float
    card_ids: tuple[str, ...]
    states: tuple[State, ...]
    vectors: np.ndarray
    graph: nx.DiGraph
    self_matched: frozenset[int] = frozenset()
    cards: dict[str, CardSynergy] = field(default_factory=dict)
    _communities: dict[tuple[int, int, int], tuple["Community", ...]] = field(default_factory=dict, repr=False)
    _communities_lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def card(self, card_id: str) -> CardSynergy:
        return self.cards[card_id]

    def communities(self, k: int = 3, limit: int = 5, top: int = 5,
                    exclude: Iterable[str] = ()) -> tuple["Community", ...]:
        """Sinergijų potinkliai (FR-28, SA-09); rezultatas laikomas kartu su grafu (NFR-41)."""
        excluded = frozenset(exclude)
        key = (k, limit, top, excluded)
        with self._communities_lock:
            if key not in self._communities:
                self._communities[key] = find_communities(self.graph, k, limit, top, excluded)
            return self._communities[key]

    def with_card(self, card_id: str, points: Iterable[dict]) -> "SynergyGraph":
        """Naujas grafas su papildoma korta (SA-10); šis grafas nekeičiamas."""
        extra = [p for p in points if str((p.get("payload") or {}).get("card_id")) == card_id]
        own = [{"id": s.id, "payload": _payload(s), "vector": v.tolist()}
               for s, v in zip(self.states, self.vectors, strict=True) if s.card_id != card_id]
        return build_graph([*self.card_ids, card_id], [*own, *extra], self.threshold, self.model_version)


def _payload(state: State) -> dict:
    return {"card_id": state.card_id, "key": state.ability + ":x", "kind": state.kind,
            "text": state.text, "ability_text": state.ability_text, "mana_only": state.mana_only,
            "rule_self_satisfied": state.rule_self_satisfied}


def build_graph(card_ids: Iterable[str], points: Iterable[dict], threshold: float,
                model_version: str) -> SynergyGraph:
    """Sudaro grafą. Kortos ir būsenos rikiuojamos, todėl rezultatas nepriklauso nuo jų tvarkos (NFR-28)."""
    cards = tuple(sorted({str(card_id) for card_id in card_ids}))
    wanted = set(cards)
    unique: dict[str, tuple[State, list[float]]] = {}
    for point in points:
        state = State.from_point(point)
        if state.card_id in wanted and point.get("vector") is not None:
            unique[state.id] = (state, point["vector"])
    ordered = sorted(unique.values(), key=lambda item: (item[0].card_id, item[0].ability, item[0].kind,
                                                        item[0].text, item[0].id))
    states = tuple(state for state, _ in ordered)
    vectors = np.array([vec for _, vec in ordered], dtype=np.float64) if ordered else np.empty((0, 0))

    creates = [i for i, s in enumerate(states) if s.kind == CREATES]
    requires = [i for i, s in enumerate(states)
                if s.kind == REQUIRES and (not s.mana_only or is_mana_sink(s.text))]
    self_matched: set[int] = set()        # reikalaujamos būsenos, kurias patenkina pati korta
    deck_matched: set[int] = set()        # reikalaujamos būsenos, kurias patenkina kita kaladės korta
    best: dict[tuple[str, str], dict[tuple[str, str], Pair]] = defaultdict(dict)
    if creates and requires:
        similarity = vectors[creates] @ vectors[requires].T
        for row, column in np.argwhere(similarity >= threshold):
            source, target = states[creates[row]], states[requires[column]]
            if not enables_requirement(source.text, target.text, target.mana_only):
                continue
            if source.card_id == target.card_id:
                self_matched.add(requires[column])
                continue
            deck_matched.add(requires[column])
            score = round(float(similarity[row, column]), 6)
            pair = Pair(source.ability_text, target.ability_text, source.text, target.text, score,
                        mana=target.mana_only,
                        source_is_body=source.is_body,
                        target_is_casting_cost=target.is_body and target.mana_only)
            key = (source.ability, target.ability)
            links = best[(source.card_id, target.card_id)]
            old = links.get(key)
            if old is None or (-score, pair.source_state, pair.target_state) < \
                    (-old.similarity, old.source_state, old.target_state):
                links[key] = pair

    graph = nx.DiGraph()
    graph.add_nodes_from(cards)
    for (source, target), links in sorted(best.items()):
        pairs = tuple(sorted(links.values(), key=lambda p: (p.mana, -p.similarity, p.source_ability,
                                                             p.target_ability, p.source_state, p.target_state)))
        graph.add_edge(source, target, pairs=pairs, mana=all(p.mana for p in pairs))

    by_card: dict[str, list[int]] = defaultdict(list)
    for index, state in enumerate(states):
        by_card[state.card_id].append(index)

    result = SynergyGraph(model_version, threshold, cards, states, vectors, graph, frozenset(self_matched))
    for card_id in cards:
        result.cards[card_id] = _card_synergy(card_id, graph, states, by_card.get(card_id, []),
                                              self_matched, deck_matched)
    return result


def _related(graph: nx.DiGraph, edges) -> tuple[Related, ...]:
    items = [Related(other, data["mana"], data["pairs"]) for other, data in edges]
    return tuple(sorted(items, key=lambda r: (r.mana, r.card_id)))


def _card_synergy(card_id: str, graph: nx.DiGraph, states: tuple[State, ...], indexes: list[int],
                  self_matched: set[int], deck_matched: set[int]) -> CardSynergy:
    enabled_by = _related(graph, ((src, data) for src, _, data in graph.in_edges(card_id, data=True)))
    enables = _related(graph, ((dst, data) for _, dst, data in graph.out_edges(card_id, data=True)))

    def satisfied_by_self(i: int) -> bool:
        return states[i].rule_self_satisfied or i in self_matched

    needs = [i for i in indexes if states[i].kind == REQUIRES and not states[i].mana_only]
    self_sufficient = all(satisfied_by_self(i) for i in needs)

    abilities: dict[str, list[int]] = defaultdict(list)
    for i in indexes:
        if not states[i].is_body:
            abilities[states[i].ability].append(i)
    ability_rows = []
    for ability in sorted(abilities):
        own = [i for i in abilities[ability] if states[i].kind == REQUIRES and not states[i].mana_only]
        needs_others = any(not satisfied_by_self(i) for i in own)
        # Kai gebėjimui reikia kelių būsenų, pakanka, kad kaladėje būtų patenkinta bent viena (2.6 poskyris).
        works = not needs_others or any(satisfied_by_self(i) or i in deck_matched for i in own)
        ability_rows.append(Ability(states[abilities[ability][0]].ability_text, needs_others, works))

    if not indexes:
        status = "unknown"
    elif self_sufficient:
        status = "self_sufficient"
    elif not enabled_by and not enables:
        status = "isolated"
    elif ability_rows and not any(a.works for a in ability_rows):
        status = "useless"
    elif not any(not r.mana for r in enabled_by):
        status = "unenabled"
    else:
        status = "connected"
    return CardSynergy(
        card_id=card_id, status=status, self_sufficient=self_sufficient,
        enabled_by_count=sum(not r.mana for r in enabled_by), enables_count=sum(not r.mana for r in enables),
        enabled_by=enabled_by, enables=enables, abilities=tuple(ability_rows),
    )


@dataclass(frozen=True)
class Community:
    """Sinergijų potinklis: numeris (pagal dydį, nuo 1), visos jo kortos ir labiausiai susijusios kortos."""
    number: int
    card_ids: tuple[str, ...]
    top_card_ids: tuple[str, ...]


def undirected_synergy(graph: nx.DiGraph) -> nx.Graph:
    """FR-28: ryšys bet kuria kryptimi laikomas briauna; manos ryšiai ir ryšiai su pačia savimi neįskaičiuojami.

    Briaunos svoris – didžiausias ne manos būsenų porų panašumas abiem kryptimis (be porų – 1).
    """
    result = nx.Graph()
    result.add_nodes_from(sorted(graph.nodes))
    for source, target, data in sorted(graph.edges(data=True), key=lambda edge: edge[:2]):
        if source == target or data.get("mana"):
            continue
        weight = max((p.similarity for p in data.get("pairs", ()) if not p.mana), default=1.0)
        if result.has_edge(source, target):
            weight = max(weight, result[source][target]["weight"])
        result.add_edge(source, target, weight=weight)
    return result


def find_communities(graph: nx.DiGraph, k: int = 3, limit: int = 5, top: int = 5,
                     exclude: Iterable[str] = ()) -> tuple[Community, ...]:
    """Iki `limit` didžiausių persidengiančių sinergijų potinklių (FR-28, SA-09).

    Klikų perkoliacija tankiame kaladės grafe visą kaladę sujungia į vieną potinklį ir trunka per ilgai,
    todėl potinklių branduoliai randami Louvain modularumo metodu (svertinis grafas, fiksuota pradinė
    reikšmė, NFR-28). Persidengimas: korta priskiriama ir kitam potinkliui, jei bent pusė jos ryšių (ir ne
    mažiau kaip k − 1) veda į jį. Iš potinklio šalinamos kortos, turinčios jame mažiau nei k − 1 ryšių,
    o potinklis turi turėti bent k kortų (bent trys tarpusavyje susijusios kortos, kai k = 3).
    `exclude` – kortos, kurios potinkliuose nedalyvauja (žemės: jų niekada nesiūloma išimti, o jų ryšiai,
    pvz., „įeina į žaidimą“, sujungia visas temas į vieną).

    Potinkliai rikiuojami pagal kortų skaičių (didžiausi – pirmi), o vienodo dydžio – pagal kortų ID,
    todėl numeriai stabilūs. Kiekvienam parenkama `top` kortų, turinčių daugiausia ryšių potinklio viduje.
    """
    if k < 2:
        raise ValueError("k must be at least 2")
    undirected = undirected_synergy(graph)
    undirected.remove_nodes_from([card for card in exclude if card in undirected])
    undirected.remove_nodes_from([card for card in list(undirected) if not undirected.degree(card)])
    if not undirected.number_of_edges():
        return ()
    parts = [set(part) for part in nx.community.louvain_communities(undirected, weight="weight", seed=0)]
    grown = []
    for part in parts:
        members = set(part)
        for card in undirected:
            if card in part:
                continue
            inside = sum(1 for other in undirected[card] if other in part)
            if inside >= max(k - 1, (undirected.degree(card) + 1) // 2):
                members.add(card)
        while True:   # branduolys: kiekviena korta turi bent k − 1 ryšių potinklio viduje
            weak = {card for card in members if sum(1 for other in undirected[card] if other in members) < k - 1}
            if not weak:
                break
            members -= weak
        if len(members) >= k:
            grown.append(tuple(sorted(members)))
    found = sorted(set(grown), key=lambda members: (-len(members), members))
    result = []
    for number, members in enumerate(found[:limit], start=1):
        inside = set(members)
        degree = {card: sum(1 for other in undirected[card] if other in inside) for card in members}
        ranked = sorted(members, key=lambda card: (-degree[card], card))
        result.append(Community(number, members, tuple(ranked[:top])))
    return tuple(result)


class GraphCache:
    """Kaladžių grafai operatyviojoje atmintyje (NFR-41, SA-04).

    Įrašas galioja, kol nepasikeičia jo žyma (pagrindinių kortų sąrašas, modelio versija ir slenkstis);
    kaladžių komponentas pakeitęs sudėtį įrašą išvalo (KD-12). Tą pačią kaladę vienu metu sudaro tik
    viena gija. Laikoma ne daugiau kaip `max_decks` grafų: seniausiai naudoti išmetami.
    """

    def __init__(self, max_decks: int = 128):
        self.max_decks = max_decks
        self.builds = 0
        self._entries: OrderedDict[int, tuple[Hashable, SynergyGraph]] = OrderedDict()
        self._locks: dict[int, threading.Lock] = {}
        self._lock = threading.Lock()

    def _cached(self, deck_id: int, stamp: Hashable) -> SynergyGraph | None:
        entry = self._entries.get(deck_id)
        if entry and entry[0] == stamp:
            self._entries.move_to_end(deck_id)
            return entry[1]
        return None

    def get(self, deck_id: int, stamp: Hashable, build: Callable[[], SynergyGraph]) -> SynergyGraph:
        with self._lock:
            graph = self._cached(deck_id, stamp)
            if graph is not None:
                return graph
            deck_lock = self._locks.setdefault(deck_id, threading.Lock())
        with deck_lock:
            with self._lock:
                graph = self._cached(deck_id, stamp)
                if graph is not None:
                    return graph
            graph = build()
            with self._lock:
                self.builds += 1
                self._entries[deck_id] = (stamp, graph)
                self._entries.move_to_end(deck_id)
                while len(self._entries) > self.max_decks:
                    old, _ = self._entries.popitem(last=False)
                    self._locks.pop(old, None)
        return graph

    def peek(self, deck_id: int) -> SynergyGraph | None:
        with self._lock:
            entry = self._entries.get(deck_id)
            return entry[1] if entry else None

    def forget(self, deck_id: int) -> None:
        with self._lock:
            self._entries.pop(deck_id, None)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self.builds = 0


GRAPHS = GraphCache()


def forget_deck(deck_id: int) -> None:
    """KD-12: kaladės sudėtis pasikeitė, grafas bus sudarytas iš naujo kitos užklausos metu."""
    GRAPHS.forget(deck_id)

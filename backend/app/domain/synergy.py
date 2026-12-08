"""Sinergijų analizės komponentas «DI»: kaladės sinergijų grafas ir potinkliai (FR-22, FR-28, FR-29, SA-01–SA-10).

Maršrutai apibrėžti sinchroninėmis funkcijomis, todėl „FastAPI“ juos vykdo atskiroje gijoje ir grafo
skaičiavimas neblokuoja kitų serverio užklausų (NFR-40).
"""

import os
from collections import defaultdict
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..data import vector
from ..data.database import Db
from ..data.models import Deck, DeckCard
from .auth import CurrentSession
from .card_catalog import CardCatalog, CardCatalogUnavailable
from .decks import Catalog, describe_card, parse_deck_id
from .recommend_add import find_addition_links, rank_additions
from .synergy_graph import GRAPHS, STATE_FIELDS, CardSynergy, Community, Related, SynergyGraph, build_graph

router = APIRouter()
MSG_27 = "Šiuo metu tinkamų kortų pasiūlyti nepavyko."
MSG_28 = "Kaladėje nėra kortų, kurias būtų verta išimti."
MSG_29 = "Kaladės analizei reikia bent vienos pagrindinės kortos."
MSG_31 = "Kaladė jau vientisa: rastas tik vienas sinergijų potinklis."
MSG_41 = "Sinergijų potinklių nerasta: kaladės kortos per mažai susijusios."
MAX_COMMUNITIES = 5
TOP_COMMUNITY_CARDS = 5
UNAVAILABLE = "Sinergijų analizė šiuo metu nepasiekiama. Bandykite vėliau."


def configured_community_k() -> int:
    """NFR-56: bendruomenių aptikimo parametras k (klikos dydis) – konfigūracijoje, numatytasis 3."""
    value = os.getenv("COMMUNITY_K", "").strip()
    k = int(value) if value else 3
    if k < 2:
        raise ValueError("COMMUNITY_K must be at least 2")
    return k


class StatesUnavailable(Exception):
    pass


def configured_threshold(model_threshold: float) -> float:
    """NFR-56: slenkstį galima patikslinti konfigūracijoje; numatytasis – parinktas su modeliu (NFR-30)."""
    value = os.getenv("SYNERGY_THRESHOLD", "").strip()
    return float(value) if value else float(model_threshold)


class StateStore:
    """Kortų būsenos su vektoriais iš „Qdrant“ (per vektorinių duomenų valdymo komponentą)."""

    def __init__(self, base_url: str | None = None, collection: str | None = None):
        self.base_url = base_url or vector.qdrant_url()
        self.collection = collection or vector.states_collection()

    def snapshot(self) -> "StateStore":
        try:
            with vector.connect(self.base_url) as client:
                collection = vector.aliases(client).get(self.collection, self.collection)
        except vector.ERRORS as error:
            raise StatesUnavailable from error
        return StateStore(self.base_url, collection)

    def model(self) -> tuple[str, float]:
        """Būsenų kolekcijos modelio versija ir slenkstis (NFR-28, NFR-54)."""
        try:
            with vector.connect(self.base_url) as client:
                name = vector.aliases(client).get(self.collection, self.collection)
                metadata = vector.collection_metadata(client, name)
            return str(metadata["model_version"]), float(metadata["threshold"])
        except vector.ERRORS as error:
            raise StatesUnavailable from error

    def states_for(self, card_ids: list[str]) -> list[dict]:
        points = vector.CardPoints(self.base_url, self.collection)
        try:
            return list(points.scroll_matching("card_id", card_ids, STATE_FIELDS, with_vector=True))
        except (vector.CollectionMissing, *vector.ERRORS) as error:
            raise StatesUnavailable from error


def get_state_store() -> StateStore:
    return StateStore()


States = Annotated[StateStore, Depends(get_state_store)]
Status = Literal["unknown", "self_sufficient", "isolated", "useless", "unenabled", "connected"]


class PairOut(BaseModel):
    source_ability: str
    target_ability: str
    source_state: str
    target_state: str
    similarity: float
    mana: bool
    source_is_body: bool
    target_is_casting_cost: bool


class RelatedOut(BaseModel):
    oracle_id: str
    mana: bool
    pairs: list[PairOut] | None = None   # gebėjimų paaiškinimai – tik kortos užklausoje (SA-10, FR-30)


class AbilityOut(BaseModel):
    ability_text: str
    needs_other_cards: bool
    works: bool


class SynergyCardOut(BaseModel):
    oracle_id: str
    status: Status
    self_sufficient: bool
    enabled_by_count: int
    enables_count: int
    enabled_by: list[RelatedOut]
    enables: list[RelatedOut]
    abilities: list[AbilityOut]


class SynergyOut(BaseModel):
    analyzable: bool
    message: str | None = None
    model_version: str | None = None
    threshold: float | None = None
    cards: list[SynergyCardOut] = []


def related_out(items: tuple[Related, ...], details: bool) -> list[RelatedOut]:
    return [RelatedOut(oracle_id=r.card_id, mana=r.mana,
                       pairs=[PairOut(**pair.__dict__) for pair in r.pairs] if details else None)
            for r in items]


def card_out(card: CardSynergy, details: bool = True) -> SynergyCardOut:
    return SynergyCardOut(
        oracle_id=card.card_id, status=card.status, self_sufficient=card.self_sufficient,
        enabled_by_count=card.enabled_by_count, enables_count=card.enables_count,
        enabled_by=related_out(card.enabled_by, details), enables=related_out(card.enables, details),
        abilities=[AbilityOut(**ability.__dict__) for ability in card.abilities],
    )


def owned_main_cards(deck_id: str, session, db) -> tuple[int, list[str]]:
    """SA-01, KD-01: kaladė turi priklausyti naudotojui; svarstomos kortos grafe nedalyvauja."""
    owned = db.scalar(select(Deck.id).where(Deck.id == parse_deck_id(deck_id), Deck.user_id == session.user_id))
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    main = db.scalars(select(DeckCard.oracle_id).where(DeckCard.deck_id == owned, DeckCard.list_name == "main"))
    return owned, sorted(set(main))


def deck_graph(deck_id: int, main: list[str], states: StateStore) -> SynergyGraph:
    try:
        version, model_threshold = states.model()
        threshold = configured_threshold(model_threshold)
        stamp = (tuple(main), version, threshold)
        return GRAPHS.get(deck_id, stamp, lambda: build_graph(main, states.states_for(main), threshold, version))
    except StatesUnavailable:
        raise HTTPException(503, UNAVAILABLE) from None


@router.get("/api/decks/{deck_id}/synergy", response_model=SynergyOut, response_model_exclude_none=True)
def deck_synergy(deck_id: str, session: CurrentSession, db: Db, states: States):
    owned, main = owned_main_cards(deck_id, session, db)
    db.rollback()   # duomenų bazės transakcija nelaikoma, kol skaičiuojamas grafas
    if not main:
        return SynergyOut(analyzable=False, message=MSG_29)
    graph = deck_graph(owned, main, states)
    return SynergyOut(analyzable=True, model_version=graph.model_version, threshold=graph.threshold,
                      cards=[card_out(graph.card(card_id), details=False) for card_id in graph.card_ids])


@router.get("/api/decks/{deck_id}/synergy/cards/{card_id}", response_model=SynergyCardOut)
def card_synergy(deck_id: str, card_id: UUID, session: CurrentSession, db: Db, states: States):
    """SA-10: svarstomos ar paieškos kortos ryšiai su kaladės kortomis; kaladė ir grafas nekeičiami."""
    owned, main = owned_main_cards(deck_id, session, db)
    db.rollback()
    card_id = str(card_id)
    if card_id in main:
        return card_out(deck_graph(owned, main, states).card(card_id))
    try:
        points = states.states_for([card_id])
        if not points:
            raise HTTPException(404, "Korta nerasta.")
        if main:
            graph = deck_graph(owned, main, states)
        else:
            version, model_threshold = states.model()
            graph = build_graph([], [], configured_threshold(model_threshold), version)
    except StatesUnavailable:
        raise HTTPException(503, UNAVAILABLE) from None
    return card_out(graph.with_card(card_id, points).card(card_id))


def removal_priority(card: CardSynergy) -> int:
    return {"isolated": 0, "useless": 1, "self_sufficient": 3}.get(card.status, 2)


def removal_reason(card: CardSynergy) -> str:
    if card.status == "isolated":
        return "Neturi ryšių su kitomis kaladės kortomis."
    if card.status == "useless":
        return "Kaladėje nėra kortų, kurios leistų jai veikti."
    total = card.enables_count + card.enabled_by_count
    connections = f"Ryšių su kitomis kaladės kortomis: {total} (įgalina {card.enables_count}, įgalinama {card.enabled_by_count})."
    if card.status != "self_sufficient":
        return connections
    if not card.enables and not card.enabled_by:
        return "Korta veikia savarankiškai ir su kitomis kaladės kortomis nesąveikauja."
    if total == 0:
        return "Korta veikia savarankiškai ir su kitomis kaladės kortomis sąveikauja tik per maną."
    return f"Korta veikia savarankiškai. {connections}"


def rank_removals(graph: SynergyGraph, eligible: dict[str, str], limit: int) -> list[CardSynergy]:
    candidates = (graph.card(key) for key in eligible)
    return sorted(
        (card for card in candidates if card.status != "unknown"),
        key=lambda card: (removal_priority(card), card.enables_count + card.enabled_by_count,
                          eligible[card.card_id].casefold(), card.card_id),
    )[:limit]


def card_image(payload: dict) -> str | None:
    """Kortos paveikslėlio „Scryfall“ nuoroda (NI-23: paveikslėliai nesaugomi, rodomi pagal nuorodą)."""
    faces = payload.get("card_faces") or []
    image = payload.get("image_url") or (faces[0].get("image_url") if faces and isinstance(faces[0], dict) else None)
    return image if isinstance(image, str) and image else None


def recommendation_names(regular: set[str], mana: set[str], names: dict[str, str]) -> list[str]:
    result = [names[key] for key in regular]
    result.extend(f"{names[key]} (mana)" for key in mana - regular)
    return sorted(result, key=str.casefold)


@router.get("/api/decks/{deck_id}/recommendations/additions")
def recommend_additions(deck_id: str, session: CurrentSession, db: Db, states: States, catalog: Catalog):
    owned, main = owned_main_cards(deck_id, session, db)
    db.rollback()
    if not main:
        return {"analyzable": False, "recommendations": [], "message": MSG_29}

    fields = ["name", "colors", "mana_cost", "cmc", "mana_value", "type_line", "card_faces", "image_url"]
    try:
        main_metadata = catalog.payloads_for(set(main), ["name", "colors"])
        deck_colors = {color for colors in CardCatalog.colors_from(main_metadata).values() for color in colors}
        # Vienai užklausai naudojama ta pati kolekcija, net jei foninė užduotis perjungia alias.
        snapshot = states.snapshot()
        graph = deck_graph(owned, main, snapshot)
        if not graph.states:
            raise StatesUnavailable
        with vector.connect(snapshot.base_url) as client:
            matches = find_addition_links(client, snapshot.collection, graph, deck_colors)
        metadata = catalog.payloads_for(set(matches), fields) if matches else {}
        colors = CardCatalog.colors_from(metadata)
        main_set = set(main)
        cards = {
            key: describe_card(key, metadata[key]) for key, candidate_colors in colors.items()
            if key in matches and key not in main_set and set(candidate_colors).issubset(deck_colors)
            and metadata[key].get("name") and metadata[key].get("type_line")
        }
        ranked = rank_additions(matches, cards)
        candidate_states: dict[str, list[dict]] = {key: [] for key in ranked}
        if ranked:
            for point in snapshot.states_for(ranked):
                candidate_states[point["payload"]["card_id"]].append(point)
    except CardCatalogUnavailable:
        raise HTTPException(503, "Kortų katalogas nepasiekiamas.") from None
    except (StatesUnavailable, *vector.ERRORS):
        raise HTTPException(503, UNAVAILABLE) from None

    names = {key: main_metadata.get(key, {}).get("name") or "Nežinoma korta" for key in main}
    recommendations = []
    for key in ranked:
        card = cards[key]
        links = matches[key]
        incoming = graph.with_card(key, candidate_states[key]).card(key).enabled_by
        recommendations.append({
            "card": card,
            "image": card_image(metadata[key]),
            "enables": recommendation_names(links.regular, set() if card.is_land else links.mana, names),
            "enabled_by": recommendation_names({link.card_id for link in incoming if not link.mana},
                                               {link.card_id for link in incoming if link.mana}, names),
        })
    return {"analyzable": True, "recommendations": recommendations, "message": None if recommendations else MSG_27}


@router.get("/api/decks/{deck_id}/recommendations/removals")
def recommend_removals(deck_id: str, session: CurrentSession, db: Db, states: States, catalog: Catalog):
    owned, main = owned_main_cards(deck_id, session, db)
    db.rollback()
    if not main:
        return {"analyzable": False, "recommendations": [], "message": MSG_29}
    try:
        metadata = catalog.payloads_for(set(main), ["name", "mana_cost", "cmc", "mana_value", "type_line", "card_faces",
                                                    "image_url"])
    except CardCatalogUnavailable:
        raise HTTPException(503, "Kortų katalogas nepasiekiamas.") from None
    cards = {key: describe_card(key, metadata.get(key, {})) for key in main}
    eligible = {key: card.name for key, card in cards.items()
                if card.name and str(metadata[key].get("type_line") or "").strip() and not card.is_land}
    if not eligible:
        return {"analyzable": True, "recommendations": [], "message": MSG_28}
    graph = deck_graph(owned, main, states)
    if all(graph.card(key).status == "unknown" for key in eligible):
        raise HTTPException(503, UNAVAILABLE)

    def related_names(links: tuple[Related, ...]) -> list[str]:
        names = []
        for link in links:
            name = cards[link.card_id].name or "Nežinoma korta"
            names.append(f"{name} (mana)" if link.mana else name)
        return sorted(names, key=str.casefold)

    recommendations = [
        {"card": cards[card.card_id], "image": card_image(metadata[card.card_id]), "reason": removal_reason(card),
         "enables": related_names(card.enables), "enabled_by": related_names(card.enabled_by)}
        for card in rank_removals(graph, eligible, 10)
    ]
    return {"analyzable": True, "recommendations": recommendations, "message": None if recommendations else MSG_28}


@router.get("/api/decks/{deck_id}/recommendations/slot")
def slot_candidates(deck_id: str, card_id: UUID, session: CurrentSession, db: Db, states: States, catalog: Catalog):
    owned, main = owned_main_cards(deck_id, session, db)
    incoming = str(card_id)
    if not db.get(DeckCard, (owned, incoming, "maybeboard")):
        raise HTTPException(409, "Kortos nėra svarstomų kortų sąraše.")
    db.rollback()
    if not main:
        return {"candidates": [], "message": MSG_29}
    try:
        metadata = catalog.payloads_for(set(main), ["name", "type_line", "image_url", "card_faces"])
    except CardCatalogUnavailable:
        raise HTTPException(503, "Kortų katalogas nepasiekiamas.") from None
    if any(not metadata.get(key, {}).get("type_line") for key in main):
        raise HTTPException(503, "Trūksta kaladės kortų duomenų.")
    previews = [describe_card(key, metadata[key]) for key in main]
    nonlands = {card.oracle_id: card.name for card in previews if card.name and not card.is_land}
    eligible = {key: name for key, name in nonlands.items() if key != incoming}
    if not eligible:
        message = "Nėra tinkamos kortos pakeitimui." if nonlands else "Tinkamų išimti kortų nerasta: kaladėje yra tik žemės kortos."
        return {"candidates": [], "message": message}
    ids = sorted(set(main) | {incoming})
    try:
        version, threshold = states.model()
        points = states.states_for(ids)
        if not points:
            raise StatesUnavailable
        graph = build_graph(ids, points, configured_threshold(threshold), version)
    except StatesUnavailable:
        raise HTTPException(503, UNAVAILABLE) from None
    if graph.card(incoming).status == "unknown":
        raise HTTPException(503, "Trūksta svarstomos kortos sąveikų duomenų.")
    ranked = rank_removals(graph, eligible, 3)
    return {
        "candidates": [
            {"oracle_id": card.card_id, "name": eligible[card.card_id], "image": card_image(metadata[card.card_id]),
             "reason": removal_reason(card)}
            for card in ranked
        ],
        "message": None if ranked else "Trūksta kortų sąveikų duomenų.",
    }
ISOLATED_REASON = "Neturi ryšių su kitomis kaladės kortomis."
NO_COMMUNITY_REASON = "Nepriklauso jokiam sinergijų potinkliui."
SELF_SUFFICIENT_REASON = "Korta veikia savarankiškai ir su kitomis kaladės kortomis nesąveikauja."


def community_reason(card: CardSynergy, numbers: list[int]) -> str:
    """FR-28: pagrindimas kortai, kuri nepriklauso pasirinktam potinkliui."""
    if numbers:
        label = "potinkliui" if len(numbers) == 1 else "potinkliams"
        return f"Priklauso {label} {', '.join(map(str, numbers))}."
    if card.status == "self_sufficient":
        return SELF_SUFFICIENT_REASON
    if card.status == "isolated":
        return ISOLATED_REASON
    return NO_COMMUNITY_REASON


def purification_suggestions(graph: SynergyGraph, found: tuple[Community, ...], selected: int,
                             eligible: dict[str, str]) -> list[tuple[str, str]]:
    """FR-28: pasirinktam potinkliui nepriklausančios kortos su pagrindimu.

    `eligible` – kortos, kurias apskritai galima siūlyti išimti (ne žemės), su pavadinimais. Pasirinkto
    potinklio korta nesiūloma, net jei priklauso ir kitiems. Pirmiausia atsietos, tada kitų potinklių,
    tada jokiam potinkliui nepriklausančios kortos; savarankiškos be potinklio – sąrašo pabaigoje.
    """
    members: dict[str, list[int]] = defaultdict(list)
    for community in found:
        for card_id in community.card_ids:
            members[card_id].append(community.number)
    rows = []
    for card_id, name in eligible.items():
        numbers = members.get(card_id, [])
        card = graph.card(card_id)
        if selected in numbers or card.status == "unknown":
            continue
        reason = community_reason(card, numbers)
        group = 0 if reason == ISOLATED_REASON else 1 if numbers else 3 if reason == SELF_SUFFICIENT_REASON else 2
        rows.append(((group, name.casefold(), card_id), card_id, reason))
    return [(card_id, reason) for _, card_id, reason in sorted(rows)]


class SuggestionOut(BaseModel):
    oracle_id: str
    reason: str
    image: str | None = None


class CommunityOut(BaseModel):
    number: int
    size: int
    cards: list[str]
    top_cards: list[str]
    removals: list[SuggestionOut]   # pasirinkus šį potinklį siūlomos išimti kortos (AL-06)


class CommunitiesOut(BaseModel):
    analyzable: bool
    message: str | None = None
    k: int | None = None
    communities: list[CommunityOut] = []


@router.get("/api/decks/{deck_id}/communities", response_model=CommunitiesOut)
def deck_communities(deck_id: str, session: CurrentSession, db: Db, states: States, catalog: Catalog):
    """FR-28, SA-09: iki 5 sinergijų potinklių kartu su kiekvieno pasirinkimo šalinimo pasiūlymais,
    todėl sąsaja potinklį pasirinkus į serverį nebesikreipia (AL-06)."""
    owned, main = owned_main_cards(deck_id, session, db)
    db.rollback()
    if not main:
        return CommunitiesOut(analyzable=False, message=MSG_29)
    k = configured_community_k()
    try:
        metadata = catalog.payloads_for(set(main), ["name", "type_line", "card_faces", "image_url"])
    except CardCatalogUnavailable:
        raise HTTPException(503, "Kortų katalogas nepasiekiamas.") from None
    eligible = {}
    lands = {key for key in main if describe_card(key, metadata.get(key, {})).is_land}
    images = {key: card_image(payload) for key, payload in metadata.items()}
    for key in main:
        card = describe_card(key, metadata.get(key, {}))
        if card.name and str(metadata[key].get("type_line") or "").strip() and not card.is_land:
            eligible[key] = card.name
    graph = deck_graph(owned, main, states)
    if all(graph.card(card_id).status == "unknown" for card_id in graph.card_ids):
        raise HTTPException(503, UNAVAILABLE)
    found = graph.communities(k, MAX_COMMUNITIES, TOP_COMMUNITY_CARDS, lands)
    message = MSG_41 if not found else MSG_31 if len(found) == 1 else None
    return CommunitiesOut(analyzable=True, message=message, k=k, communities=[
        CommunityOut(number=c.number, size=len(c.card_ids), cards=list(c.card_ids), top_cards=list(c.top_card_ids),
                     removals=[SuggestionOut(oracle_id=card_id, reason=reason, image=images.get(card_id)) for card_id, reason
                               in purification_suggestions(graph, found, c.number, eligible)])
        for c in found
    ])

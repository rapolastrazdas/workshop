"""Sinergijų analizės komponentas «DI»: kaladės sinergijų grafas (FR-22, FR-29, SA-01–SA-05, SA-10).

Maršrutai apibrėžti sinchroninėmis funkcijomis, todėl „FastAPI“ juos vykdo atskiroje gijoje ir grafo
skaičiavimas neblokuoja kitų serverio užklausų (NFR-40).
"""

import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from ..data import vector
from ..data.database import Db
from ..data.models import Deck, DeckCard
from .auth import CurrentSession
from .decks import parse_deck_id
from .synergy_graph import GRAPHS, STATE_FIELDS, CardSynergy, Related, SynergyGraph, build_graph

router = APIRouter()
MSG_29 = "Kaladės analizei reikia bent vienos pagrindinės kortos."
UNAVAILABLE = "Sinergijų analizė šiuo metu nepasiekiama. Bandykite vėliau."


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

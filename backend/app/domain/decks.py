"""Kaladžių komponentas: kaladžių kūrimas, keitimas, trynimas, importas ir kortų redagavimas."""

import math
import os
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..data.database import Db
from ..data.models import Deck, DeckCard, User
from .auth import EXPIRED_SESSION, CurrentSession
from .card_catalog import MANA_COLORS, CardCatalog, CardCatalogUnavailable, get_card_catalog
from .card_list import ImportResult, UnrecognizedLine, parse_card_list
from .synergy_graph import forget_deck
from .card_list import (
    MAX_IMPORT_LENGTH, MAX_IMPORT_LINES, MAX_LINE_QUANTITY,
    ImportResult, UnrecognizedLine, parse_card_list,
)

router = APIRouter()
MAIN_CARD_LIMIT = int(os.getenv("MAIN_CARD_LIMIT", "500"))
if MAIN_CARD_LIMIT < 1:
    raise ValueError("MAIN_CARD_LIMIT must be positive")
MAX_CARD_QUANTITY = 2_147_483_647
LONG_NAME = "Pavadinimas negali būti ilgesnis nei 100 simbolių."
REQUIRED_NAME = "Užpildykite šį lauką."
TOO_MANY_LINES = "Kortų sąraše gali būti ne daugiau kaip 1 000 eilučių."
MAIN_LIMIT_ERROR = f"Kaladėje gali būti ne daugiau kaip {MAIN_CARD_LIMIT} pagrindinių kortų. Korta nepridėta."


class DeckOut(BaseModel):
    id: int
    name: str
    card_count: int
    colors: list[str]
    colors_known: bool


class DeckListOut(BaseModel):
    count: int
    decks: list[DeckOut]


class DeckCardPreviewOut(BaseModel):
    oracle_id: str
    name: str | None
    mana_cost: str | None
    mana_value: float | None
    is_land: bool


class DeckCardOut(DeckCardPreviewOut):
    list_name: Literal["main", "maybeboard"]
    quantity: int


class DeckGroupOut(BaseModel):
    label: str
    count: int
    cards: list[DeckCardOut]


class DeckDetailOut(DeckOut):
    cards: list[DeckCardOut]
    main_groups: list[DeckGroupOut]
    main_card_limit: int = MAIN_CARD_LIMIT


class DeckCreate(BaseModel):
    name: str = ""
    card_list: str = ""


class DeckSettings(BaseModel):
    name: str | None = None
    card_list: str = ""


class DeckDeletion(BaseModel):
    name: str


class CardListImport(BaseModel):
    card_list: str


class DeckWriteOut(BaseModel):
    deck: DeckOut
    import_result: ImportResult | None = None


Catalog = Annotated[CardCatalog, Depends(get_card_catalog)]


def summarize_decks(db: Session, decks: list[Deck], catalog: CardCatalog) -> list[DeckOut]:
    if not decks:
        return []
    main_cards = db.scalars(select(DeckCard).where(
        DeckCard.deck_id.in_([deck.id for deck in decks]), DeckCard.list_name == "main",
    )).all()
    oracle_ids = {card.oracle_id for card in main_cards}
    try:
        colors_by_card = catalog.colors_for(oracle_ids) if oracle_ids else {}
    except CardCatalogUnavailable:
        raise HTTPException(503, "Nepavyko gauti kortų duomenų. Bandykite dar kartą.") from None
    return deck_summaries(decks, main_cards, colors_by_card)


def deck_summaries(decks: list[Deck], main_cards: list[DeckCard], colors_by_card: dict[str, list[str]]) -> list[DeckOut]:
    counts = {deck.id: 0 for deck in decks}
    colors_by_deck: dict[int, set[str]] = {deck.id: set() for deck in decks}
    known = {deck.id: True for deck in decks}
    for card in main_cards:
        counts[card.deck_id] += card.quantity
        if card.oracle_id not in colors_by_card:
            known[card.deck_id] = False
        else:
            colors_by_deck[card.deck_id].update(colors_by_card[card.oracle_id])
    return [DeckOut(
        id=deck.id, name=deck.name, card_count=counts[deck.id],
        colors=[color for color in MANA_COLORS if color in colors_by_deck[deck.id]],
        colors_known=known[deck.id],
    ) for deck in decks]


def import_cards(db: Session, deck_id: int, card_list: str, catalog: CardCatalog) -> ImportResult:
    if len(card_list.splitlines()) > MAX_IMPORT_LINES:
        raise HTTPException(422, {"errors": {"card_list": TOO_MANY_LINES}})
    if len(card_list) > MAX_IMPORT_LENGTH:
        raise HTTPException(422, {"errors": {"card_list": "Kortų sąrašas per ilgas."}})
    lines, unrecognized = parse_card_list(card_list)
    try:
        oracle_ids = catalog.find_by_names({line.name for line in lines}) if lines else {}
    except CardCatalogUnavailable:
        raise HTTPException(503, "Nepavyko gauti kortų duomenų. Bandykite dar kartą.") from None
    result = ImportResult(unrecognized_lines=unrecognized, main_card_limit=MAIN_CARD_LIMIT)
    rows = db.scalars(select(DeckCard).where(DeckCard.deck_id == deck_id)).all()
    existing = {(row.oracle_id, row.list_name): row for row in rows}
    remaining = max(0, MAIN_CARD_LIMIT - sum(row.quantity for row in rows if row.list_name == "main"))
    for line in lines:
        oracle_id = oracle_ids.get(line.name)
        if oracle_id is None:
            result.unrecognized_lines.append(UnrecognizedLine(text=line.text, list_name=line.list_name))
            continue
        if line.list_name == "main":
            main = min(remaining, line.quantity)
            maybe = line.quantity - main
            remaining -= main
            result.moved_to_maybeboard += maybe
        else:
            main, maybe = 0, line.quantity
        for list_name, quantity in (("main", main), ("maybeboard", maybe)):
            if not quantity:
                continue
            key = (oracle_id, list_name)
            row = existing.get(key)
            if row is None:
                row = DeckCard(deck_id=deck_id, oracle_id=oracle_id, list_name=list_name, quantity=0)
                db.add(row)
                existing[key] = row
            if row.quantity + quantity > MAX_CARD_QUANTITY:
                raise HTTPException(422, {"errors": {"card_list": "Per didelis vienos kortos kiekis svarstomų kortų sąraše."}})
            row.quantity += quantity
        result.imported += line.quantity
    return result


def parse_deck_id(value: str) -> int:
    if not value.isascii() or not value.isdigit() or len(value) > 10 or not 0 < int(value) <= 2_147_483_647:
        raise HTTPException(404, "Kaladė nerasta.")
    return int(value)


@router.get("/api/decks", response_model=DeckListOut)
def decks(session: CurrentSession, db: Db, catalog: Catalog):
    owned = list(db.scalars(select(Deck).where(Deck.user_id == session.user_id).order_by(Deck.id.desc())))
    result = summarize_decks(db, owned, catalog)
    return DeckListOut(count=len(result), decks=result)


@router.post("/api/decks", response_model=DeckWriteOut, status_code=201)
def create_deck(data: DeckCreate, session: CurrentSession, db: Db, catalog: Catalog):
    name = data.name.strip() or "Nauja kaladė"
    if len(name) > 100:
        raise HTTPException(422, {"errors": {"name": LONG_NAME}})
    owner = db.scalar(select(User).where(User.id == session.user_id).with_for_update())
    if owner is None:
        raise HTTPException(401, EXPIRED_SESSION)
    deck = Deck(user_id=owner.id, name=name)
    db.add(deck)
    db.flush()
    result = import_cards(db, deck.id, data.card_list, catalog) if data.card_list else None
    db.flush()
    response = DeckWriteOut(deck=summarize_decks(db, [deck], catalog)[0], import_result=result)
    db.commit()
    return response


@router.post("/api/decks/{deck_id}/import", response_model=DeckWriteOut)
def import_into_deck(deck_id: str, data: CardListImport, session: CurrentSession, db: Db, catalog: Catalog):
    return update_deck(deck_id, DeckSettings(card_list=data.card_list), session, db, catalog)


@router.put("/api/decks/{deck_id}", response_model=DeckWriteOut)
@router.patch("/api/decks/{deck_id}", response_model=DeckWriteOut)
def update_deck(deck_id: str, data: DeckSettings, session: CurrentSession, db: Db, catalog: Catalog):
    owned = db.scalar(select(Deck).where(Deck.id == parse_deck_id(deck_id), Deck.user_id == session.user_id).with_for_update())
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    if "name" in data.model_fields_set:
        name = (data.name or "").strip()
        if not name or len(name) > 100:
            raise HTTPException(422, {"errors": {"name": LONG_NAME if name else REQUIRED_NAME}})
        owned.name = name
    result = import_cards(db, owned.id, data.card_list, catalog) if data.card_list else None
    db.flush()
    response = DeckWriteOut(deck=summarize_decks(db, [owned], catalog)[0], import_result=result)
    db.commit()
    if result is not None:
        forget_deck(owned.id)   # KD-12
    return response


@router.delete("/api/decks/{deck_id}")
def delete_deck(deck_id: str, data: DeckDeletion, session: CurrentSession, db: Db):
    owned = db.scalar(select(Deck).where(Deck.id == parse_deck_id(deck_id), Deck.user_id == session.user_id).with_for_update())
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    if data.name != owned.name:
        raise HTTPException(422, {"errors": {"name": "Įvestas pavadinimas nesutampa su kaladės pavadinimu."}})
    # The existing foreign key removes main and maybeboard entries atomically.
    db.delete(owned)
    db.commit()
    forget_deck(owned.id)
    return None


@router.get("/api/decks/{deck_id}", response_model=DeckDetailOut)
def deck(deck_id: str, session: CurrentSession, db: Db, catalog: Catalog):
    owned = db.scalar(select(Deck).where(Deck.id == parse_deck_id(deck_id), Deck.user_id == session.user_id))
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    return deck_detail(owned, db, catalog)


@router.get("/api/decks/{deck_id}/export")
def export_deck(deck_id: str, session: CurrentSession, db: Db, catalog: Catalog) -> dict[str, str]:
    detail = deck(deck_id, session, db, catalog)
    return {"text": export_deck_text(detail)}


def export_deck_text(detail: DeckDetailOut) -> str:
    main = [card for group in detail.main_groups for card in group.cards]
    maybeboard = [card for card in detail.cards if card.list_name == "maybeboard"]
    cards = main + maybeboard
    if any(not card.name for card in cards):
        raise HTTPException(503, "Nepavyko gauti kortų duomenų. Bandykite dar kartą.")

    section_lines = (2 if main else 1) if maybeboard else 0
    line_count = section_lines + sum((card.quantity + MAX_LINE_QUANTITY - 1) // MAX_LINE_QUANTITY for card in cards)
    if line_count > MAX_IMPORT_LINES:
        raise HTTPException(422, TOO_MANY_LINES)

    def lines(section: list[DeckCardOut]) -> list[str]:
        result = []
        for card in section:
            full, remainder = divmod(card.quantity, MAX_LINE_QUANTITY)
            result.extend([f"{MAX_LINE_QUANTITY} {card.name}"] * full)
            if remainder:
                result.append(f"{remainder} {card.name}")
        return result

    output = lines(main)
    if maybeboard:
        if output:
            output.append("")
        output.extend(["Svarstomos", *lines(maybeboard)])
    text = "\n".join(output)
    if len(text) > MAX_IMPORT_LENGTH:
        raise HTTPException(422, "Kortų sąrašas per ilgas.")
    return text


def describe_card(oracle_id: str, payload: dict) -> DeckCardPreviewOut:
    name = payload.get("name")
    mana_cost = payload.get("mana_cost")
    faces = payload.get("card_faces") or []
    if not mana_cost and faces:
        mana_cost = faces[0].get("mana_cost")
    mana_value = payload.get("mana_value", payload.get("cmc"))
    type_line = payload.get("type_line")
    # Use the front face's card types, without subtypes such as Land in a name.
    front_types = type_line.split("//", 1)[0].split("—", 1)[0].split() if isinstance(type_line, str) else []
    return DeckCardPreviewOut(
        oracle_id=oracle_id,
        name=name if isinstance(name, str) and name.strip() else None,
        mana_cost=mana_cost if isinstance(mana_cost, str) else None,
        mana_value=mana_value if type(mana_value) in (int, float) and math.isfinite(mana_value) and mana_value >= 0 else None,
        is_land="Land" in front_types,
    )


def deck_detail(owned: Deck, db: Session, catalog: CardCatalog):
    cards = list(db.scalars(select(DeckCard).where(DeckCard.deck_id == owned.id)
                            .order_by(DeckCard.list_name, DeckCard.oracle_id)))
    try:
        payloads = catalog.payloads_for(
            {card.oracle_id for card in cards},
            ["name", "mana_cost", "cmc", "mana_value", "type_line", "colors", "card_faces"],
        ) if cards else {}
    except CardCatalogUnavailable:
        raise HTTPException(503, "Nepavyko gauti kortų duomenų. Bandykite dar kartą.") from None

    summary = deck_summaries(
        [owned], [card for card in cards if card.list_name == "main"], CardCatalog.colors_from(payloads),
    )[0]
    details = [
        DeckCardOut(**describe_card(card.oracle_id, payloads.get(card.oracle_id, {})).model_dump(),
                    list_name=card.list_name, quantity=card.quantity)
        for card in cards
    ]
    details.sort(key=lambda card: ((card.name or "").casefold(), card.oracle_id))
    labels = ["0", "1", "2", "3", "4", "5", "6+", "Nežinoma manos vertė", "Žemės"]
    groups = [DeckGroupOut(label=label, count=0, cards=[]) for label in labels]
    for card in details:
        if card.list_name == "main":
            index = 8 if card.is_land else 7 if card.mana_value is None else min(6, int(card.mana_value))
            groups[index].cards.append(card)
            groups[index].count += card.quantity
    return DeckDetailOut(**summary.model_dump(), cards=details, main_groups=[group for group in groups if group.cards])


class CardChange(BaseModel):
    list_name: Literal["main", "maybeboard"]
    action: Literal["add", "decrease", "remove", "move"]


class CardEdit(CardChange):
    oracle_id: UUID


@router.patch("/api/decks/{deck_id}/cards/{oracle_id}", response_model=DeckDetailOut)
def change_card(deck_id: str, oracle_id: UUID, data: CardChange, session: CurrentSession, db: Db, catalog: Catalog):
    return edit_card(deck_id, CardEdit(oracle_id=oracle_id, **data.model_dump()), session, db, catalog)


@router.post("/api/decks/{deck_id}/cards", response_model=DeckDetailOut)
def edit_card(deck_id: str, data: CardEdit, session: CurrentSession, db: Db, catalog: Catalog):
    owned = db.scalar(select(Deck).where(Deck.id == parse_deck_id(deck_id),
                                         Deck.user_id == session.user_id).with_for_update())
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    oracle_id = str(data.oracle_id)
    card = db.get(DeckCard, (owned.id, oracle_id, data.list_name))
    target = None
    added_to_main = 0
    if data.action == "add" and data.list_name == "main":
        added_to_main = 1
    elif data.action == "move" and data.list_name == "maybeboard" and card:
        added_to_main = card.quantity
    if added_to_main:
        main_total = db.scalar(select(func.coalesce(func.sum(DeckCard.quantity), 0))
                               .where(DeckCard.deck_id == owned.id, DeckCard.list_name == "main"))
        if main_total + added_to_main > MAIN_CARD_LIMIT:
            raise HTTPException(409, MAIN_LIMIT_ERROR)
    if data.action == "add":
        if card is None:
            try:
                known = catalog.payloads_for({oracle_id}, ["name"])
            except CardCatalogUnavailable:
                raise HTTPException(503, "Kortų katalogas nepasiekiamas.") from None
            if oracle_id not in known:
                raise HTTPException(422, "Kortos nėra vietiniame kataloge.")
            db.add(DeckCard(deck_id=owned.id, oracle_id=oracle_id, list_name=data.list_name, quantity=1))
        else:
            card.quantity += 1
    elif card is None:
        raise HTTPException(409, "Kortos sąraše nėra.")
    elif data.action == "move":
        target_list = "maybeboard" if card.list_name == "main" else "main"
        target = db.get(DeckCard, (owned.id, oracle_id, target_list))
        if target is None:
            card.list_name = target_list
        else:
            target.quantity += card.quantity
            db.delete(card)
    elif data.action == "remove" or card.quantity == 1:
        db.delete(card)
    else:
        card.quantity -= 1
    if any(row and row.quantity > MAX_CARD_QUANTITY for row in (card, target)):
        raise HTTPException(409, "Per didelis vienos kortos kiekis svarstomų kortų sąraše.")
    db.flush()
    result = deck_detail(owned, db, catalog)
    db.commit()
    forget_deck(owned.id)   # KD-12
    return result

class SlotSwap(BaseModel):
    incoming: UUID
    outgoing: UUID


@router.post("/api/decks/{deck_id}/swap", response_model=DeckDetailOut)
def swap_cards(deck_id: str, data: SlotSwap, session: CurrentSession, db: Db, catalog: Catalog):
    owned = db.scalar(select(Deck).where(Deck.id == parse_deck_id(deck_id),
                                         Deck.user_id == session.user_id).with_for_update())
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    incoming, outgoing = str(data.incoming), str(data.outgoing)
    before = deck_detail(owned, db, catalog)
    if incoming == outgoing or not any(card.oracle_id == outgoing and card.list_name == "main"
                                       and card.name and not card.is_land for card in before.cards):
        raise HTTPException(409, "Pasirinkta korta nebetinka pakeitimui.")
    for card_id, source, destination in [(incoming, "maybeboard", "main"), (outgoing, "main", "maybeboard")]:
        row = db.get(DeckCard, (owned.id, card_id, source))
        if row is None:
            raise HTTPException(409, "Kortos sąraše nebėra.")
        target = db.get(DeckCard, (owned.id, card_id, destination))
        if target is None:
            db.add(DeckCard(deck_id=owned.id, oracle_id=card_id, list_name=destination, quantity=1))
        elif target.quantity >= MAX_CARD_QUANTITY:
            raise HTTPException(409, "Per didelis vienos kortos kiekis.")
        else:
            target.quantity += 1
        if row.quantity == 1:
            db.delete(row)
        else:
            row.quantity -= 1
    db.flush()
    result = deck_detail(owned, db, catalog)
    db.commit()
    forget_deck(owned.id)
    return result


class CardsChange(BaseModel):
    """KD-13: kelių pagrindinių kortų pakeitimas viena užklausa (kaladės išgryninimas, FR-28)."""
    action: Literal["remove", "move"]
    oracle_ids: list[UUID] = Field(min_length=1, max_length=1000)


@router.patch("/api/decks/{deck_id}/cards", response_model=DeckDetailOut)
def change_cards(deck_id: str, data: CardsChange, session: CurrentSession, db: Db, catalog: Catalog):
    """Visos nurodytų pagrindinių kortų kopijos išimamos arba perkeliamos į svarstomas vienoje transakcijoje."""
    owned = db.scalar(select(Deck).where(Deck.id == parse_deck_id(deck_id),
                                         Deck.user_id == session.user_id).with_for_update())
    if owned is None:
        raise HTTPException(404, "Kaladė nerasta.")
    oracle_ids = sorted({str(oracle_id) for oracle_id in data.oracle_ids})
    main = {row.oracle_id: row for row in db.scalars(select(DeckCard).where(
        DeckCard.deck_id == owned.id, DeckCard.list_name == "main", DeckCard.oracle_id.in_(oracle_ids)))}
    if len(main) != len(oracle_ids):
        db.rollback()
        raise HTTPException(409, "Kortos sąraše nėra.")
    maybeboard = {oracle_id: db.get(DeckCard, (owned.id, oracle_id, "maybeboard")) for oracle_id in oracle_ids} \
        if data.action == "move" else {}
    for oracle_id in oracle_ids:
        card, target = main[oracle_id], maybeboard.get(oracle_id)
        if data.action == "remove":
            db.delete(card)
        elif target is None:
            card.list_name = "maybeboard"
        else:
            if target.quantity + card.quantity > MAX_CARD_QUANTITY:
                db.rollback()
                raise HTTPException(409, "Per didelis vienos kortos kiekis svarstomų kortų sąraše.")
            target.quantity += card.quantity
            db.delete(card)
    db.flush()
    result = deck_detail(owned, db, catalog)
    db.commit()
    forget_deck(owned.id)   # KD-12
    return result

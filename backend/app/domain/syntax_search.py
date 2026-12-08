import hashlib
import os
import secrets
import time
from collections import OrderedDict, deque
from concurrent.futures import Future
from dataclasses import dataclass
from ipaddress import ip_address
from threading import Lock
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..data import scryfall
from . import semantic_search
from .card_catalog import CardCatalog, CardCatalogUnavailable, get_card_catalog

router = APIRouter()
CACHE_SECONDS = 24 * 60 * 60
CACHE_CARD_LIMIT = 75_000
CACHE_QUERY_LIMIT = 128
RATE_WINDOW = 60
RATE_LIMIT = int(os.getenv("SEARCH_REQUESTS_PER_MINUTE", "30"))
if RATE_LIMIT < 1:
    raise ValueError("SEARCH_REQUESTS_PER_MINUTE must be positive")
FIRST_PAGE_SIZE = 8
NEXT_PAGE_SIZE = 24
rate_key = secrets.token_bytes(32)


@dataclass(frozen=True)
class UpstreamPage:
    cards: list[dict]
    source_count: int
    total: int
    has_more: bool


cache: OrderedDict[tuple[str, int], tuple[float, UpstreamPage]] = OrderedDict()
in_flight: dict[tuple[str, int], Future[UpstreamPage]] = {}
recent_searches: OrderedDict[str, deque[float]] = OrderedDict()
lock = Lock()


def card_face(card):
    return {
        "name": card.get("name") or "",
        "type": card.get("type_line") or "",
        "mana_cost": card.get("mana_cost") or "",
        "text": card.get("oracle_text") or "",
        "image": card.get("image_url") or scryfall.display_image(card),
        "artist": card.get("artist"),
        "power": card.get("power"),
        "toughness": card.get("toughness"),
    }


def card_info(oracle_id, card):
    return {
        "id": oracle_id,
        **card_face(card),
        "faces": [card_face(face) for face in (card.get("card_faces") or [])],
    }


def limit_searches(request: Request):
    # Nginx replaces this header. Caddy supplies the remote address on
    # the internal production listener, and the backend is not published.
    address = request.headers.get("X-Workshop-Client-IP")
    try:
        client = str(ip_address(address)) if address else None
    except ValueError:
        client = None
    client = client or (request.client.host if request.client else "unknown")
    client = hashlib.blake2b(client.encode(), key=rate_key, digest_size=16).hexdigest()
    with lock:
        now = time.monotonic()
        cutoff = now - RATE_WINDOW
        while recent_searches and next(iter(recent_searches.values()))[-1] <= cutoff:
            recent_searches.popitem(last=False)
        history = recent_searches.setdefault(client, deque())
        while history and history[0] <= cutoff:
            history.popleft()
        if len(history) >= RATE_LIMIT:
            raise HTTPException(429, "Per daug paieškų. Palaukite minutę.",
                                headers={"Retry-After": str(max(1, int(history[0] + RATE_WINDOW - now + 1)))})
        history.append(now)
        recent_searches.move_to_end(client)


def fetch_page(query: str, page: int, catalog: CardCatalog) -> UpstreamPage:
    # Group the caller's expression so the required filters also apply to OR queries.
    filtered_query = f"({query}) game:paper -st:token -st:memorabilia -st:minigame -st:alchemy"
    data = scryfall.search_cards(filtered_query, page)
    cards = data.get("data", [])
    oracle_ids = {card["oracle_id"] for card in cards if card.get("oracle_id")}
    known = catalog.payloads_for(oracle_ids, ["name"]) if oracle_ids else {}
    results = []
    for card in cards:
        oracle_id = card.get("oracle_id")
        if oracle_id not in known:
            continue
        faces = card.get("card_faces") or [{}]
        images = card.get("image_uris") or faces[0].get("image_uris") or {}
        results.append({"id": oracle_id, "name": card["name"], "type": card["type_line"],
                        "image": images.get("grid") or images.get("jpeg") or images.get("normal"),
                        "info": card_info(oracle_id, card),
                        "mana_value": card.get("cmc")})
    return UpstreamPage(results, len(cards), data.get("total_cards", len(cards)), bool(data.get("has_more")))


def cached_page(query: str, page: int, catalog: CardCatalog) -> UpstreamPage:
    key = (query, page)
    with lock:
        now = time.monotonic()
        cached = cache.get(key)
        if cached and cached[0] > now:
            cache.move_to_end(key)
            return cached[1]
        cache.pop(key, None)
        pending = in_flight.get(key)
        if pending is None:
            pending = in_flight[key] = Future()
            first = True
        else:
            first = False
    if not first:
        return pending.result()
    try:
        result = fetch_page(query, page, catalog)
        with lock:
            cache[key] = (time.monotonic() + CACHE_SECONDS, result)
            size = sum(len(entry[1].cards) for entry in cache.values())
            while len(cache) > 1 and (len(cache) > CACHE_QUERY_LIMIT or size > CACHE_CARD_LIMIT):
                _, (_, evicted) = cache.popitem(last=False)
                size -= len(evicted.cards)
        pending.set_result(result)
        return result
    except Exception as error:
        pending.set_exception(error)
        raise
    finally:
        with lock:
            in_flight.pop(key)


def collect_window(query: str, page: int, catalog: CardCatalog) -> dict:
    first = cached_page(query, 1, catalog)
    cards = {card["id"]: card for card in first.cards}
    upstream = first
    source_count = first.source_count
    start = 0 if page == 1 else min(FIRST_PAGE_SIZE, len(cards)) + (page - 2) * NEXT_PAGE_SIZE
    end = FIRST_PAGE_SIZE if page == 1 else start + NEXT_PAGE_SIZE
    upstream_number = 1
    while page > 1 and len(cards) < end and upstream.has_more:
        upstream_number += 1
        upstream = cached_page(query, upstream_number, catalog)
        source_count += upstream.source_count
        for card in upstream.cards:
            cards.setdefault(card["id"], card)
    total = len(cards)
    if upstream.has_more:
        total += max(1, first.total - source_count)
    return {"cards": list(cards.values())[start:end], "total": total,
            "more": upstream.has_more or end < len(cards), "total_is_estimate": upstream.has_more}


SEARCH_FIELDS = ["name", "type_line", "mana_cost", "oracle_text", "image_url", "card_faces",
                 "artist", "power", "toughness", "cmc"]


def semantic_window(query: str, page: int, catalog: CardCatalog) -> dict:
    """FR-19: pagal panašumą surikiuotos kortos po 8, o paprašius – po 24 kitas."""
    matches = semantic_search.search(query)
    start = 0 if page == 1 else FIRST_PAGE_SIZE + (page - 2) * NEXT_PAGE_SIZE
    end = FIRST_PAGE_SIZE if page == 1 else start + NEXT_PAGE_SIZE
    window = matches[start:end]
    payloads = catalog.payloads_for({match.card_id for match in window}, SEARCH_FIELDS)
    cards = []
    for match in window:
        payload = payloads.get(match.card_id)
        if payload is None:
            continue
        faces = payload.get("card_faces") or []
        cards.append({
            "id": match.card_id, "name": payload.get("name") or "", "type": payload.get("type_line") or "",
            "image": payload.get("image_url") or (faces[0].get("image_url") if faces else None),
            "info": card_info(match.card_id, payload), "mana_value": payload.get("cmc"),
            "match_text": match.ability_text, "similarity": round(match.similarity, 4),
        })
    return {"cards": cards, "total": len(matches), "more": end < len(matches), "total_is_estimate": False}


@router.get("/api/cards/search")
def search(request: Request, q: str = Query(min_length=1, max_length=950),
           page: int = Query(default=1, ge=1), mode: Literal["syntax", "natural", "similar"] = "syntax",
           catalog: CardCatalog = Depends(get_card_catalog)):
    query = q.strip()
    if not query:
        raise HTTPException(422, "Įveskite paieškos užklausą.")
    if mode == "natural" and len(query) > semantic_search.MAX_QUERY_LENGTH:
        raise HTTPException(422, "Užklausa gali būti ne ilgesnė nei 200 simbolių.")
    if mode == "similar":
        return search_similar(request, query, page, catalog)
    limit_searches(request)
    if mode == "natural":
        try:
            return semantic_window(query, page, catalog)
        except (semantic_search.SemanticSearchUnavailable, CardCatalogUnavailable):
            raise HTTPException(503, "Kortų paieška laikinai neveikia. Bandykite vėliau.") from None
    try:
        return collect_window(query, page, catalog)
    except scryfall.InvalidSearch:
        raise HTTPException(400, "Užklausa neteisinga. Patikrinkite sintaksę.") from None
    except (httpx.HTTPError, ValueError, KeyError, CardCatalogUnavailable):
        raise HTTPException(503, "Kortų paieška laikinai neveikia. Bandykite vėliau.") from None


def search_similar(request: Request, name: str, page: int, catalog: CardCatalog) -> dict:
    """Režimas „Panašios kortos“ (FR-20, NI-15); taikoma ta pati užklausų riba (NFR-68)."""
    from . import similar_search

    if len(name) > similar_search.NAME_LIMIT:
        raise HTTPException(422, f"Kortos pavadinimas gali būti ne ilgesnis nei {similar_search.NAME_LIMIT} simbolių.")
    limit_searches(request)
    try:
        return similar_search.search_page(name, page, catalog)
    except (similar_search.SimilarUnavailable, CardCatalogUnavailable):
        raise HTTPException(503, "Kortų paieška laikinai neveikia. Bandykite vėliau.") from None


@router.get("/api/cards/{oracle_id}")
def details(oracle_id: UUID, catalog: CardCatalog = Depends(get_card_catalog)):
    card_id = str(oracle_id)
    try:
        cards = catalog.payloads_for({card_id}, [
            "name", "type_line", "mana_cost", "oracle_text", "image_url", "card_faces",
            "artist", "power", "toughness",
        ])
    except CardCatalogUnavailable:
        raise HTTPException(503, "Kortų katalogas laikinai nepasiekiamas.") from None
    if card_id not in cards:
        raise HTTPException(404, "Kortos informacija nerasta.")
    return card_info(card_id, cards[card_id])

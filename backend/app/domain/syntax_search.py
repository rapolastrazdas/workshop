import time
from collections import OrderedDict, deque
from concurrent.futures import Future
from ipaddress import ip_address
from threading import Lock
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..data import scryfall
from .card_catalog import CardCatalog, CardCatalogUnavailable, get_card_catalog

router = APIRouter()
CACHE_SECONDS = 24 * 60 * 60
CACHE_CARD_LIMIT = 75_000
CACHE_QUERY_LIMIT = 128
RATE_WINDOW = 60
RATE_LIMIT = 30
FIRST_PAGE_SIZE = 8
NEXT_PAGE_SIZE = 24
cache: OrderedDict[str, tuple[float, list[dict]]] = OrderedDict()
in_flight: dict[str, Future[list[dict]]] = {}
recent_searches: OrderedDict[str, deque[float]] = OrderedDict()
lock = Lock()


def card_face(card):
    return {
        "name": card.get("name") or "",
        "type": card.get("type_line") or "",
        "mana_cost": card.get("mana_cost") or "",
        "text": card.get("oracle_text") or "",
        "image": card.get("image_url") or (card.get("image_uris") or {}).get("normal"),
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


def collect_results(query: str, catalog: CardCatalog) -> list[dict]:
    # Group the caller's expression so the required filters also apply to OR queries.
    filtered_query = f"({query}) game:paper -is:funny"
    results = []
    seen = set()
    upstream_page = 1
    while True:
        data = scryfall.search_cards(filtered_query, upstream_page)
        cards = data.get("data", [])
        oracle_ids = {card["oracle_id"] for card in cards if card.get("oracle_id")}
        known = catalog.payloads_for(oracle_ids, ["name"]) if oracle_ids else {}
        for card in cards:
            oracle_id = card.get("oracle_id")
            if oracle_id not in known or oracle_id in seen:
                continue
            seen.add(oracle_id)
            faces = card.get("card_faces") or [{}]
            images = card.get("image_uris") or faces[0].get("image_uris") or {}
            results.append({"id": oracle_id, "name": card["name"], "type": card["type_line"],
                            "image": images.get("small"), "info": card_info(oracle_id, card),
                            "mana_value": card.get("cmc")})
        if not data.get("has_more"):
            return results
        upstream_page += 1


def cached_results(query: str, catalog: CardCatalog) -> list[dict]:
    with lock:
        now = time.monotonic()
        cached = cache.get(query)
        if cached and cached[0] > now:
            cache.move_to_end(query)
            return cached[1]
        cache.pop(query, None)
        pending = in_flight.get(query)
        if pending is None:
            pending = in_flight[query] = Future()
            first = True
        else:
            first = False
    if not first:
        return pending.result()
    try:
        cards = collect_results(query, catalog)
        with lock:
            cache[query] = (time.monotonic() + CACHE_SECONDS, cards)
            size = sum(len(entry[1]) for entry in cache.values())
            while len(cache) > 1 and (len(cache) > CACHE_QUERY_LIMIT or size > CACHE_CARD_LIMIT):
                _, (_, evicted) = cache.popitem(last=False)
                size -= len(evicted)
        pending.set_result(cards)
        return cards
    except Exception as error:
        pending.set_exception(error)
        raise
    finally:
        with lock:
            in_flight.pop(query)


@router.get("/api/cards/search")
def search(request: Request, q: str = Query(min_length=1, max_length=950),
           page: int = Query(default=1, ge=1), catalog: CardCatalog = Depends(get_card_catalog)):
    query = q.strip()
    if not query:
        raise HTTPException(422, "Įveskite paieškos užklausą.")
    limit_searches(request)
    try:
        cards = cached_results(query, catalog)
    except scryfall.InvalidSearch:
        raise HTTPException(400, "Užklausa neteisinga. Patikrinkite sintaksę.") from None
    except (httpx.HTTPError, ValueError, KeyError, CardCatalogUnavailable):
        raise HTTPException(503, "Kortų paieška laikinai neveikia. Bandykite vėliau.") from None
    start = 0 if page == 1 else FIRST_PAGE_SIZE + (page - 2) * NEXT_PAGE_SIZE
    end = FIRST_PAGE_SIZE if page == 1 else start + NEXT_PAGE_SIZE
    return {"cards": cards[start:end], "total": len(cards), "more": end < len(cards)}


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

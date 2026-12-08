"""„Scryfall“ klientas: vienintelis kelias į „Scryfall“ API (NFR-17).

Čia laikomi API adresai, užklausų antraštės ir užklausų dažnio riba,
todėl „Scryfall“ naudojimo taisyklės užtikrinamos vienoje vietoje.
"""

import time
from threading import Lock
from typing import BinaryIO

import httpx

API_URL = "https://api.scryfall.com"
BULK_DATA_URL = f"{API_URL}/bulk-data"
HEADERS = {"User-Agent": "UrzasWorkshop/1.0", "Accept": "application/json"}
# „Scryfall“ prašo vidutiniškai ne daugiau kaip 10 užklausų per sekundę.
MIN_REQUEST_INTERVAL = 0.11

_lock = Lock()
_last_request = 0.0


class InvalidSearch(Exception):
    pass


def display_image(card: dict) -> str | None:
    images = card.get("image_uris") or {}
    return (images.get("display") or images.get("large") or images.get("grid")
            or images.get("jpeg") or images.get("normal"))


def _wait_for_turn() -> None:
    global _last_request
    with _lock:
        now = time.monotonic()
        time.sleep(max(0, _last_request + MIN_REQUEST_INTERVAL - now))
        _last_request = time.monotonic()


def search_cards(query: str, page: int) -> dict:
    """Fetch one alphabetically ordered page of Scryfall search results."""
    _wait_for_turn()
    response = httpx.get(f"{API_URL}/cards/search", params={"q": query, "page": page, "order": "name"},
                         headers=HEADERS, timeout=10)
    if response.status_code == 400:
        raise InvalidSearch
    if response.status_code == 404:
        return {}
    return response.raise_for_status().json()


def bulk_client() -> httpx.Client:
    """Klientas masinių duomenų failams atsisiųsti (kortų atnaujinimo užduotis)."""
    return httpx.Client(headers=HEADERS, timeout=60, follow_redirects=True)


def oracle_cards_descriptor(source: httpx.Client) -> dict:
    """„Oracle Cards“ masinių duomenų failo aprašas: atnaujinimo laikas ir atsisiuntimo adresai."""
    response = source.get(BULK_DATA_URL)
    response.raise_for_status()
    return next(row for row in response.json()["data"] if row["type"] == "oracle_cards")


def download_to(source: httpx.Client, url: str, target: BinaryIO) -> None:
    """Atsisiunčia masinių duomenų failą dalimis į atvirą failą."""
    with source.stream("GET", url) as response:
        response.raise_for_status()
        for block in response.iter_bytes(chunk_size=256 * 1024):
            target.write(block)

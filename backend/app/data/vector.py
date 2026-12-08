"""Vektorinių duomenų valdymo komponentas: visa prieiga prie „Qdrant“ (NFR-06).

Kiti komponentai „Qdrant“ REST API tiesiogiai nekviečia: kortų katalogas
skaito kortų taškus per CardPoints, o kortų atnaujinimo užduotis kuria
kolekcijas ir įrašo taškus šio modulio funkcijomis.
"""

import logging
import os
from collections.abc import Iterator
from urllib.parse import quote

import httpx

LOG = logging.getLogger(__name__)
PAGE_SIZE = 256
# Klaidos, reiškiančios, kad duomenų iš „Qdrant“ gauti nepavyko.
ERRORS = (httpx.HTTPError, KeyError, TypeError, ValueError)


class CollectionMissing(Exception):
    """Kolekcijos dar nėra, pvz., kortų katalogas dar neįkeltas."""


def qdrant_url() -> str:
    return os.getenv("QDRANT_URL", "http://127.0.0.1:6333")


def cards_collection() -> str:
    return os.getenv("QDRANT_CARDS_COLLECTION", "cards")


def states_collection() -> str:
    """Kortų būsenų vektorių kolekcijos (alias) pavadinimas (NI-25.5)."""
    return os.getenv("QDRANT_STATES_COLLECTION", "card_states")


def collection_path(name: str) -> str:
    return f"/collections/{quote(name, safe='')}"


def connect(base_url: str | None = None, timeout: float = 5.0, **kwargs) -> httpx.Client:
    return httpx.Client(base_url=base_url or qdrant_url(), timeout=timeout, **kwargs)


# --- Kortų taškų skaitymas (kortų katalogo komponentas) ---

class CardPoints:
    """Kortų taškų skaitymas; kol naujas alias nesukurtas, skaitoma atsarginė kolekcija."""

    def __init__(self, base_url: str, collection: str, fallback_collection: str | None = None):
        self.base_url = base_url
        self.collection = collection
        self.fallback_collection = fallback_collection

    def _post(self, client: httpx.Client, endpoint: str, body: dict) -> httpx.Response:
        response = client.post(f"{collection_path(self.collection)}/{endpoint}", json=body)
        if response.status_code == 404 and self.fallback_collection:
            return client.post(f"{collection_path(self.fallback_collection)}/{endpoint}", json=body)
        return response

    def retrieve(self, ids: list[str], fields: list[str]) -> dict[str, dict]:
        """Taškų naudingoji informacija pagal ID, užklausomis po PAGE_SIZE."""
        result = {}
        with connect(self.base_url) as client:
            for offset in range(0, len(ids), PAGE_SIZE):
                response = self._post(
                    client, "points",
                    {"ids": ids[offset:offset + PAGE_SIZE], "with_payload": fields, "with_vector": False},
                )
                if response.status_code == 404:
                    raise CollectionMissing
                response.raise_for_status()
                for point in response.json()["result"]:
                    result[str(point["id"])] = point.get("payload") or {}
        return result

    def scroll_matching(self, field: str, values: list[str], fields: list[str],
                        chunk: int = 128, with_vector: bool = False) -> Iterator[dict]:
        """Visi taškai, kurių raktažodžio laukas sutampa su bent viena reikšme."""
        with connect(self.base_url) as client:
            for start in range(0, len(values), chunk):
                requested = sorted(set(values[start:start + chunk]))
                offset = None
                while True:
                    body = {
                        "filter": {"must": [{"key": field, "match": {"any": requested}}]},
                        "limit": PAGE_SIZE, "with_payload": fields, "with_vector": with_vector,
                    }
                    if offset is not None:
                        body["offset"] = offset
                    response = self._post(client, "points/scroll", body)
                    if response.status_code == 404:
                        raise CollectionMissing
                    response.raise_for_status()
                    page = response.json()["result"]
                    yield from page["points"]
                    offset = page.get("next_page_offset")
                    if offset is None:
                        break


# --- Kolekcijų valdymas ir rašymas (kortų atnaujinimo užduotis) ---

def request(client: httpx.Client, method: str, path: str, **kwargs):
    response = client.request(method, path, **kwargs)
    if response.is_error:
        LOG.error("Qdrant %s %s: %s", method, path, response.text[:500])
    response.raise_for_status()
    return response.json()["result"]


def aliases(client: httpx.Client) -> dict[str, str]:
    return {
        row["alias_name"]: row["collection_name"]
        for row in request(client, "GET", "/aliases")["aliases"]
    }


def update_aliases(client: httpx.Client, actions: list[dict]) -> None:
    request(client, "POST", "/collections/aliases", json={"actions": actions})


def collection_exists(client: httpx.Client, name: str) -> bool:
    return request(client, "GET", f"{collection_path(name)}/exists")["exists"]


def collection_metadata(client: httpx.Client, name: str) -> dict:
    return request(client, "GET", collection_path(name))["config"].get("metadata") or {}


def list_collections(client: httpx.Client) -> list[str]:
    return [row["name"] for row in request(client, "GET", "/collections")["collections"]]


def create_collection(client: httpx.Client, name: str, vectors: dict, metadata: dict) -> None:
    request(client, "PUT", collection_path(name), json={
        "vectors": vectors, "on_disk_payload": True, "metadata": metadata,
    })


def delete_collection(client: httpx.Client, name: str) -> None:
    request(client, "DELETE", collection_path(name))


def create_keyword_index(client: httpx.Client, name: str, field: str) -> None:
    request(client, "PUT", f"{collection_path(name)}/index", params={"wait": "true"},
            json={"field_name": field, "field_schema": "keyword"})


def upsert_points(client: httpx.Client, name: str, points: list[dict]) -> None:
    request(client, "PUT", f"{collection_path(name)}/points", params={"wait": "true"},
            json={"points": points})


def scroll_all(client: httpx.Client, name: str, with_vectors: bool) -> Iterator[list[dict]]:
    """Visi kolekcijos taškai dalimis po PAGE_SIZE."""
    offset = None
    while True:
        query = {"limit": PAGE_SIZE, "with_payload": True, "with_vector": with_vectors}
        if offset is not None:
            query["offset"] = offset
        page = request(client, "POST", f"{collection_path(name)}/points/scroll", json=query)
        yield page["points"]
        offset = page["next_page_offset"]
        if offset is None:
            break


def delete_points(client: httpx.Client, name: str, ids: list[str]) -> None:
    if ids:
        request(client, "POST", f"{collection_path(name)}/points/delete", params={"wait": "true"},
                json={"points": ids})


def search(client: httpx.Client, name: str, query: list[float], limit: int,
           must: list[dict] | None = None, score_threshold: float | None = None,
           must_not: list[dict] | None = None, with_payload: bool | list[str] = True) -> list[dict]:
    """Artimiausi taškai pagal vektorių (kosinusinis panašumas), su naudingąja informacija.
    Nurodžius slenkstį, grąžinami tik taškai, kurių panašumas jį pasiekia (VD-04)."""
    body = {"query": query, "limit": limit, "with_payload": with_payload}
    if score_threshold is not None:
        body["score_threshold"] = score_threshold
    if must or must_not:
        body["filter"] = {key: value for key, value in (("must", must), ("must_not", must_not)) if value}
    return request(client, "POST", f"{collection_path(name)}/points/query", json=body)["points"]


def matching_points(client: httpx.Client, name: str, query: list[float], threshold: float,
                    filters: dict, fields: list[str]) -> Iterator[dict]:
    """Perskaito visus slenkstį pasiekiančius taškus dalimis."""
    offset = 0
    while True:
        body = {"query": query, "score_threshold": threshold, "filter": filters,
                "params": {"exact": True}, "with_payload": fields, "limit": PAGE_SIZE, "offset": offset}
        points = request(client, "POST", f"{collection_path(name)}/points/query", json=body)["points"]
        yield from points
        if len(points) < PAGE_SIZE:
            return
        offset += len(points)

"""Panašių kortų paieška «DI» (FR-20, UC-07, NI-15).

Pasirinkta korta randama pagal pavadinimą taip pat, kaip importuojant sąrašą (FR-08). Kiekvienai jos
būsenai „Qdrant“ duomenų bazėje ieškoma artimiausių kitų kortų tos pačios rūšies būsenų (reikalaujama ↔
reikalaujama, kuriama ↔ kuriama). Kortos panašumas – pasirinktos kortos būsenų geriausių atitikmenų
vidurkis. Vektoriai apskaičiuoti iš anksto (NFR-39), todėl realiuoju laiku nieko nevektorizuojama.

Pasirinktos kortos būsenos atitikmuo kitoje kortoje gali būti ir kelių tos kortos būsenų derinys
(kaip NI-14 semantinėje paieškoje): pvz., vieną pasirinktos kortos būseną gali atitikti kitos kortos
kūno ir gebėjimo būsenos kartu. Derinys sudaromas godžiai, iš ne daugiau kaip MAX_COMBINED_STATES būsenų,
kurių normuota vektorių suma artimiausia pasirinktos kortos būsenai.

Kandidatai atrenkami „Qdrant“ užklausomis su slenksčiu, sumažintu SIMILAR_CARDS_CANDIDATE_MARGIN (derinys
gali pasiekti slenkstį, nors nė viena atskira būsena jo nepasiekia), o jų panašumas tiksliai
perskaičiuojamas iš visų jų būsenų vektorių.
"""

import os
import time
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock
from uuid import UUID

import numpy as np

from ..data import vector
from .card_catalog import CardCatalog
from .card_list import normalize_card_name

NAME_LIMIT = 150
# Kiek artimiausių būsenų imama kiekvienai pasirinktos kortos būsenai (kandidatų atrankai).
CANDIDATE_LIMIT = 1000
# Kandidatų paieška su slenksčiu, sumažintu šiuo dydžiu: kelių būsenų derinys gali pasiekti slenkstį,
# nors nė viena kitos kortos būsena atskirai jo nepasiekia (SIMILAR_CARDS_CANDIDATE_MARGIN).
DEFAULT_CANDIDATE_MARGIN = 0.15
MAX_COMBINED_STATES = 3
MIN_COMBINATION_GAIN = 0.01
MAX_SHOWN_TEXTS = 3
STATE_FIELDS = ["card_id", "kind", "text", "ability_text"]
CARD_FIELDS = ["name", "type_line", "mana_cost", "oracle_text", "image_url", "card_faces",
               "artist", "power", "toughness", "cmc"]
CACHE_SECONDS = 10 * 60
CACHE_LIMIT = 64


class SimilarUnavailable(Exception):
    """Kortų būsenų vektorių nėra arba „Qdrant“ nepasiekiama."""


@dataclass(frozen=True)
class Similar:
    card_id: str
    similarity: float
    ability_text: str      # panaudotų būsenų gebėjimų originalūs tekstai, atskirti „ / “


def configured_threshold(model_threshold: float) -> float:
    """NFR-56: panašių kortų slenkstis laikomas konfigūracijoje; tuščias – parinktas su modeliu."""
    value = os.getenv("SIMILAR_CARDS_THRESHOLD", "").strip()
    return float(value) if value else float(model_threshold)


def candidate_margin() -> float:
    value = float(os.getenv("SIMILAR_CARDS_CANDIDATE_MARGIN", str(DEFAULT_CANDIDATE_MARGIN)))
    if value < 0:
        raise ValueError("SIMILAR_CARDS_CANDIDATE_MARGIN must not be negative")
    return value


def _unit(rows: list[list[float]]) -> np.ndarray:
    matrix = np.array(rows, dtype=np.float64)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1, norms)


def explanation(point: dict) -> str:
    """Gebėjimo originalus tekstas; kortos kūno būsenai be gebėjimo – būsenos tekstas be priešdėlio."""
    payload = point.get("payload") or {}
    text = str(payload.get("ability_text") or payload.get("text") or "")
    for prefix in ("Creates: ", "Requires: "):
        if text.startswith(prefix):
            return text[len(prefix):]
    return text


def best_match(target: np.ndarray, vectors: np.ndarray) -> tuple[float, list[int]]:
    """Geriausias vienos būsenos atitikmuo tarp kitos kortos tos pačios rūšies būsenų.

    Atitikmuo gali būti ir kelių tos kortos būsenų derinys: prie artimiausios būsenos godžiai
    pridedama ta, kuri labiausiai priartina normuotą vektorių sumą prie būsenos (ne daugiau kaip
    MAX_COMBINED_STATES, kiekviena turi pagerinti panašumą bent MIN_COMBINATION_GAIN). Grąžinamas
    panašumas ir panaudotų būsenų indeksai (pirmoji – artimiausia atskira būsena)."""
    scores = vectors @ target
    first = int(np.argmax(scores))
    best, chosen = float(scores[first]), [first]
    total = vectors[first].copy()
    while len(chosen) < min(MAX_COMBINED_STATES, len(vectors)):
        rest = [i for i in range(len(vectors)) if i not in chosen]
        sums = total + vectors[rest]
        norms = np.linalg.norm(sums, axis=1)
        gains = np.where(norms > 0, (sums @ target) / np.where(norms == 0, 1, norms), -np.inf)
        pick = int(np.argmax(gains))
        if float(gains[pick]) < best + MIN_COMBINATION_GAIN:
            break
        best = float(gains[pick])
        chosen.append(rest[pick])
        total = sums[pick]
    return best, chosen


def rank_similar(card_id: str, chosen: list[dict], candidates: list[dict], threshold: float) -> list[Similar]:
    """Kortos, panašios į pasirinktą. Taškai – „Qdrant“ būsenų taškai su vektoriais ir naudingąja informacija.

    Kiekvienai pasirinktos kortos būsenai imamas geriausias kitos kortos tos pačios rūšies būsenos
    arba kelių jos būsenų derinio atitikmuo (best_match; jei tokios rūšies būsenų nėra – 0); kortos
    panašumas – šių atitikmenų vidurkis. Paaiškinime – panaudotų būsenų tekstai, pradedant
    geriausiais atitikmenimis. Pati pasirinkta korta neįtraukiama. Rikiuojama mažėjančiu panašumu,
    po to pagal kortos ID.
    """
    own = [p for p in chosen if p.get("vector") is not None]
    if not own:
        return []
    own_vectors = _unit([p["vector"] for p in own])
    own_kinds = [str(p["payload"]["kind"]) for p in own]
    by_card: dict[str, dict[str, dict]] = {}
    for point in candidates:
        other = str(point["payload"]["card_id"])
        if other != card_id and point.get("vector") is not None:
            by_card.setdefault(other, {})[str(point["id"])] = point
    result = []
    for other, points in by_card.items():
        states = sorted(points.values(), key=lambda p: str(p["id"]))
        vectors = _unit([p["vector"] for p in states])
        kinds = np.array([str(p["payload"]["kind"]) for p in states])
        total = 0.0
        used: list[tuple[float, int, list[int]]] = []
        for row, kind in enumerate(own_kinds):
            same = np.flatnonzero(kinds == kind)
            if not len(same):
                continue
            score, picked = best_match(own_vectors[row], vectors[same])
            total += score
            used.append((score, row, [int(same[i]) for i in picked]))
        similarity = total / len(own)
        if similarity < threshold:
            continue
        texts: list[str] = []
        for _, _, picked in sorted(used, key=lambda item: (-item[0], item[1])):
            texts.extend(explanation(states[i]) for i in picked)
        shown = [text for text in dict.fromkeys(texts) if text][:MAX_SHOWN_TEXTS]
        result.append(Similar(other, round(similarity, 6), " / ".join(shown)))
    result.sort(key=lambda item: (-item.similarity, item.card_id))
    return result


class StateIndex:
    """Kortų būsenos su vektoriais „Qdrant“ duomenų bazėje (per vektorinių duomenų valdymo komponentą)."""

    def __init__(self, base_url: str | None = None, collection: str | None = None):
        self.base_url = base_url or vector.qdrant_url()
        self.collection = collection or vector.states_collection()

    def snapshot(self) -> tuple["StateIndex", str, float]:
        try:
            with vector.connect(self.base_url) as client:
                name = vector.aliases(client).get(self.collection, self.collection)
                metadata = vector.collection_metadata(client, name)
            return StateIndex(self.base_url, name), str(metadata["model_version"]), float(metadata["threshold"])
        except vector.ERRORS as error:
            raise SimilarUnavailable from error

    def states_for(self, card_ids: list[str]) -> list[dict]:
        if not card_ids:
            return []
        points = vector.CardPoints(self.base_url, self.collection)
        try:
            return list(points.scroll_matching("card_id", card_ids, STATE_FIELDS, with_vector=True))
        except (vector.CollectionMissing, *vector.ERRORS) as error:
            raise SimilarUnavailable from error

    def candidates(self, card_id: str, chosen: list[dict], threshold: float) -> list[str]:
        found: set[str] = set()
        try:
            with vector.connect(self.base_url) as client:
                for point in chosen:
                    if point.get("vector") is None:
                        continue
                    hits = vector.search(
                        client, self.collection, point["vector"], CANDIDATE_LIMIT,
                        must=[{"key": "kind", "match": {"value": point["payload"]["kind"]}}],
                        must_not=[{"key": "card_id", "match": {"value": card_id}}],
                        score_threshold=threshold - candidate_margin(), with_payload=["card_id"],
                    )
                    found.update(str(hit["payload"]["card_id"]) for hit in hits)
        except vector.ERRORS as error:
            raise SimilarUnavailable from error
        found.discard(card_id)
        return sorted(found)

    def similar(self, card_id: str, threshold: float) -> list[Similar]:
        chosen = self.states_for([card_id])
        if not chosen:
            return []
        candidates = self.candidates(card_id, chosen, threshold)
        return rank_similar(card_id, chosen, self.states_for(candidates), threshold)


cache: OrderedDict[tuple[str, str, str, float], tuple[float, list[Similar]]] = OrderedDict()
lock = Lock()


def similar_cards(card_id: str, index: StateIndex) -> list[Similar]:
    """Panašios kortos; rezultatas trumpai laikomas atmintyje, kad „Rodyti daugiau“ neskaičiuotų iš naujo."""
    snapshot, model_version, model_threshold = index.snapshot()
    threshold = configured_threshold(model_threshold)
    key = (snapshot.collection, card_id, model_version, threshold)
    with lock:
        cached = cache.get(key)
        if cached and cached[0] > time.monotonic():
            cache.move_to_end(key)
            return cached[1]
    result = snapshot.similar(card_id, threshold)
    with lock:
        cache[key] = (time.monotonic() + CACHE_SECONDS, result)
        while len(cache) > CACHE_LIMIT:
            cache.popitem(last=False)
    return result


def find_card(name: str, catalog: CardCatalog) -> str | None:
    key = normalize_card_name(name)
    found = catalog.find_by_names({key}) if key else {}
    return str(UUID(found[key])) if key in found else None


def get_state_index() -> StateIndex:
    return StateIndex()


def search_page(name: str, page: int, catalog: CardCatalog, index: StateIndex | None = None) -> dict:
    """Vienas rezultatų puslapis tuo pačiu formatu kaip sintaksės paieška (8, po to po 24)."""
    from .syntax_search import FIRST_PAGE_SIZE, NEXT_PAGE_SIZE, card_info

    card_id = find_card(name, catalog)
    ranked = similar_cards(card_id, index or get_state_index()) if card_id else []
    start = 0 if page == 1 else FIRST_PAGE_SIZE + (page - 2) * NEXT_PAGE_SIZE
    end = FIRST_PAGE_SIZE if page == 1 else start + NEXT_PAGE_SIZE
    window = ranked[start:end]
    payloads = catalog.payloads_for({item.card_id for item in window}, CARD_FIELDS)
    cards = []
    for item in window:
        payload = payloads.get(item.card_id)
        if payload is None:
            continue
        info = card_info(item.card_id, payload)
        cards.append({"id": item.card_id, "name": info["name"], "type": info["type"],
                      "image": info["image"] or next((f["image"] for f in info["faces"] if f["image"]), None),
                      "info": info, "mana_value": payload.get("cmc"),
                      "similarity": item.similarity, "match_text": item.ability_text})
    return {"cards": cards, "total": len(ranked), "more": end < len(ranked), "total_is_estimate": False}

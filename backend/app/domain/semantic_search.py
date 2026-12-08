"""Semantinės kortų paieškos komponentas «DI» (NI-14, FR-19, SS-02, SS-03).

Užklausa suderintu modeliu paverčiama vektoriumi (realiuoju laiku vektorizuojama tik ji, NFR-39),
o „Qdrant“ duomenų bazėje randamos visos kortų būsenos, kurių panašumas viršija paieškos slenkstį
(NFR-56). Būsenos sugrupuojamos pagal kortas: kiekviena korta (kelių pusių korta – kaip viena, nes
visų pusių būsenos turi tą patį Oracle ID) pateikiama vieną kartą su artimiausios būsenos
panašumu ir jos gebėjimo originaliu tekstu.
"""

import os
import time
from collections import OrderedDict
from dataclasses import dataclass
from threading import Lock

from ..data import vector
from . import vectorizer

MAX_QUERY_LENGTH = 200
# Kiek daugiausia būsenų virš slenksčio paimama iš „Qdrant“ vienai užklausai.
DEFAULT_STATE_LIMIT = 2000
# „Rodyti daugiau“ neperskaičiuoja užklausos vektoriaus: sugrupuoti rezultatai laikomi atmintyje.
CACHE_SECONDS = 10 * 60
CACHE_QUERY_LIMIT = 128


class SemanticSearchUnavailable(Exception):
    """Modelis nenustatytas arba būsenų vektorių duomenų bazė nepasiekiama."""


@dataclass(frozen=True)
class CardMatch:
    card_id: str
    similarity: float
    ability_text: str


def configured_threshold(model_threshold: float) -> float:
    """NFR-56: paieškos slenkstis laikomas konfigūracijoje; tuščias – su modeliu parinktas slenkstis."""
    value = os.getenv("SEMANTIC_SEARCH_THRESHOLD", "").strip()
    return float(value) if value else float(model_threshold)


def state_limit() -> int:
    value = int(os.getenv("SEMANTIC_SEARCH_STATE_LIMIT", str(DEFAULT_STATE_LIMIT)))
    if value < 1:
        raise ValueError("SEMANTIC_SEARCH_STATE_LIMIT must be positive")
    return value


def group_by_card(states: list[dict], threshold: float) -> list[CardMatch]:
    """SS-03: būsenos virš slenksčio sugrupuojamos pagal kortas ir rikiuojamos pagal panašumą."""
    best: dict[str, CardMatch] = {}
    for state in states:
        score = float(state.get("score", 0.0))
        payload = state.get("payload") or {}
        card_id = payload.get("card_id")
        if not card_id or score < threshold:
            continue
        current = best.get(card_id)
        if current is None or score > current.similarity:
            text = payload.get("ability_text") or payload.get("text") or ""
            best[card_id] = CardMatch(str(card_id), score, text)
    return sorted(best.values(), key=lambda match: (-match.similarity, match.card_id))


def find_states(query: str, threshold: float, encoder: vectorizer.StateEncoder) -> list[dict]:
    """SS-02, VD-04: visos būsenos, kurių panašumas į užklausą viršija slenkstį."""
    embedding = encoder.encode_query(query)
    with vector.connect() as client:
        return vector.search(client, vector.states_collection(), embedding, state_limit(),
                             score_threshold=threshold)


cache: OrderedDict[tuple[str, float, str], tuple[float, list[CardMatch]]] = OrderedDict()
lock = Lock()


def search(query: str) -> list[CardMatch]:
    """Užklausą atitinkančios kortos, surikiuotos pagal artimiausios būsenos panašumą."""
    try:
        encoder = vectorizer.get_encoder()
    except vectorizer.ModelUnavailable as error:
        raise SemanticSearchUnavailable from error
    if encoder is None:
        raise SemanticSearchUnavailable("MODEL_VERSION nenustatytas")
    threshold = configured_threshold(encoder.threshold)
    key = (encoder.version, threshold, query)
    with lock:
        cached = cache.get(key)
        if cached and cached[0] > time.monotonic():
            cache.move_to_end(key)
            return cached[1]
        cache.pop(key, None)
    try:
        matches = group_by_card(find_states(query, threshold, encoder), threshold)
    except vector.ERRORS as error:
        raise SemanticSearchUnavailable from error
    with lock:
        cache[key] = (time.monotonic() + CACHE_SECONDS, matches)
        while len(cache) > CACHE_QUERY_LIMIT:
            cache.popitem(last=False)
    return matches

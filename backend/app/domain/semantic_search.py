"""Semantinės kortų paieškos komponentas «DI» (NI-14, FR-19, SS-02, SS-03).

Užklausa suderintu modeliu paverčiama vektoriumi (realiuoju laiku vektorizuojama tik ji, NFR-39),
o „Qdrant“ duomenų bazėje randamos visos kortų būsenos, kurių panašumas viršija paieškos slenkstį
(NFR-56). Būsenos sugrupuojamos pagal kortas: kiekviena korta (kelių pusių korta – kaip viena, nes
visų pusių būsenos turi tą patį Oracle ID) pateikiama vieną kartą su artimiausios būsenos
panašumu ir jos gebėjimo originaliu tekstu.

Užklausa gali aprašyti kelis dalykus, kurie kortoje yra skirtingose būsenose, pvz., „frog draw“:
„Frog“ yra kortos kūno būsenoje, o „draw a card“ – gebėjimo būsenoje. Todėl kortos panašumas
skaičiuojamas ne tik pagal kiekvieną būseną atskirai, bet ir pagal kelių tos pačios kortos būsenų
derinį: prie artimiausios būsenos godžiai pridedamos kitos kortos būsenos, kol normuota vektorių
suma artėja prie užklausos (ne daugiau kaip MAX_COMBINED_STATES būsenų). Kortos panašumas –
didesnis iš šių dviejų įverčių, o paaiškinime rodomi visų panaudotų gebėjimų tekstai.
"""

import math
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
# Kandidatų paieška: būsenos, kurių panašumas bent DEFAULT_CANDIDATE_MARGIN mažesnis už slenkstį,
# nes kelių būsenų derinys gali viršyti slenkstį, nors nė viena būsena atskirai jo nepasiekia.
DEFAULT_CANDIDATE_MARGIN = 0.15
DEFAULT_CANDIDATE_CARDS = 300
MAX_COMBINED_STATES = 3
MIN_COMBINATION_GAIN = 0.01
STATE_FIELDS = ["card_id", "kind", "text", "ability_text", "face"]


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


def candidate_margin() -> float:
    value = float(os.getenv("SEMANTIC_SEARCH_CANDIDATE_MARGIN", str(DEFAULT_CANDIDATE_MARGIN)))
    if value < 0:
        raise ValueError("SEMANTIC_SEARCH_CANDIDATE_MARGIN must not be negative")
    return value


def candidate_cards() -> int:
    value = int(os.getenv("SEMANTIC_SEARCH_CANDIDATE_CARDS", str(DEFAULT_CANDIDATE_CARDS)))
    if value < 1:
        raise ValueError("SEMANTIC_SEARCH_CANDIDATE_CARDS must be positive")
    return value


def _dot(a: list[float], b: list[float]) -> float:
    return sum(x * y for x, y in zip(a, b, strict=True))


def _cosine(query: list[float], total: list[float]) -> float:
    norm = math.sqrt(_dot(total, total))
    return _dot(query, total) / norm if norm else 0.0


def explanation(state: dict) -> str:
    """Gebėjimo originalus tekstas; kortos kūno būsenai be raktažodžių – būsenos tekstas."""
    payload = state.get("payload") or {}
    text = payload.get("ability_text") or payload.get("text") or ""
    for prefix in ("Creates: ", "Requires: "):
        if text.startswith(prefix):
            return text[len(prefix):]
    return text


def combine_states(query: list[float], states: list[dict]) -> tuple[float, list[dict]]:
    """Kortos panašumas pagal geriausią jos būsenų derinį (godus pridėjimas, normuota vektorių suma).

    Grąžina panašumą ir panaudotas būsenas; pirmoji – artimiausia užklausai atskira būsena."""
    scored = sorted(((_dot(query, s["vector"]), s) for s in states if s.get("vector")),
                    key=lambda pair: -pair[0])
    if not scored:
        return 0.0, []
    best, first = scored[0]
    chosen, total = [first], list(first["vector"])
    remaining = [state for _, state in scored[1:]]
    while remaining and len(chosen) < MAX_COMBINED_STATES:
        gains = [(_cosine(query, [a + b for a, b in zip(total, s["vector"], strict=True)]), i)
                 for i, s in enumerate(remaining)]
        score, index = max(gains)
        if score < best + MIN_COMBINATION_GAIN:
            break
        best = score
        state = remaining.pop(index)
        chosen.append(state)
        total = [a + b for a, b in zip(total, state["vector"], strict=True)]
    return best, chosen


def score_cards(query: list[float], states: list[dict], threshold: float) -> list[CardMatch]:
    """Kiekviena korta – vieną kartą, su geriausiu atskiros būsenos arba būsenų derinio panašumu."""
    by_card: dict[str, list[dict]] = {}
    for state in states:
        card_id = (state.get("payload") or {}).get("card_id")
        if card_id:
            by_card.setdefault(str(card_id), []).append(state)
    matches = []
    for card_id, card_states in by_card.items():
        similarity, chosen = combine_states(query, card_states)
        if not chosen or similarity < threshold:
            continue
        texts = list(dict.fromkeys(t for t in (explanation(s) for s in chosen) if t))
        matches.append(CardMatch(card_id, similarity, " / ".join(texts)))
    return sorted(matches, key=lambda match: (-match.similarity, match.card_id))


def find_states(query: str, threshold: float, encoder: vectorizer.StateEncoder,
                collection: str) -> tuple[list[float], list[dict]]:
    """SS-02, VD-04: užklausos vektorius ir visos kandidatinių kortų būsenos su vektoriais.

    Kandidatės – kortos, kurių bent viena būsena artima užklausai (slenkstis sumažintas
    SEMANTIC_SEARCH_CANDIDATE_MARGIN); vektorizuojama tik užklausa (NFR-39)."""
    embedding = encoder.encode_query(query)
    with vector.connect() as client:
        nearest = vector.search(client, collection, embedding, state_limit(),
                                score_threshold=threshold - candidate_margin())
    cards = list(dict.fromkeys(str((s.get("payload") or {}).get("card_id")) for s in nearest
                               if (s.get("payload") or {}).get("card_id")))[:candidate_cards()]
    if not cards:
        return embedding, []
    points = vector.CardPoints(vector.qdrant_url(), collection)
    try:
        states = list(points.scroll_matching("card_id", cards, STATE_FIELDS, with_vector=True))
    except vector.CollectionMissing as error:
        raise SemanticSearchUnavailable from error
    return embedding, states


cache: OrderedDict[tuple[str, str, float, str], tuple[float, list[CardMatch]]] = OrderedDict()
lock = Lock()


def search(query: str) -> list[CardMatch]:
    """Užklausą atitinkančios kortos, surikiuotos pagal artimiausios būsenos panašumą."""
    if not vectorizer.model_version():
        raise SemanticSearchUnavailable("MODEL_VERSION nenustatytas")
    try:
        with vector.connect() as client:
            alias = vector.states_collection()
            collection = vector.aliases(client).get(alias, alias)
            metadata = vector.collection_metadata(client, collection)
        version = metadata["model_version"]
        if not isinstance(version, str) or not version:
            raise SemanticSearchUnavailable("Būsenų kolekcijai trūksta modelio versijos")
        encoder = vectorizer.get_encoder(version)
        threshold = configured_threshold(float(metadata["threshold"]))
    except (vectorizer.ModelUnavailable, *vector.ERRORS) as error:
        raise SemanticSearchUnavailable from error
    if encoder is None:
        raise SemanticSearchUnavailable("Būsenų kolekcijos modelis nepasiekiamas")
    key = (collection, version, threshold, query)
    with lock:
        cached = cache.get(key)
        if cached and cached[0] > time.monotonic():
            cache.move_to_end(key)
            return cached[1]
        cache.pop(key, None)
    try:
        embedding, states = find_states(query, threshold, encoder, collection)
        matches = score_cards(embedding, states, threshold)
    except vector.ERRORS as error:
        raise SemanticSearchUnavailable from error
    with lock:
        cache[key] = (time.monotonic() + CACHE_SECONDS, matches)
        while len(cache) > CACHE_QUERY_LIMIT:
            cache.popitem(last=False)
    return matches

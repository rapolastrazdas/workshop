"""Import the Scryfall Oracle Cards dump into a versioned Qdrant collection (FR-31, FR-32).

When MODEL_VERSION is set, every card state is also stored with its vector in a separate
collection (FR-33, FR-34, NI-25.5); a new model version rebuilds all state vectors (NFR-54).
"""

import argparse
import gzip
import json
import logging
import os
import re
import tempfile
import time
from collections import Counter, defaultdict
from datetime import datetime
from itertools import batched
from typing import Callable, TextIO
from uuid import UUID, uuid4

import httpx
import ijson

from ..data import scryfall, vector
from ..domain.card_catalog import get_card_catalog
from ..domain.card_list import card_name_keys
from ..domain.vectorizer import StateEncoder, get_encoder, mark_self_sufficiency, state_records

LOG = logging.getLogger(__name__)
BATCH_SIZE = 256
DAILY_SECONDS = 24 * 60 * 60
# Bump when the filter or stored fields change, so the next run rebuilds the catalog.
IMPORT_VERSION = 2
# FR-31: only main-game cards are imported.
EXCLUDED_LAYOUTS = {
    "token", "double_faced_token", "emblem", "art_series", "planar", "scheme", "vanguard",
}
EXCLUDED_SET_TYPES = {"token", "memorabilia", "minigame", "alchemy"}
# A card that is not "not_legal" in any paper format is an Un, Alchemy or digital-only card.
# Banned and restricted cards are still real paper cards.
PAPER_FORMATS = {
    "standard", "future", "pioneer", "modern", "legacy", "vintage", "commander",
    "oathbreaker", "pauper", "paupercommander", "predh", "premodern", "oldschool", "duel",
}


def timestamp(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError("Scryfall update timestamp has no time zone")
    return parsed


def card_fields(card: dict) -> dict:
    return {
        "name": card["name"],
        "type_line": card.get("type_line") or "",
        "mana_cost": card.get("mana_cost") or "",
        "oracle_text": card.get("oracle_text") or "",
        "image_url": (card.get("image_uris") or {}).get("normal"),
        "power": card.get("power"),
        "toughness": card.get("toughness"),
        "loyalty": card.get("loyalty"),
        "defense": card.get("defense"),
        "artist": card.get("artist"),
    }


def is_game_card(card: dict) -> bool:
    if card.get("layout") in EXCLUDED_LAYOUTS or card.get("set_type") in EXCLUDED_SET_TYPES:
        return False
    legalities = card.get("legalities") or {}
    return any(legalities.get(name, "not_legal") != "not_legal" for name in PAPER_FORMATS)


def card_oracle_id(card: dict) -> tuple[str | None, bool]:
    """Return the Oracle ID and whether it came from the faces (reversible cards)."""
    if card.get("oracle_id"):
        return card["oracle_id"], False
    ids = {face.get("oracle_id") for face in card.get("card_faces", [])}
    if len(ids) == 1 and None not in ids:
        return ids.pop(), True
    return None, False


def card_payload(card: dict, from_faces: bool) -> dict:
    faces = card.get("card_faces", [])
    if from_faces:
        # Reversible cards print the same card on both sides; store it once.
        payload = card_fields({**faces[0], "artist": faces[0].get("artist") or card.get("artist")})
        cmc = card.get("cmc", faces[0].get("cmc"))
        faces = []
    else:
        payload = card_fields(card)
        cmc = card.get("cmc")
    payload.update(
        name_keys=card_name_keys(payload["name"]),
        colors=card.get("colors", sorted({
            color for face in card.get("card_faces", []) for color in face.get("colors", [])
        })),
        cmc=cmc,
        card_faces=[card_fields(face) for face in faces],
    )
    return payload


def dump_records(dump, *, jsonl: bool):
    if jsonl:
        compressed = dump.read(2) == b"\x1f\x8b"
        dump.seek(0)
        if compressed:
            with gzip.GzipFile(fileobj=dump) as stream:
                yield from (json.loads(line) for line in stream if line.strip())
        else:
            yield from (json.loads(line) for line in dump if line.strip())
        return
    if not dump.read(4096).lstrip().startswith(b"["):
        raise ValueError("Expected a Scryfall JSON array")
    dump.seek(0)
    yield from ijson.items(dump, "item", use_float=True)


def download_cards(source: httpx.Client, descriptor: dict) -> dict[str, dict]:
    jsonl_url = descriptor.get("jsonl_download_uri")
    url = jsonl_url or descriptor["download_uri"]
    cards = {}
    face_ids = set()
    skipped = 0
    excluded = 0
    with tempfile.TemporaryFile() as dump:
        scryfall.download_to(source, url, dump)
        dump.seek(0)
        for card in dump_records(dump, jsonl=bool(jsonl_url)):
            card_id, from_faces = card_oracle_id(card)
            # Some special game objects have no Oracle ID.
            if card_id is None:
                skipped += 1
                continue
            if not is_game_card(card):
                excluded += 1
                continue
            card_id = str(UUID(card_id))
            if card_id in cards:
                if from_faces:
                    continue  # keep the regular printing
                if card_id not in face_ids:
                    raise ValueError(f"Duplicate Oracle ID: {card_id}")
                face_ids.discard(card_id)
            elif from_faces:
                face_ids.add(card_id)
            cards[card_id] = card_payload(card, from_faces)
    if not cards:
        raise ValueError("Scryfall dump contains no Oracle cards")
    if skipped:
        LOG.warning("Skipped %d objects without an Oracle ID", skipped)
    if excluded:
        LOG.info("Excluded %d tokens, Un, Alchemy and other non-game objects", excluded)
    return cards


def make_point(card_id: str, payload: dict) -> dict:
    # Card points carry no vectors; state vectors live in the states collection (NI-25.5).
    return {"id": card_id, "payload": payload, "vector": {}}


def prune_old_versions(db: httpx.Client, alias: str, previous: str | None):
    protected = {*vector.aliases(db).values(), previous}
    version_name = re.compile(re.escape(alias) + r"__ni23_[a-f0-9]{32}")
    for name in vector.list_collections(db):
        if version_name.fullmatch(name) and name not in protected:
            vector.delete_collection(db, name)


def sync_catalog(source: httpx.Client, db: httpx.Client, alias: str, *, legacy: str | None = None,
                 reserve_download: Callable[[], bool] | None = None):
    names = vector.aliases(db)
    active = names.get(alias)
    previous = active
    if not previous and legacy:
        previous = names.get(legacy)
        if not previous:
            if vector.collection_exists(db, legacy):
                previous = legacy
    if previous:
        metadata = vector.collection_metadata(db, previous)
    else:
        metadata = {}
        if vector.collection_exists(db, alias):
            raise ValueError(f"{alias} is a physical collection; configure an unused catalog alias")

    dump = scryfall.oracle_cards_descriptor(source)
    updated_at = dump["updated_at"]
    saved_at = metadata.get("scryfall_updated_at")
    same_import = metadata.get("import_version") == IMPORT_VERSION
    if saved_at:
        current, saved = timestamp(updated_at), timestamp(saved_at)
        if same_import and current <= saved:
            if not active and previous:
                vector.update_aliases(db, [
                    {"create_alias": {"collection_name": previous, "alias_name": alias}},
                ])
            LOG.info("Catalog unchanged: new=0 changed=0, Scryfall version %s", saved_at)
            return
    else:
        timestamp(updated_at)

    if reserve_download and not reserve_download():
        LOG.info("Catalog download deferred: new=0 changed=0, a download was attempted in the last 24 hours")
        return
    pending = download_cards(source, dump)
    prune_old_versions(db, alias, previous=metadata.get("previous_collection"))
    staging = f"{alias}__ni23_{uuid4().hex}"
    vector.create_collection(
        db, staging,
        vectors={},
        metadata={
            "scryfall_updated_at": updated_at,
            "import_version": IMPORT_VERSION, "previous_collection": previous,
        },
    )
    vector.create_keyword_index(db, staging, "name_keys")

    changed = 0
    retained = 0
    removed = 0
    if previous:
        for batch in vector.scroll_all(db, previous, with_vectors=False):
            points = []
            for old in batch:
                card_id = str(old["id"])
                old_payload = {key: value for key, value in old["payload"].items() if key != "model_version"}
                payload = pending.pop(card_id, None)
                if payload is None:
                    if not same_import:
                        # The old catalog used other rules, e.g. it still holds tokens.
                        removed += 1
                        continue
                    payload = old_payload
                    retained += 1
                changed += payload != old_payload
                points.append(make_point(card_id, payload))
            if points:
                vector.upsert_points(db, staging, points)

    added = len(pending)
    for batch in batched(pending.items(), BATCH_SIZE):
        points = [make_point(card_id, payload) for card_id, payload in batch]
        vector.upsert_points(db, staging, points)

    actions = []
    if active:
        actions.append({"delete_alias": {"alias_name": alias}})
    actions.append({"create_alias": {"collection_name": staging, "alias_name": alias}})
    vector.update_aliases(db, actions)
    LOG.info("Catalog updated: new=%d changed=%d retained=%d removed=%d, Scryfall version %s",
             added, changed, retained, removed, updated_at)
    try:
        prune_old_versions(db, alias, previous=previous)
    except (httpx.HTTPError, ValueError, KeyError):
        LOG.exception("Could not clean up older catalog collections")


STATE_BATCH = 512  # states encoded per model call batch group


def prune_state_versions(db: httpx.Client, alias: str):
    active = vector.aliases(db).get(alias)
    version_name = re.compile(re.escape(alias) + r"__[a-f0-9]{32}")
    for name in vector.list_collections(db):
        if version_name.fullmatch(name) and name != active:
            vector.delete_collection(db, name)


def sync_states(db: httpx.Client, cards_alias: str, states_alias: str, encoder: StateEncoder) -> dict:
    """Store every card state with its vector (FR-34, NI-25.5).

    With the same model version only new or changed cards are encoded (NI-23.4); a new
    version encodes every state into a new collection and then switches the alias, so the
    old vectors stay searchable until the rebuild has finished (NFR-54).
    """
    names = vector.aliases(db)
    cards = names.get(cards_alias)
    if not cards:
        LOG.warning("Card catalog %s is empty; state vectors are not computed", cards_alias)
        return {}
    active = names.get(states_alias)
    metadata = vector.collection_metadata(db, active) if active else {}
    rebuild = metadata.get("model_version") != encoder.version
    existing: dict[str, dict[str, str]] = defaultdict(dict)
    if rebuild:
        target = f"{states_alias}__{uuid4().hex}"
        LOG.info("Model %s: encoding all card states into %s", encoder.version, target)
        vector.create_collection(db, target, vectors=encoder.vector_config, metadata={
            "model_version": encoder.version, "threshold": encoder.threshold,
        })
        vector.create_keyword_index(db, target, "card_id")
        vector.create_keyword_index(db, target, "kind")
    else:
        target = active
        for batch in vector.scroll_all(db, target, with_vectors=False):
            for point in batch:
                existing[point["payload"]["card_id"]][str(point["id"])] = point["payload"].get("fingerprint")

    counts: Counter = Counter()
    pending: list[list[dict]] = []

    def flush():
        texts = [record["text"] for records in pending for record in records]
        vectors = iter(encoder.encode(texts))
        points = []
        for records in pending:
            own = [next(vectors) for _ in records]
            mark_self_sufficiency(records, own, encoder.threshold)
            for record, vec in zip(records, own, strict=True):
                payload = {key: value for key, value in record.items() if key != "id"}
                points.append({"id": record["id"], "vector": vec,
                               "payload": {**payload, "model_version": encoder.version}})
        for chunk in batched(points, BATCH_SIZE):
            vector.upsert_points(db, target, list(chunk))
        pending.clear()

    seen = set()
    for batch in vector.scroll_all(db, cards, with_vectors=False):
        for point in batch:
            card_id = str(point["id"])
            seen.add(card_id)
            records = state_records(card_id, point["payload"])
            wanted = {record["id"]: record["fingerprint"] for record in records}
            old = existing.get(card_id, {})
            stale = [state for state in old if state not in wanted]
            vector.delete_points(db, target, stale)
            counts["removed"] += len(stale)
            if wanted == old:
                counts["unchanged_cards"] += 1
                continue
            counts["encoded_cards"] += 1
            counts["encoded_states"] += len(records)
            if records:
                pending.append(records)
            if sum(map(len, pending)) >= STATE_BATCH:
                flush()
    if pending:
        flush()
    gone = [state for card_id, states in existing.items() if card_id not in seen for state in states]
    vector.delete_points(db, target, gone)
    counts["removed"] += len(gone)

    if rebuild:
        actions = [{"delete_alias": {"alias_name": states_alias}}] if active else []
        actions.append({"create_alias": {"collection_name": target, "alias_name": states_alias}})
        vector.update_aliases(db, actions)
        try:
            prune_state_versions(db, states_alias)
        except (httpx.HTTPError, ValueError, KeyError):
            LOG.exception("Could not clean up older state collections")
    LOG.info("Card states (model %s): encoded %d states of %d cards, %d cards unchanged, %d removed",
             encoder.version, counts["encoded_states"], counts["encoded_cards"],
             counts["unchanged_cards"], counts["removed"])
    return dict(counts)


def reserve_bulk_download(state: TextIO) -> bool:
    state.seek(0)
    last_attempt = state.read().strip()
    now = time.time()
    if last_attempt and now - float(last_attempt) < DAILY_SECONDS:
        return False
    state.seek(0)
    state.truncate()
    state.write(str(now))
    state.flush()
    os.fsync(state.fileno())
    return True


def run_once():
    import fcntl

    catalog = get_card_catalog()
    state_path = os.getenv("CATALOG_UPDATE_STATE", "/tmp/workshop-catalog-update.lock")
    with open(state_path, "a+", encoding="ascii") as lock:
        # The daily job and manual command share the updater container.
        fcntl.flock(lock, fcntl.LOCK_EX)
        with scryfall.bulk_client() as source:
            with vector.connect(catalog.base_url, timeout=60, trust_env=False) as db:
                sync_catalog(source, db, catalog.collection, legacy=catalog.fallback_collection,
                             reserve_download=lambda: reserve_bulk_download(lock))
                encoder = get_encoder()
                if encoder is None:
                    LOG.info("MODEL_VERSION is not set; card state vectors are not computed")
                else:
                    sync_states(db, catalog.collection, vector.states_collection(), encoder)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--daily", action="store_true", help="Check on startup and every 24 hours")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    while True:
        started = time.monotonic()
        try:
            run_once()
        except Exception:
            LOG.exception("Catalog update failed")
            if not args.daily:
                return 1
        if not args.daily:
            return 0
        time.sleep(max(0, DAILY_SECONDS - (time.monotonic() - started)))


if __name__ == "__main__":
    raise SystemExit(main())

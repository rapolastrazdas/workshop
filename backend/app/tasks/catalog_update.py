"""Import the Scryfall Oracle Cards dump into a versioned Qdrant collection."""

import argparse
import gzip
import json
import logging
import os
import re
import tempfile
import time
from datetime import datetime
from itertools import batched
from typing import Protocol
from uuid import UUID, uuid4

import httpx
import ijson

from ..data import scryfall, vector
from ..domain.card_catalog import get_card_catalog
from ..domain.card_list import card_name_keys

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


class CardEncoder(Protocol):
    """NI-25 supplies the version, Qdrant vector schema and encoded states."""

    version: str
    vector_config: dict

    def encode(self, payload: dict) -> dict:
        ...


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


def make_point(card_id: str, payload: dict, encoder: CardEncoder | None,
               old: dict | None = None) -> dict:
    point = {"id": card_id, "payload": payload, "vector": {}}
    if encoder is not None:
        point["payload"] = {**payload, "model_version": encoder.version}
        vectors = old.get("vector") if old else None
        if not vectors:
            vectors = encoder.encode(payload)
        if not vectors or set(vectors) != set(encoder.vector_config) or not all(vectors.values()):
            raise ValueError(f"Missing NI-25 vectors for {card_id}")
        point["vector"] = vectors
    return point


def prune_old_versions(db: httpx.Client, alias: str, previous: str | None):
    protected = {*vector.aliases(db).values(), previous}
    version_name = re.compile(re.escape(alias) + r"__ni23_[a-f0-9]{32}")
    for name in vector.list_collections(db):
        if version_name.fullmatch(name) and name not in protected:
            vector.delete_collection(db, name)


def sync_catalog(source: httpx.Client, db: httpx.Client, alias: str,
                 encoder: CardEncoder | None = None, *, legacy: str | None = None):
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

    version = encoder.version if encoder is not None else None
    old_version = metadata.get("model_version")
    if old_version is not None and encoder is None:
        raise ValueError("The active catalog has vectors; configure the NI-25 encoder before updating")

    dump = scryfall.oracle_cards_descriptor(source)
    updated_at = dump["updated_at"]
    saved_at = metadata.get("scryfall_updated_at")
    same_import = metadata.get("import_version") == IMPORT_VERSION
    if saved_at:
        current, saved = timestamp(updated_at), timestamp(saved_at)
        if same_import and (current < saved or (current == saved and version == old_version)):
            if not active and previous:
                vector.update_aliases(db, [
                    {"create_alias": {"collection_name": previous, "alias_name": alias}},
                ])
            LOG.info("Catalog unchanged: new=0 changed=0, Scryfall version %s", saved_at)
            return
    else:
        timestamp(updated_at)

    pending = download_cards(source, dump)
    prune_old_versions(db, alias, previous=metadata.get("previous_collection"))
    staging = f"{alias}__ni23_{uuid4().hex}"
    vector.create_collection(
        db, staging,
        vectors=encoder.vector_config if encoder is not None else {},
        metadata={
            "scryfall_updated_at": updated_at, "model_version": version,
            "import_version": IMPORT_VERSION, "previous_collection": previous,
        },
    )
    vector.create_keyword_index(db, staging, "name_keys")

    changed = 0
    retained = 0
    removed = 0
    if previous:
        for batch in vector.scroll_all(db, previous, with_vectors=encoder is not None and old_version == version):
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
                differs = payload != old_payload
                changed += differs
                reuse = old if not differs and old_version == version else None
                points.append(make_point(card_id, payload, encoder, reuse))
            if points:
                vector.upsert_points(db, staging, points)

    added = len(pending)
    for batch in batched(pending.items(), BATCH_SIZE):
        points = [make_point(card_id, payload, encoder) for card_id, payload in batch]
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


def run_once():
    import fcntl

    catalog = get_card_catalog()
    with open("/tmp/workshop-catalog-update.lock", "a") as lock:
        # The daily job and manual command share the updater container.
        fcntl.flock(lock, fcntl.LOCK_EX)
        with scryfall.bulk_client() as source:
            with vector.connect(catalog.base_url, timeout=60, trust_env=False) as db:
                sync_catalog(source, db, catalog.collection, legacy=catalog.fallback_collection)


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

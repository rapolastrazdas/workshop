import gzip
import json
import logging
import sys
from pathlib import Path
from urllib.parse import unquote
from uuid import UUID

import httpx
import pytest

from app.tasks import catalog_update as updater
from app.tasks.catalog_update import (
    IMPORT_VERSION, card_fields, card_payload, download_cards, is_game_card, sync_catalog,
)


CARD_ID = str(UUID(int=22))
DUMP_URL = "https://data.scryfall.io/example"
UPDATED = "2026-11-24T10:00:00+00:00"
EARLIER = "2026-11-23T10:00:00+00:00"
LEGAL = {"commander": "legal", "vintage": "legal"}


def card(number: int, **extra) -> dict:
    return {
        "oracle_id": str(UUID(int=number)), "name": f"Card {number}", "layout": "normal",
        "set_type": "expansion", "type_line": "Creature", "legalities": LEGAL, **extra,
    }


def card_id(number: int) -> str:
    return str(UUID(int=number))


def scryfall(cards: list[dict], updated: str = UPDATED) -> httpx.Client:
    def handler(request):
        if request.url.path == "/bulk-data":
            return httpx.Response(200, json={"data": [
                {"type": "oracle_cards", "updated_at": updated, "jsonl_download_uri": DUMP_URL},
            ]})
        return httpx.Response(200, content=b"\n".join(json.dumps(c).encode() for c in cards))
    return httpx.Client(transport=httpx.MockTransport(handler))


def download(cards: list[dict]) -> dict[str, dict]:
    with scryfall(cards) as source:
        return download_cards(source, {"jsonl_download_uri": DUMP_URL})


class FakeQdrant:
    """The small part of the Qdrant REST API the updater uses, kept in memory."""

    def __init__(self):
        self.collections: dict[str, dict] = {}
        self.aliases: dict[str, str] = {}
        self.fail_upserts = False

    def add(self, name: str, metadata: dict, points: list[dict]):
        self.collections[name] = {"metadata": metadata, "points": {p["id"]: p for p in points}}

    def points(self, alias: str) -> dict[str, dict]:
        return self.collections[self.aliases[alias]]["points"]

    def metadata(self, alias: str) -> dict:
        return self.collections[self.aliases[alias]]["metadata"]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        method, path = request.method, unquote(request.url.path)
        body = json.loads(request.content) if request.content else {}
        if path == "/aliases":
            rows = [{"alias_name": a, "collection_name": c} for a, c in self.aliases.items()]
            return self.ok({"aliases": rows})
        if path == "/collections" and method == "GET":
            return self.ok({"collections": [{"name": name} for name in self.collections]})
        if path == "/collections/aliases":
            for action in body["actions"]:
                if "delete_alias" in action:
                    del self.aliases[action["delete_alias"]["alias_name"]]
                else:
                    row = action["create_alias"]
                    self.aliases[row["alias_name"]] = row["collection_name"]
            return self.ok(True)
        _, _, name, *rest = path.split("/")
        if rest == ["exists"]:
            return self.ok({"exists": name in self.collections})
        if not rest and method == "PUT":
            self.add(name, body["metadata"], [])
            return self.ok(True)
        if not rest and method == "DELETE":
            del self.collections[name]
            return self.ok(True)
        if not rest and method == "GET":
            return self.ok({"config": {"metadata": self.collections[name]["metadata"]}})
        if rest == ["index"]:
            return self.ok({})
        if rest == ["points"]:
            if self.fail_upserts:
                return httpx.Response(500, json={"status": {"error": "disk full"}})
            for point in body["points"]:
                self.collections[name]["points"][point["id"]] = point
            return self.ok({})
        if rest == ["points", "scroll"]:
            points = sorted(self.collections[name]["points"].values(), key=lambda p: p["id"])
            start = body.get("offset") or 0
            page = points[start:start + body["limit"]]
            end = start + len(page)
            return self.ok({"points": page, "next_page_offset": end if end < len(points) else None})
        raise AssertionError(f"Unexpected Qdrant call {method} {path}")

    @staticmethod
    def ok(result):
        return httpx.Response(200, json={"result": result})


def run_sync(qdrant: FakeQdrant, cards: list[dict], updated: str = UPDATED, encoder=None):
    with scryfall(cards, updated) as source:
        with httpx.Client(base_url="http://qdrant", transport=httpx.MockTransport(qdrant)) as db:
            sync_catalog(source, db, "cards__current", encoder)


def stored(payload_card: dict) -> dict:
    """The payload the updater stores for a card, without the filter (old catalogs had none)."""
    return card_payload(payload_card, from_faces=False)


def old_catalog(qdrant: FakeQdrant, cards: list[dict], **metadata):
    points = [{"id": c["oracle_id"], "payload": stored(c), "vector": {}} for c in cards]
    qdrant.add("cards__ni23_old", {"scryfall_updated_at": EARLIER, "model_version": None,
                                   "import_version": IMPORT_VERSION, **metadata}, points)
    qdrant.aliases["cards__current"] = "cards__ni23_old"


# --- Parsing the dump (FR-31) ---

@pytest.mark.ta("TA-146")
@pytest.mark.req("FR-31", "NFR-12")
@pytest.mark.parametrize("compressed", [True, False])
def test_import_normalizes_cards_from_current_and_legacy_dumps(compressed):
    card = {
        "oracle_id": CARD_ID, "name": "Spell // Shore", "cmc": 2, "legalities": LEGAL,
        "type_line": "Instant // Land", "color_identity": ["U", "R"],
        "card_faces": [
            {"name": "Spell", "colors": ["U"], "mana_cost": "{1}{U}"},
            {"name": "Shore", "image_uris": {"normal": "https://example.com/shore.jpg"}},
        ],
    }
    content = gzip.compress(json.dumps(card).encode() + b"\n") if compressed else json.dumps([card]).encode()
    url_field = "jsonl_download_uri" if compressed else "download_uri"
    with httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(200, content=content))) as source:
        cards = download_cards(source, {url_field: DUMP_URL})
    assert list(cards) == [CARD_ID]
    result = cards[CARD_ID]
    assert result["name_keys"] == ["spell", "spell // shore"]
    assert result["colors"] == ["U"]
    assert result["cmc"] == 2
    assert result["card_faces"][0]["mana_cost"] == "{1}{U}"
    assert result["card_faces"][1]["image_url"] == "https://example.com/shore.jpg"


@pytest.mark.ta("TA-146")
@pytest.mark.req("FR-31")
def test_card_fields_keep_stats_and_illustrator():
    fields = card_fields({
        "name": "Bear", "power": "2", "toughness": "2", "artist": "Jane Doe",
        "loyalty": None, "image_uris": {"normal": "https://example.com/bear.jpg"},
    })
    assert fields["power"] == "2"
    assert fields["toughness"] == "2"
    assert fields["artist"] == "Jane Doe"
    assert fields["loyalty"] is None
    assert fields["image_url"] == "https://example.com/bear.jpg"


@pytest.mark.ta("TA-146")
@pytest.mark.req("FR-31")
def test_planeswalker_and_battle_faces_keep_loyalty_and_defense():
    result = stored(card(1, layout="transform", card_faces=[
        {"name": "Walker", "loyalty": "3", "artist": "A"},
        {"name": "Siege", "defense": "5", "artist": "B"},
    ]))
    assert result["card_faces"][0]["loyalty"] == "3"
    assert result["card_faces"][1]["defense"] == "5"
    assert [face["artist"] for face in result["card_faces"]] == ["A", "B"]


@pytest.mark.parametrize("extra", [
    {"layout": "token"},
    {"layout": "double_faced_token"},
    {"layout": "emblem"},
    {"layout": "art_series"},
    {"layout": "planar"},
    {"layout": "scheme"},
    {"layout": "vanguard"},
    {"set_type": "token"},
    {"set_type": "memorabilia"},
    {"set_type": "alchemy"},
    {"set_type": "funny", "legalities": {"commander": "not_legal", "vintage": "not_legal"}},
    {"legalities": {"historic": "legal", "alchemy": "legal", "commander": "not_legal"}},
    {"legalities": {}},
], ids=lambda extra: next(iter(extra.values())) if extra else "none")
@pytest.mark.ta("TA-145")
@pytest.mark.req("FR-31", "NFR-12", "NI-23.1")
def test_non_game_objects_are_excluded(extra):
    assert not is_game_card(card(1, **extra))
    assert download([card(1, **extra), card(2)]).keys() == {card_id(2)}


@pytest.mark.parametrize("extra", [
    {"set_type": "funny", "legalities": {"legacy": "legal"}},
    {"legalities": {"commander": "banned", "vintage": "banned"}},
    {"legalities": {"vintage": "restricted"}},
    {"legalities": {"future": "legal"}},
], ids=["legal-un-card", "banned-everywhere", "restricted", "not-yet-released"])
@pytest.mark.ta("TA-145")
@pytest.mark.req("FR-31")
def test_real_paper_cards_are_kept(extra):
    assert is_game_card(card(1, **extra))


@pytest.mark.ta("TA-145")
@pytest.mark.req("FR-31", "NFR-07")
def test_objects_without_oracle_id_are_skipped(caplog):
    with caplog.at_level(logging.WARNING):
        cards = download([{"name": "Weird object", "legalities": LEGAL}, card(2)])
    assert cards.keys() == {card_id(2)}
    assert "Skipped 1 objects" in caplog.text


@pytest.mark.ta("TA-146")
@pytest.mark.req("FR-31", "NFR-07")
@pytest.mark.parametrize("regular_first", [True, False])
def test_reversible_card_is_stored_once(regular_first):
    reversible = {
        "name": "Card 5 // Card 5", "layout": "reversible_card", "set_type": "expansion",
        "legalities": LEGAL, "card_faces": [
            {"oracle_id": card_id(5), "name": "Card 5", "type_line": "Creature", "power": "1",
             "toughness": "1", "image_uris": {"normal": "https://example.com/r.jpg"}, "colors": ["G"]},
            {"oracle_id": card_id(5), "name": "Card 5", "type_line": "Creature"},
        ],
    }
    regular = card(5, oracle_text="Regular printing", colors=["G"])
    alone = download([reversible])[card_id(5)]
    assert alone["name"] == "Card 5"
    assert alone["power"] == "1"
    assert alone["image_url"] == "https://example.com/r.jpg"
    assert alone["colors"] == ["G"]
    assert alone["card_faces"] == []

    dump = [regular, reversible] if regular_first else [reversible, regular]
    assert download(dump)[card_id(5)]["oracle_text"] == "Regular printing"


@pytest.mark.ta("TA-146")
@pytest.mark.req("NFR-07")
def test_duplicate_oracle_id_fails_the_import():
    with pytest.raises(ValueError, match="Duplicate Oracle ID"):
        download([card(1), card(1)])


@pytest.mark.ta("TA-153")
@pytest.mark.req("NFR-44")
def test_dump_with_only_excluded_objects_fails_the_import():
    with pytest.raises(ValueError, match="no Oracle cards"):
        download([card(1, layout="token")])


# --- Syncing to Qdrant (FR-32, NFR-07, NFR-14, NFR-44) ---

@pytest.mark.ta("TA-148", "TA-149")
@pytest.mark.req("FR-32", "NFR-17", "NFR-40", "NI-23.2")
def test_same_revision_skips_download_and_database_writes():
    def source_response(request):
        assert request.url.path == "/bulk-data"
        return httpx.Response(200, json={"data": [
            {"type": "oracle_cards", "updated_at": UPDATED, "jsonl_download_uri": DUMP_URL},
        ]})

    def db_response(request):
        assert request.method == "GET"
        if request.url.path == "/aliases":
            result = {"aliases": [{"alias_name": "cards", "collection_name": "active"}]}
        else:
            assert request.url.path == "/collections/active"
            metadata = {"scryfall_updated_at": UPDATED, "import_version": IMPORT_VERSION}
            result = {"config": {"metadata": metadata}}
        return httpx.Response(200, json={"result": result})

    with httpx.Client(transport=httpx.MockTransport(source_response)) as source:
        with httpx.Client(base_url="http://qdrant", transport=httpx.MockTransport(db_response)) as db:
            sync_catalog(source, db, "cards")


@pytest.mark.ta("TA-147")
@pytest.mark.req("NFR-61", "NI-23.1")
def test_first_import_creates_catalog_behind_alias():
    qdrant = FakeQdrant()
    run_sync(qdrant, [card(1), card(2, layout="token"), card(3)])
    assert qdrant.points("cards__current").keys() == {card_id(1), card_id(3)}
    metadata = qdrant.metadata("cards__current")
    assert metadata["scryfall_updated_at"] == UPDATED
    assert metadata["import_version"] == IMPORT_VERSION
    assert qdrant.aliases["cards__current"].startswith("cards__current__ni23_")


@pytest.mark.ta("TA-151", "TA-152")
@pytest.mark.req("FR-32", "NFR-07", "NFR-14", "NI-23.3", "NI-23.5")
def test_update_adds_new_changes_existing_and_keeps_removed_cards(caplog):
    qdrant = FakeQdrant()
    old_catalog(qdrant, [card(1), card(2), card(3)])
    with caplog.at_level(logging.INFO):
        run_sync(qdrant, [card(1), card(2, oracle_text="Errata"), card(4)])
    points = qdrant.points("cards__current")
    # Card 3 left the dump but is kept, so decks that use it still work.
    assert points.keys() == {card_id(1), card_id(2), card_id(3), card_id(4)}
    assert points[card_id(2)]["payload"]["oracle_text"] == "Errata"
    assert "new=1 changed=1 retained=1 removed=0" in caplog.text
    assert qdrant.aliases["cards__current"] != "cards__ni23_old"


@pytest.mark.ta("TA-152")
@pytest.mark.req("FR-32", "NFR-14")
def test_new_import_rules_rebuild_catalog_even_without_new_scryfall_data(caplog):
    qdrant = FakeQdrant()
    # A catalog from before the filter existed still holds a token.
    old_catalog(qdrant, [card(1), card(2, layout="token")],
                scryfall_updated_at=UPDATED, import_version=None)
    with caplog.at_level(logging.INFO):
        run_sync(qdrant, [card(1), card(2, layout="token")])
    assert qdrant.points("cards__current").keys() == {card_id(1)}
    assert qdrant.metadata("cards__current")["import_version"] == IMPORT_VERSION
    assert "removed=1" in caplog.text


@pytest.mark.ta("TA-153")
@pytest.mark.req("NFR-44")
def test_failed_update_keeps_the_old_catalog_active():
    qdrant = FakeQdrant()
    old_catalog(qdrant, [card(1)])
    qdrant.fail_upserts = True
    with pytest.raises(httpx.HTTPStatusError):
        run_sync(qdrant, [card(1), card(2)])
    assert qdrant.aliases["cards__current"] == "cards__ni23_old"
    assert qdrant.points("cards__current").keys() == {card_id(1)}


@pytest.mark.ta("TA-148")
@pytest.mark.req("FR-32", "NFR-40")
def test_older_scryfall_data_is_ignored():
    qdrant = FakeQdrant()
    old_catalog(qdrant, [card(1)], scryfall_updated_at=UPDATED)
    run_sync(qdrant, [card(1), card(2)], updated=EARLIER)
    assert qdrant.aliases["cards__current"] == "cards__ni23_old"


class FakeEncoder:
    vector_config = {"state": {"size": 2, "distance": "Cosine"}}

    def __init__(self, version: str):
        self.version = version
        self.encoded = []

    def encode(self, payload: dict) -> dict:
        self.encoded.append(payload["name"])
        return {"state": [1.0, 0.0]}


@pytest.mark.ta("TA-157")
@pytest.mark.req("NFR-69", "NI-23.4")
def test_unchanged_cards_reuse_vectors_and_new_model_recomputes_all():
    qdrant = FakeQdrant()
    first = FakeEncoder("v1")
    run_sync(qdrant, [card(1), card(2)], updated=EARLIER, encoder=first)
    assert sorted(first.encoded) == ["Card 1", "Card 2"]

    same_model = FakeEncoder("v1")
    run_sync(qdrant, [card(1), card(2, oracle_text="Errata")], encoder=same_model)
    assert same_model.encoded == ["Card 2"]

    new_model = FakeEncoder("v2")
    run_sync(qdrant, [card(1), card(2, oracle_text="Errata")], encoder=new_model)
    assert sorted(new_model.encoded) == ["Card 1", "Card 2"]
    assert all(p["payload"]["model_version"] == "v2" for p in qdrant.points("cards__current").values())


# --- NI-23 papildomi testai (testavimo plano TS-22) ---

FIXTURE = Path(__file__).parent / "fixtures" / "scryfall" / "oracle_cards_small.jsonl"
EXCLUDED_FIXTURE_OBJECTS = {
    "Tyranid", "Koth of the Hammer Emblem", "The Great Aerie", "Mine Security", "Phyrexian Broodstar",
    "Brightglass Gearhulk // Brightglass Gearhulk",
}


@pytest.mark.ta("TA-145", "TA-146", "TA-053")
@pytest.mark.req("FR-31", "NFR-12", "NFR-20", "NI-23.1", "NI-23.6")
def test_real_scryfall_fixture_keeps_only_game_cards_and_image_links():
    rows = [json.loads(line) for line in FIXTURE.read_text(encoding="utf-8").splitlines()]
    cards = download(rows)
    names = {c["name"] for c in cards.values()}
    assert len(rows) == 61 and len(cards) == 55
    assert not names & EXCLUDED_FIXTURE_OBJECTS  # žetonas, emblema, planar, Alchemy, Un, art series
    assert {"Chaos Orb", "Lightning Bolt", "Fable of the Mirror-Breaker // Reflection of Kiki-Jiki"} <= names
    fable = next(c for c in cards.values() if c["name"].startswith("Fable"))
    assert [f["name"] for f in fable["card_faces"]] == ["Fable of the Mirror-Breaker", "Reflection of Kiki-Jiki"]
    # Split ir adventure kortos turi vieną paveikslėlį visai kortai, transform – kiekvienai pusei.
    for card in cards.values():
        assert card["image_url"] or all(f["image_url"] for f in card["card_faces"]), card["name"]
    links = [c["image_url"] for c in cards.values() if c["image_url"]]
    links += [f["image_url"] for c in cards.values() for f in c["card_faces"] if f["image_url"]]
    assert links and all(link.startswith("https://cards.scryfall.io/") for link in links)


@pytest.mark.ta("TA-150")
@pytest.mark.req("FR-32", "NFR-68", "NI-23.2")
def test_manual_command_runs_one_update(monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "run_once", lambda: calls.append(1))
    monkeypatch.setattr(sys, "argv", ["catalog_update"])
    assert updater.main() == 0 and calls == [1]


@pytest.mark.ta("TA-150", "TA-153")
@pytest.mark.req("NFR-68", "NFR-44", "NFR-14")
def test_manual_command_reports_failure(monkeypatch, caplog):
    def fail():
        raise RuntimeError("Scryfall down")

    monkeypatch.setattr(updater, "run_once", fail)
    monkeypatch.setattr(sys, "argv", ["catalog_update"])
    with caplog.at_level(logging.ERROR):
        assert updater.main() == 1
    assert "Catalog update failed" in caplog.text


class StopLoop(Exception):
    pass


@pytest.mark.ta("TA-148", "TA-153")
@pytest.mark.req("FR-32", "NFR-40", "NFR-44")
def test_daily_mode_retries_next_day_after_failure(monkeypatch):
    calls, pauses = [], []

    def run():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("Scryfall down")

    def sleep(seconds):
        pauses.append(seconds)
        if len(calls) >= 2:
            raise StopLoop

    monkeypatch.setattr(updater, "run_once", run)
    monkeypatch.setattr(updater.time, "sleep", sleep)
    monkeypatch.setattr(sys, "argv", ["catalog_update", "--daily"])
    with pytest.raises(StopLoop):
        updater.main()
    assert len(calls) == 2
    assert all(0 < pause <= updater.DAILY_SECONDS for pause in pauses)


@pytest.mark.ta("TA-151")
@pytest.mark.req("FR-32", "NFR-07", "NFR-09", "NI-23.3")
def test_update_never_touches_users_and_decks(client):
    from sqlalchemy import select

    from app.data.models import Deck, DeckCard, User

    _, factory = client
    with factory() as db:
        user = User(email="jonas@test.lt", password_hash="hash")
        db.add(user)
        db.flush()
        deck = Deck(user_id=user.id, name="Kaladė")
        db.add(deck)
        db.flush()
        db.add(DeckCard(deck_id=deck.id, oracle_id=card_id(2), list_name="main", quantity=2))
        db.commit()

    def snapshot():
        with factory() as db:
            return ([(u.id, u.email, u.password_hash) for u in db.scalars(select(User))],
                    [(d.id, d.user_id, d.name) for d in db.scalars(select(Deck))],
                    [(c.deck_id, c.oracle_id, c.list_name, c.quantity) for c in db.scalars(select(DeckCard))])

    before = snapshot()
    qdrant = FakeQdrant()
    old_catalog(qdrant, [card(1), card(2)])
    run_sync(qdrant, [card(1), card(2, oracle_text="Errata"), card(3)])
    assert snapshot() == before
    assert qdrant.points("cards__current")[card_id(2)]["payload"]["oracle_text"] == "Errata"

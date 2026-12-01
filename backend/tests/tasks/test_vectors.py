"""Kortų būsenų vektoriai (FR-34, NI-25.5, NI-25.6, NFR-54): kortų atnaujinimo užduotis ir paieška.

Tikro modelio nereikia: StateEncoder gauna netikrą modelį, kurio vektoriai priklauso nuo žodžių
tekste, todėl panašumai iš anksto žinomi.
"""

import json
import math

import pytest

from app.domain import vectorizer
from app.tasks.catalog_update import card_payload, sync_states
from qdrant_fake import FakeQdrant

CARDS_ALIAS, STATES_ALIAS = "cards__current", "card_states"
TOPICS = (("dies", "die"), ("life",), ("draw", "card"))


class FakeModel:
    """Vektorius pagal temas tekste: mirtis, gyvybė, kortų traukimas, kita."""

    def __init__(self):
        self.calls: list[list[str]] = []

    def get_sentence_embedding_dimension(self) -> int:
        return len(TOPICS) + 1

    def encode(self, texts, normalize_embeddings, **kwargs):
        assert normalize_embeddings
        self.calls.append(list(texts))
        rows = []
        for text in texts:
            words = text.lower()
            row = [float(any(w in words for w in topic)) for topic in TOPICS] + [0.1]
            norm = math.sqrt(sum(x * x for x in row))
            rows.append([x / norm for x in row])
        return rows


def encoder(tmp_path, version: str, threshold: float = 0.8) -> tuple[vectorizer.StateEncoder, FakeModel]:
    path = tmp_path / version
    path.mkdir(parents=True)
    (path / "VERSION").write_text(version + "\n", encoding="utf-8")
    (path / "metrics.json").write_text(json.dumps({"tuned": {"threshold": {"threshold": threshold}}}),
                                       encoding="utf-8")
    model = FakeModel()
    return vectorizer.StateEncoder(path, version, loader=lambda _: model), model


def card(number: int, text: str, colors=("B",), name=None) -> dict:
    return {"name": name or f"Card {number}", "type_line": "Creature — Human", "mana_cost": "{1}{B}",
            "oracle_text": text, "colors": list(colors), "cmc": 2.0, "power": "1", "toughness": "1"}


def card_id(number: int) -> str:
    return f"00000000-0000-0000-0000-{number:012d}"


ARTIST = card(1, "Whenever another creature dies, each opponent loses 1 life.")
DRAWER = card(2, "Whenever you gain life, draw a card.", colors=("W",))
ALTAR = card(3, "Sacrifice a creature: Add {C}{C}.", colors=())


def catalog(qdrant: FakeQdrant, cards: dict[int, dict], name: str = "cards__ni23_a"):
    points = [{"id": card_id(n), "payload": card_payload(c, from_faces=False), "vector": {}}
              for n, c in cards.items()]
    qdrant.add(name, {"import_version": 2}, points)
    qdrant.aliases[CARDS_ALIAS] = name


def sync(qdrant: FakeQdrant, state_encoder) -> dict:
    with qdrant.client() as db:
        return sync_states(db, CARDS_ALIAS, STATES_ALIAS, state_encoder)


@pytest.mark.ta("TA-147", "TA-155")
@pytest.mark.req("FR-34", "NFR-06", "NFR-39", "NI-23.1")
def test_every_state_is_stored_with_vector_kind_card_colors_and_model_version(tmp_path):
    qdrant = FakeQdrant()
    catalog(qdrant, {1: ARTIST, 2: DRAWER})
    state_encoder, model = encoder(tmp_path, "model-v1")
    sync(qdrant, state_encoder)

    points = qdrant.points(STATES_ALIAS)
    expected = {r["id"]: r for n, c in ((1, ARTIST), (2, DRAWER))
                for r in vectorizer.state_records(card_id(n), card_payload(c, from_faces=False))}
    assert points.keys() == expected.keys() and len(points) >= 4
    for point_id, point in points.items():
        payload = point["payload"]
        assert len(point["vector"]) == 4
        assert payload["kind"] in {"requires", "creates"}
        assert payload["card_id"] == expected[point_id]["card_id"]
        assert payload["text"] == expected[point_id]["text"]
        assert "ability_text" in payload and payload["model_version"] == "model-v1"
        assert payload["colors"] == (["B"] if payload["card_id"] == card_id(1) else ["W"])
    assert qdrant.metadata(STATES_ALIAS) == {"model_version": "model-v1", "threshold": 0.8}
    assert sum(len(call) for call in model.calls) == len(points)       # kiekviena būsena – kartą


@pytest.mark.ta("TA-157")
@pytest.mark.req("NFR-54", "NI-23.4")
def test_same_model_encodes_only_changed_cards_and_new_model_rebuilds_everything(tmp_path):
    qdrant = FakeQdrant()
    catalog(qdrant, {1: ARTIST, 2: DRAWER, 3: ALTAR})
    first, _ = encoder(tmp_path, "model-v1")
    sync(qdrant, first)
    v1_collection = qdrant.aliases[STATES_ALIAS]
    altar_states = {i for i, p in qdrant.points(STATES_ALIAS).items() if p["payload"]["card_id"] == card_id(3)}
    assert altar_states

    # Ta pati versija: vektorizuojamos tik nauja ir pakeista kortos.
    catalog(qdrant, {
        1: ARTIST,
        2: card(2, "Whenever you gain life, scry 1.", colors=("W",)),
        4: card(4, "When this creature enters, create a Treasure token."),
    }, "cards__ni23_b")
    same, model = encoder(tmp_path / "reloaded", "model-v1")
    counts = sync(qdrant, same)
    encoded = [text for call in model.calls for text in call]
    states = [point["payload"] for point in qdrant.points(STATES_ALIAS).values()]
    for changed_id in (card_id(2), card_id(4)):
        texts = {state["text"] for state in states if state["card_id"] == changed_id}
        assert texts and texts.issubset(encoded)
    assert counts["encoded_cards"] == 2 and counts["unchanged_cards"] == 1
    assert not altar_states & qdrant.points(STATES_ALIAS).keys()
    assert qdrant.aliases[STATES_ALIAS] == v1_collection

    # Nauja versija: visos būsenos į naują kolekciją, alias perjungiamas, senoji pašalinama.
    second, model = encoder(tmp_path, "model-v2")
    counts = sync(qdrant, second)
    assert counts["encoded_cards"] == 3 and counts.get("unchanged_cards", 0) == 0
    assert qdrant.aliases[STATES_ALIAS] != v1_collection and v1_collection not in qdrant.collections
    assert {p["payload"]["model_version"] for p in qdrant.points(STATES_ALIAS).values()} == {"model-v2"}


@pytest.mark.ta("TA-218")
@pytest.mark.req("NI-25.5", "NI-25.6", "NFR-39")
def test_search_encodes_only_the_query_and_uses_stored_state_vectors(tmp_path):
    qdrant = FakeQdrant()
    catalog(qdrant, {1: ARTIST, 2: DRAWER, 3: ALTAR})
    state_encoder, model = encoder(tmp_path, "model-v1")
    sync(qdrant, state_encoder)
    model.calls.clear()

    with qdrant.client() as db:
        found = vectorizer.nearest_states("draw a card", 2, kind="creates", encoder=state_encoder, client=db)
    assert model.calls == [["draw a card"]]                  # kortų būsenos neperskaičiuojamos
    assert found and all(p["payload"]["kind"] == "creates" for p in found)
    assert found[0]["payload"]["card_id"] == card_id(2)       # „draw a card“ – DRAWER kuriama būsena
    assert qdrant.queries[0]["limit"] == 2


@pytest.mark.ta("TA-218")
@pytest.mark.req("NI-25.5")
def test_without_model_version_no_encoder_is_created(monkeypatch):
    monkeypatch.delenv("MODEL_VERSION", raising=False)
    assert vectorizer.get_encoder() is None
    with pytest.raises(vectorizer.ModelUnavailable):
        vectorizer.nearest_states("draw a card", 5)

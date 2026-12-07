import csv
import json
from uuid import UUID

import numpy as np
import pytest

from training_data import config, llm, pipeline, sources, splits
from training_data.jsonl import read_json, read_jsonl, write_json, write_jsonl


def uid(number: int) -> str:
    return str(UUID(int=number))


def card(number: int, text: str, type_line: str = "Creature — Human", **extra) -> dict:
    return {"oracle_id": uid(number), "name": f"Card {number}", "type_line": type_line,
            "mana_cost": "{1}{B}", "cmc": 2.0, "power": "1", "toughness": "1", "oracle_text": text,
            **extra}


ALTAR = card(1, "Sacrifice a creature: Add {C}{C}.", "Artifact", power=None, toughness=None)
ARTIST = card(2, "Whenever another creature dies, each opponent loses 1 life.")
TOKENS = card(3, "{1}, {T}: Create a 1/1 black Zombie creature token.")
DRAW = card(4, "Whenever you gain life, draw a card.")
GAIN = card(5, "{T}: You gain 1 life.")


def variant(number, cards, feature="Infinite death triggers", status="OK"):
    return {"id": f"{number}-x", "status": status, "produces": [{"feature": {"name": feature}}],
            "uses": [{"card": {"oracleId": c["oracle_id"], "name": c["name"]}} for c in cards]}


@pytest.mark.ta("TA-196")
@pytest.mark.req("NI-24.1", "NFR-19")
def test_infinite_combos_become_pairs():
    combos = sources.infinite_combos([
        variant(1, [ALTAR, ARTIST, TOKENS]),
        variant(2, [DRAW, GAIN], feature="Win the game"),
        variant(3, [ALTAR, ARTIST], status="NR"),
        variant(4, [ALTAR]),
    ])
    assert [c["id"] for c in combos] == ["1-x"]
    pairs = sources.combo_pairs(combos)
    assert sorted(pairs) == sorted(tuple(sorted(p)) for p in [
        (uid(1), uid(2)), (uid(1), uid(3)), (uid(2), uid(3))])


@pytest.mark.ta("TA-196")
@pytest.mark.req("NI-24.1", "NFR-19")
def test_spellbook_file_is_streamed(tmp_path):
    pytest.importorskip("ijson")
    path = tmp_path / "variants.json"
    path.write_text(json.dumps({"timestamp": "x", "variants": [variant(1, [ALTAR, ARTIST])]}))
    assert [c["id"] for c in sources.load_combos(path)] == ["1-x"]
    path.write_text(json.dumps([variant(2, [DRAW, GAIN])]))
    assert [c["id"] for c in sources.load_combos(path)] == ["2-x"]
    described = {**variant(3, [ALTAR, ARTIST]), "description": "Step one.\nStep two.",
                 "notablePrerequisites": "You control a creature."}
    path.write_text(json.dumps({"variants": [variant(2, [DRAW, GAIN]), described]}))
    assert sources.combo_notes(path, {"3-x"}) == {"3-x": {
        "id": "3-x", "produces": ["Infinite death triggers"], "prerequisites": "You control a creature.",
        "steps": "Step one. / Step two."}}


@pytest.mark.ta("TA-203", "TA-214")
@pytest.mark.req("NI-24.6", "NI-25.2")
def test_card_record_and_functional_duplicates():
    record = sources.card_record(ALTAR)
    assert [s["text"] for s in record["states"]] == [
        "Requires: casting an artifact spell with mana cost {1}{B}", "Creates: Artifact, mana value 2",
        "Requires: Sacrifice a creature", "Creates: you sacrifice a creature", "Creates: Add {C}{C}"]
    assert record["states"][0].get("casting_cost") and record["states"][2]["id"] == f"{uid(1)}::1:r"
    twin = sources.card_record({**ALTAR, "oracle_id": uid(9), "name": "Other Altar", "mana_cost": "{5}"})
    assert sources.functional_key(record) == sources.functional_key(twin)


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_assign_cards_respects_fixed_rules():
    cards = {uid(n): {"id": uid(n), "type_line": "Creature", "states": [{"text": f"Creates: {n}"}]}
             for n in range(1, 41)}
    cards[uid(40)]["states"] = cards[uid(39)]["states"]
    pairs = {(uid(1), uid(n)): ["c"] for n in range(2, 30)}
    assignment = splits.assign_cards(cards, pairs, sources.functional_key, manual_cards={uid(2)})
    assert assignment[uid(1)] == "train"
    assert assignment[uid(2)] == "test"
    assert assignment[uid(39)] == assignment[uid(40)]
    counts = {name: list(assignment.values()).count(name) for name in splits.SPLITS}
    assert counts["train"] >= 30 and counts["validation"] >= 3 and counts["test"] >= 3
    assert splits.pair_split((uid(1), uid(2)), assignment) == "test"


@pytest.mark.ta("TA-197", "TA-206")
@pytest.mark.req("NI-24.1", "NI-24.8")
def test_sample_pairs_limits_each_card():
    assignment = {uid(n): "train" for n in range(1, 60)}
    pairs = [(uid(1), uid(n)) for n in range(2, 60)]
    sample = splits.sample_pairs(pairs, assignment, targets={"train": 100})
    assert len(sample) == config.MAX_PAIRS_PER_CARD
    assert all(row["split"] == "train" for row in sample)
    again = splits.sample_pairs(pairs, assignment, targets={"train": 100})
    assert sample == again


def records():
    return {c["id"]: c for c in map(sources.card_record, [ALTAR, ARTIST, TOKENS, DRAW, GAIN])}


@pytest.mark.ta("TA-199")
@pytest.mark.req("NI-24.3", "NI-24.4")
def test_validate_links():
    cards = records()
    altar, artist = cards[uid(1)], cards[uid(2)]
    _, (context,) = llm.link_batch([(altar, artist)])
    link = {"requires": "P1B3", "creates": "P1A3", "kind": "dies_or_leaves",
            "sentence": "I need creatures to die."}
    with pytest.raises(llm.InvalidAnswer, match="sumaišytos"):
        llm.validate_link_entry({"links": [link]}, context)
    link["creates"] = "P1A5"
    expected = [{"requires": f"{uid(2)}::1:r", "creates": f"{uid(1)}::1:c",
                 "kind": "dies_or_leaves", "sentence": "I need creatures to die."}]
    assert llm.validate_link_entry({"links": [link]}, context) == expected
    # Tos pačios kortos ryšys praleidžiamas, bet kiti poros ryšiai išlieka.
    same_card = {**link, "requires": "P1B3", "creates": "P1B4"}
    before = llm.STATS["same_card"]
    assert llm.validate_link_entry({"links": [same_card, link]}, context) == expected
    assert llm.STATS["same_card"] == before + 1      # praleisti ryšiai skaičiuojami žurnalui
    for bad in [{}, {"links": [{"requires": "Z9"}]}, {"links": [{**link, "kind": "explosions"}]},
                {"links": [{**link, "sentence": "Ok"}]}, {"links": [{**link, "requires": "P2B3"}]}]:
        with pytest.raises(llm.InvalidAnswer):
            llm.validate_link_entry(bad, context)
    assert llm.validate_link_entry({"links": []}, context) == []
    aliases = {"T1c1": "s1", "T1c2": "s2"}
    assert llm.validate_confirmation({"not_satisfying": ["T1c2", "T1c1"]}, aliases) == ["s1", "s2"]
    with pytest.raises(llm.InvalidAnswer):
        llm.validate_confirmation({"not_satisfying": ["T1c3"]}, aliases)


@pytest.mark.ta("TA-201")
@pytest.mark.req("NI-24.4")
def test_batch_resends_only_invalid_items(work):
    sent = []
    answers = [
        '{"tasks": [{"n": 1, "not_satisfying": ["T1c1"]}, {"n": 2, "not_satisfying": ["bad"]},'
        ' {"n": 3, "not_satisfying": []}]}',
        "not json",
        '{"tasks": [{"n": 1, "not_satisfying": ["T1c1"]}]}',
    ]

    def transport(provider, body):
        sent.append(body["messages"][1]["content"])
        return {"choices": [{"message": {"content": answers.pop(0)}}], "usage": {"total_tokens": 10}}

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    tasks = [({"text": f"Requires: {n}"}, [{"id": f"s{n}", "text": "Creates: x"}]) for n in range(3)]
    results, errors = llm.ask_batch(pool, llm.CONFIRM_PROMPT, tasks, llm.confirm_batch,
                                    llm.validate_confirmation, "tasks")
    assert results == {0: ["s0"], 1: ["s1"], 2: []} and errors == {}
    assert sent[0].count("Task ") == 3 and sent[1].count("Task ") == 1 == sent[2].count("Task ")
    assert "Requires: 1" in sent[2]


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3", "NFR-18")
def test_provider_pool_respects_limits(work):
    providers = [
        {"name": "a", "model": "m", "requests_per_minute": 2, "requests_per_day": 3, "tokens_per_day": None},
        {"name": "b", "model": "m", "requests_per_minute": 1, "requests_per_day": None, "tokens_per_day": 1500},
    ]
    calls = []

    def transport(provider, body):
        calls.append(provider["name"])
        assert body["reasoning_effort"] == config.LLM_REASONING == "medium"
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 700}}

    clock = FakeClock()
    pool = llm.ProviderPool(providers, transport=transport, clock=clock, sleep=clock.sleep)
    for _ in range(5):
        pool.chat("s", "u", estimate=700)
    assert sorted(calls) == ["a", "a", "a", "b", "b"]
    with pytest.raises(llm.QuotaExhausted):
        pool.chat("s", "u", estimate=700)
    usage = json.loads(llm.USAGE_FILE.read_text())
    assert sum(day["a"]["requests"] for day in usage.values()) == 3


def fake_encoder(texts):
    vocabulary = sorted({word for text in texts for word in text.lower().split()})
    vectors = np.array([[text.lower().split().count(w) for w in vocabulary] for text in texts], float)
    return vectors / np.linalg.norm(vectors, axis=1, keepdims=True)


def setup_work(cards):
    assignment = {uid(1): "train", uid(2): "train", uid(3): "train", uid(4): "test", uid(5): "test"}
    write_jsonl(pipeline.CARDS, cards.values())
    write_json(pipeline.ASSIGNMENT, assignment)
    write_json(pipeline.W / "known_pairs.json", [[uid(1), uid(2)], [uid(4), uid(5)]])
    write_jsonl(pipeline.PAIRS, [
        {"id": "p1", "pair": [uid(1), uid(2)], "split": "train", "combos": ["1-x"]},
        {"id": "p2", "pair": [uid(4), uid(5)], "split": "test", "combos": ["2-x"]},
    ])
    write_jsonl(pipeline.MANUAL_RESOLVED, [])


@pytest.mark.ta("TA-201", "TA-202")
@pytest.mark.req("NI-24.4", "NI-24.5")
def test_pipeline_from_pairs_to_jsonl(work):
    cards = records()
    setup_work(cards)
    link = ('{"n": 1, "links": [{"requires": "P1B3", "creates": "P1A5", "kind": "dies_or_leaves", '
            '"sentence": "I need creatures to die."}]}')
    answers = {
        "Pair": ['{"pairs": [' + link + ', {"n": 2, "links": "?"}]}',
                 '{"pairs": [{"n": 1, "links": "?"}]}', '{"pairs": []}'],
        "Task": ['{"tasks": [{"n": 1, "not_satisfying": ["T1c1"]}]}'],
    }

    def transport(provider, body):
        prompt = body["messages"][1]["content"]
        key = "Task" if prompt.startswith("Task") else "Pair"
        return {"choices": [{"message": {"content": answers[key].pop(0)}}], "usage": {"total_tokens": 900}}

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    pipeline.label(pool)
    assert [r["id"] for r in read_jsonl(pipeline.LINKS)] == ["p1"]
    assert [r["id"] for r in read_jsonl(pipeline.REJECTED)] == ["p2"]
    pipeline.label(pool)
    assert answers["Pair"] == []

    pipeline.mine_candidates(fake_encoder)
    (row,) = read_jsonl(pipeline.CANDIDATES)
    assert row["candidates"] and all(uid(1) not in c["id"] and uid(2) not in c["id"]
                                     for c in row["candidates"])
    assert all(c["id"].split(":")[0] == uid(3) for c in row["candidates"])

    pipeline.confirm(pool)
    (triplet,) = read_jsonl(pipeline.TRIPLETS)
    assert triplet["anchor"]["text"] == "Requires: Whenever another creature dies"
    assert triplet["positive"]["text"] == "Creates: Add {C}{C}"
    assert triplet["negative"]["card_id"] == uid(3) and triplet["negative_source"] == "model"

    pipeline.review_sample()
    with pipeline.REVIEW.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    rows[0].update(verdict="fix", fixed_sentence="I want my creatures to die.")
    with pipeline.REVIEW.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, pipeline.REVIEW_COLUMNS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    assert pipeline.review_apply() == 1.0

    summary = pipeline.export()
    assert summary["counts"] == {"train": 1, "validation": 0, "test": 0, "test_manual": 0}
    (exported,) = read_jsonl(config.PROCESSED_DIR / "train.jsonl")
    assert exported["sentence"] == "I want my creatures to die." and exported["reviewed"] == "fixed"
    assert {"anchor", "positive", "negative", "kind", "sentence"} <= exported.keys()
    assert summary["rejected_by_llm"] == 1


def _state_id(cards: dict, number: int, text: str) -> str:
    return next(st["id"] for st in cards[uid(number)]["states"] if st["text"] == text)


def _links_row(cards: dict) -> dict:
    return {"id": "p1", "pair": [uid(1), uid(2)], "split": "train", "links": [{
        "requires": _state_id(cards, 2, "Requires: Whenever another creature dies"),
        "creates": _state_id(cards, 1, "Creates: you sacrifice a creature"),
        "kind": "dies_or_leaves", "sentence": "I need creatures to die."}]}


@pytest.mark.ta("TA-201")
@pytest.mark.req("NI-24.4")
def test_mine_never_offers_a_correct_answer_or_the_same_text_as_a_negative(work):
    cards = records()
    twin = card(6, "Sacrifice a creature: Add {C}.", "Artifact", power=None, toughness=None)  # „you sacrifice a creature“
    copy = card(7, "Sacrifice a creature: Add {B}.", "Artifact", power=None, toughness=None)
    other = card(8, "{T}: Each player sacrifices a creature.", "Artifact", power=None, toughness=None)
    cards |= {c["id"]: c for c in map(sources.card_record, (twin, copy, other))}
    setup_work(cards)
    write_json(pipeline.ASSIGNMENT, read_json(pipeline.ASSIGNMENT) | {uid(6): "train", uid(7): "train", uid(8): "train"})
    write_jsonl(pipeline.LINKS, [_links_row(cards)])
    pipeline.mine_candidates(fake_encoder)
    (row,) = read_jsonl(pipeline.CANDIDATES)
    texts = [c["text"] for c in row["candidates"]]
    assert "Creates: you sacrifice a creature" not in texts        # pažodžiui lygus teigiamam (kortos 6, 7)
    assert len(texts) == len(set(texts)) and texts                  # be pasikartojančių tekstų


@pytest.mark.ta("TA-201")
@pytest.mark.req("NI-24.4")
def test_clean_negatives_removes_triplets_whose_negative_is_a_correct_answer(work):
    cards = records()
    setup_work(cards)
    links = _links_row(cards)
    links["links"].append({**links["links"][0], "creates": _state_id(cards, 1, "Creates: Add {C}{C}")})
    write_jsonl(pipeline.LINKS, [links])
    anchor = {"card_id": uid(2), "state_id": "a", "text": "Requires: Whenever another creature dies"}
    positive = {"card_id": uid(1), "state_id": "b", "text": "Creates: you sacrifice a creature"}
    row = {"split": "train", "pair_id": "p1", "anchor": anchor, "positive": positive, "kind": "x", "sentence": "s"}
    write_jsonl(pipeline.TRIPLETS, [
        {**row, "id": "same", "negative": {**positive, "card_id": uid(3)}},            # lygus teigiamam
        {**row, "id": "known", "negative": {"card_id": uid(3), "text": "Creates: Add {C}{C}"}},  # kitas teisingas
        {**row, "id": "ok", "negative": {"card_id": uid(3), "text": "Creates: Draw a card"}},
    ])
    assert pipeline.clean_negatives() == {"removed": {"train": 2}, "kept": 1}
    assert [r["id"] for r in read_jsonl(pipeline.TRIPLETS)] == ["ok"]
    assert pipeline.clean_negatives() == {"removed": {}, "kept": 1}


@pytest.mark.ta("TA-202")
@pytest.mark.req("NI-24.5")
def test_train_rows_are_capped_per_anchor_text_keeping_different_answers():
    def row(n, anchor, positive):
        return {"id": f"{n:03}", "anchor": {"text": anchor}, "positive": {"text": positive}}
    rows = [row(n, "Requires: {T}", f"Creates: untap {n % 3}") for n in range(15)] + [row(99, "Requires: rare", "x")]
    kept, info = pipeline.cap_per_anchor(rows, 10)
    assert len(kept) == 11 and kept[-1]["id"] == "099"                       # kiti užklausų tekstai lieka
    assert {r["positive"]["text"] for r in kept[:-1]} == {f"Creates: untap {i}" for i in range(3)}
    assert [r["id"] for r in kept] == sorted(r["id"] for r in kept)          # tvarka nesikeičia
    assert info == {"limit": 10, "dropped": 5, "anchors_over_limit": 1, "largest": [["Requires: {T}", 15]]}
    assert pipeline.cap_per_anchor(rows, 100)[1]["dropped"] == 0


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3")
def test_label_stops_at_the_workflow_deadline_and_resumes_later(work, monkeypatch):
    setup_work(records())

    def transport(provider, body):
        raise AssertionError("po laiko ribos užklausos nebesiunčiamos")

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    monkeypatch.setattr(config, "DEADLINE", 1.0)        # riba jau praėjo
    assert config.time_is_up()
    pipeline.label(pool)
    assert list(read_jsonl(pipeline.LINKS)) == [] and list(read_jsonl(pipeline.REJECTED)) == []
    monkeypatch.setattr(config, "DEADLINE", 0.0)        # be ribos (vietinis paleidimas)
    assert not config.time_is_up()


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3")
@pytest.mark.parametrize("code", [401, 403, 404])
def test_rejected_key_or_model_stops_label_with_a_clear_error(work, code):
    import io
    import urllib.error

    setup_work(records())

    def transport(provider, body):
        raise urllib.error.HTTPError(provider["url"], code, "Forbidden", {}, io.BytesIO(b"error code: 1010"))

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    with pytest.raises(llm.ProviderRejected, match=f"HTTP {code}.*1010"):
        pipeline.label(pool)
    assert list(read_jsonl(pipeline.LINKS)) == []


def http_error(provider, code: int, body: bytes = b"", headers: dict | None = None):
    import io
    import urllib.error

    return urllib.error.HTTPError(provider.get("url", "x"), code, "error", headers or {}, io.BytesIO(body))


@pytest.mark.ta("TA-201")
@pytest.mark.req("NI-24.4")
def test_invalid_json_http_400_rejects_the_batch_instead_of_stopping_label(work):
    setup_work(records())
    calls = []

    def transport(provider, body):
        calls.append(body["messages"][1]["content"].count("Pair "))
        raise http_error(provider, 400, b'{"error": {"code": "json_validate_failed"}}')

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    pipeline.label(pool)                                     # nesustoja ir neužstringa
    assert len(calls) == config.LLM_RETRIES + 1
    assert {r["id"] for r in read_jsonl(pipeline.REJECTED)} == {"p1", "p2"}
    assert "json_validate_failed" in next(read_jsonl(pipeline.REJECTED))["error"]


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3", "NFR-18")
@pytest.mark.parametrize("failure", [429, 503, "timeout"])
def test_failing_provider_is_switched_off_and_the_other_one_is_used(work, failure):
    providers = [
        {"name": "a", "model": "m", "requests_per_minute": 60, "requests_per_day": None, "tokens_per_day": None},
        {"name": "b", "model": "m", "requests_per_minute": 1, "requests_per_day": None, "tokens_per_day": None},
    ]
    calls = []

    def transport(provider, body):
        calls.append(provider["name"])
        if provider["name"] == "a":
            if failure == "timeout":
                raise TimeoutError("timed out")
            raise http_error(provider, failure)
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 5}}

    clock = FakeClock()
    pool = llm.ProviderPool(providers, transport=transport, clock=clock, sleep=clock.sleep)
    for _ in range(3):
        assert pool.chat("s", "u") == "{}"
    assert "a" in pool.disabled and calls.count("b") == 3
    assert calls.count("a") == llm.ProviderPool.MAX_FAILURES


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3", "NFR-18")
def test_rate_limited_provider_rests_while_the_other_one_works(work):
    providers = [
        {"name": "a", "model": "m", "requests_per_minute": 60, "requests_per_day": None, "tokens_per_day": None},
        {"name": "b", "model": "m", "requests_per_minute": 60, "requests_per_day": None, "tokens_per_day": None},
    ]
    calls, limited = [], {"a": 1}

    def transport(provider, body):
        calls.append((provider["name"], clock.now))
        if limited.get(provider["name"]):
            limited[provider["name"]] -= 1
            raise http_error(provider, 429, headers={"retry-after": "30"})
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 5}}

    clock = FakeClock()
    pool = llm.ProviderPool(providers, transport=transport, clock=clock, sleep=clock.sleep)
    assert pool.chat("s", "u") == "{}"
    assert [name for name, _ in calls] == ["a", "b"] and calls[1][1] - calls[0][1] < 30   # nelaukiama
    while clock.now < 31:
        pool.chat("s", "u")
    assert "a" not in pool.disabled and any(n == "a" and t >= 30 for n, t in calls[2:])   # pailsėjo ir grįžo


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3", "NFR-18")
def test_daily_limit_429_disables_provider_at_once(work):
    providers = [
        {"name": "a", "model": "m", "requests_per_minute": 60, "requests_per_day": None, "tokens_per_day": None},
        {"name": "b", "model": "m", "requests_per_minute": 60, "requests_per_day": None, "tokens_per_day": None},
    ]

    def transport(provider, body):
        if provider["name"] == "a":
            raise http_error(provider, 429, headers={"retry-after": "7200"})
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 5}}

    pool = llm.ProviderPool(providers, transport=transport, clock=FakeClock(), sleep=lambda s: None)
    assert pool.chat("s", "u") == "{}" and "a" in pool.disabled


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3", "NFR-18")
def test_tokens_per_minute_limit_delays_next_request(work):
    provider = {"name": "a", "model": "m", "requests_per_minute": 60, "requests_per_day": None,
                "tokens_per_day": None, "tokens_per_minute": 3000}
    sent = []

    def transport(p, body):
        sent.append(clock.now)
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 2000}}

    clock = FakeClock()
    pool = llm.ProviderPool([provider], transport=transport, clock=clock, sleep=clock.sleep)
    for _ in range(3):
        pool.chat("s", "u", estimate=1000)
    assert sent[1] - sent[0] >= 60 and sent[2] - sent[1] >= 60   # 2000 + 2000 > 3000 per minutę


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3")
def test_label_stops_gracefully_when_no_provider_works(work):
    setup_work(records())

    def transport(provider, body):
        raise http_error(provider, 503)

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    pipeline.label(pool)                                     # be klaidos: tęsiama kitą kartą
    assert list(read_jsonl(pipeline.LINKS)) == [] and list(read_jsonl(pipeline.REJECTED)) == []
    assert set(pool.disabled) == {p["name"] for p in pool.providers}


@pytest.mark.ta("TA-200")
@pytest.mark.req("NI-24.3")
def test_label_has_its_own_earlier_deadline(work, monkeypatch):
    setup_work(records())
    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=lambda p, b: pytest.fail("užklausa"),
                            sleep=lambda s: None)
    monkeypatch.setattr(config, "LABEL_DEADLINE", 1.0)
    pipeline.label(pool)
    assert list(read_jsonl(pipeline.LINKS)) == []


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_label_leaves_part_of_the_daily_llm_limit_for_confirm(work, monkeypatch):
    setup_work(records())
    write_json(llm.USAGE_FILE, {llm._today(): {"groq": {"requests": 10, "tokens": 200_000},
                                               "cerebras": {"requests": 10, "tokens": 640_000}}})
    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=lambda p, b: pytest.fail("užklausa"),
                            sleep=lambda s: None)
    assert pool.share_used() == pytest.approx(0.7)
    pipeline.label(pool)                                   # 70 % panaudota – label neprašo
    assert list(read_jsonl(pipeline.LINKS)) == []
    monkeypatch.setattr(config, "LABEL_BUDGET_SHARE", 1.0)
    pool.disabled["groq"] = "429"                          # išjungtas teikėjas neskaičiuojamas
    assert pool.share_used() == pytest.approx(0.64)


def test_report_shows_progress_usage_and_keeps_history(work, monkeypatch):
    monkeypatch.setattr(config, "PROGRESS_FILE", work / "progress.jsonl")
    setup_work(records())
    write_jsonl(pipeline.LINKS, [{"id": "p1", "split": "train", "links": [{"kind": "life"}]}])
    write_jsonl(pipeline.REJECTED, [{"id": "p2", "stage": "label", "error": "nėra atsakymo 1"}])
    first = pipeline.report()
    assert "| Poros apdorotos (label) | 2 / 2 (100 %) |" in first
    assert "life: 1" in first and "label: nėra atsakymo 1 – 1" in first
    assert "Tempas" in pipeline.report()                     # antras paleidimas – yra istorija
    assert len(list(read_jsonl(config.PROGRESS_FILE))) == 2


@pytest.mark.ta("TA-205")
@pytest.mark.req("NI-24.7")
def test_manual_pairs_are_resolved_by_name_and_excerpt():
    cards = records()
    rows = [{"requires_card": "Card 4", "requires_excerpt": "gain life", "creates_card": "card 5",
             "creates_excerpt": "gain 1 life", "kind": "life"}]
    (pair,) = pipeline.resolve_manual_pairs(rows, cards)
    assert pair["requires"]["text"] == "Requires: Whenever you gain life"
    assert pair["creates"]["text"] == "Creates: You gain 1 life"
    with pytest.raises(ValueError, match="neturi"):
        pipeline.resolve_manual_pairs([{**rows[0], "creates_excerpt": "fly"}], cards)


def test_env_file_does_not_override_existing_variables(tmp_path, monkeypatch):
    from training_data.__main__ import load_env_file

    env = tmp_path / ".env"
    env.write_text('# komentaras\nGROQ_API_KEY="abc"\nexport CEREBRAS_API_KEY=xyz\n', encoding="utf-8")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("CEREBRAS_API_KEY", "jau")
    load_env_file(env)
    import os
    assert os.environ["GROQ_API_KEY"] == "abc" and os.environ["CEREBRAS_API_KEY"] == "jau"


@pytest.mark.ta("TA-196")
@pytest.mark.req("NI-24.1", "NFR-19")
def test_download_resumes_after_interruption(tmp_path, monkeypatch):
    import io
    import urllib.request

    class Response(io.BytesIO):
        def __init__(self, data, status):
            super().__init__(data)
            self.status = status

    calls = []

    def urlopen(request, timeout):
        calls.append(request.get_header("Range"))
        if len(calls) == 1:
            raise OSError("connection reset")
        return Response(b"world", 206)

    target = tmp_path / "file.json"
    target.with_suffix(".json.part").write_bytes(b"hello ")
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    sources.download_once("https://example.test/file", target)
    assert target.read_bytes() == b"hello world"
    assert calls == ["bytes=6-", "bytes=6-"]
    assert sources.download_once("https://example.test/file", target) == target and len(calls) == 2


@pytest.mark.ta("TA-205")
@pytest.mark.req("NI-24.7")
def test_manual_template_rows_are_read_and_blank_rows_skipped(tmp_path, monkeypatch):
    template = tmp_path / "manual.csv"
    template.write_text(
        "kind;requires_card;requires_excerpt;creates_card;creates_excerpt;note\n"
        "life;Card 4;gain life;Card 5;gain 1 life;\n"
        "tokens;;;;;\n"
        "card_draw;Card 4;;Card 5;gain;neužbaigta\n",
        encoding="utf-8-sig")
    monkeypatch.setattr(config, "MANUAL_PAIRS_CSV", template)
    monkeypatch.setattr(config, "MANUAL_PAIRS", tmp_path / "none.jsonl")
    rows = pipeline.manual_rows()
    assert [row["line"] for row in rows] == [2, 4]
    assert len(pipeline.resolve_manual_pairs(rows[:1], records())) == 1
    with pytest.raises(ValueError, match="neužpildyta: requires_excerpt"):
        pipeline.resolve_manual_pairs(rows[1:], records())


@pytest.mark.ta("TA-197")
@pytest.mark.req("NI-24.1")
def test_extra_sample_adds_only_new_train_pairs_within_card_limit(work, monkeypatch):
    assignment = {uid(n): "train" for n in range(1, 40)} | {uid(50): "test", uid(51): "test"}
    known = [[uid(1), uid(n)] for n in range(2, 40)] + [[uid(2), uid(3)], [uid(50), uid(51)]]
    write_json(pipeline.ASSIGNMENT, assignment)
    write_json(pipeline.W / "known_pairs.json", known)
    write_jsonl(pipeline.PAIRS, [{"id": "p", "pair": [uid(2), uid(3)], "split": "train", "combos": []}])
    combos = {(uid(2), uid(3)): ["2-3"], (uid(1), uid(4)): ["1-4", "1-4-9"]}
    monkeypatch.setattr(pipeline, "_combo_ids_by_pair", lambda: combos)
    result = pipeline.extra_sample(5)
    rows = list(read_jsonl(pipeline.PAIRS))
    pairs = [tuple(r["pair"]) for r in rows]
    assert result["added"] == 5 and len(rows) == 6 and len(pairs) == len(set(pairs))
    assert all(r["split"] == "train" for r in rows)              # validavimo ir testo poros nesikeičia
    assert rows[0]["id"] == "p" and rows[0]["combos"] == ["2-3"]  # anksčiau pridėtai porai – kombinacijos
    assert all(r["combos"] == combos.get(tuple(r["pair"]), []) for r in rows[1:])
    assert pipeline.extra_sample(100)["added"] < 100              # kortos riba: ne daugiau kaip 10 porų
    pairs = [tuple(r["pair"]) for r in read_jsonl(pipeline.PAIRS)]
    assert sum(uid(1) in pair for pair in pairs) <= config.MAX_PAIRS_PER_CARD


@pytest.mark.ta("TA-198")
@pytest.mark.req("NI-24.2", "FR-33")
def test_training_data_uses_the_server_state_splitter():
    import app.domain.state_split as server

    assert sources.split_card is server.split_card
    for item in (ALTAR, TOKENS, GAIN):     # visos serverio būsenos, kaip ir „Qdrant“ (NI-25)
        assert [s["text"] for s in sources.card_record(item)["states"]] == [
            s.text for s in server.split_card(item)]


@pytest.mark.ta("TA-198")
@pytest.mark.req("NI-24.2", "FR-33")
def test_casting_and_activation_costs_are_kept():
    """Atsukimo, manos ir pakartotinio išleidimo kombinacijoms reikia ir aktyvavimo, ir išleidimo kainų."""
    states = sources.card_record(TOKENS)["states"]
    assert "Requires: {1}, {T}" in [s["text"] for s in states]
    assert [s["text"] for s in states if s.get("casting_cost")] == [
        "Requires: casting a creature spell with mana cost {1}{B}"]
    assert [s["text"] for s in sources.card_record(GAIN)["states"]][2] == "Requires: {T}"


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_refresh_states_recomputes_cards_without_touching_pairs(work, monkeypatch, tmp_path):
    pytest.importorskip("app.tasks.catalog_update")  # backend priklausomybės (CI jas turi)
    cards = records()
    old = {k: {**v, "states": [s for s in v["states"] if s["text"] != "Requires: {T}"]} for k, v in cards.items()}
    setup_work(old)
    pairs_before = pipeline.PAIRS.read_text()
    legal = {"legalities": {"commander": "legal"}}
    dump = tmp_path / "scryfall_oracle_cards.jsonl"
    extra = card(77, "Flying")
    dump.write_text("\n".join(json.dumps({**c, **legal}) for c in (ALTAR, ARTIST, TOKENS, DRAW, GAIN, extra)))
    monkeypatch.setattr(sources, "download_scryfall_cards", lambda: dump)
    result = pipeline.refresh_states()
    assert result["cards"] == 5
    assert result["requires"]["after"] == result["requires"]["before"] + 1
    assert {c["id"]: c for c in read_jsonl(pipeline.CARDS)} == cards
    assert pipeline.PAIRS.read_text() == pairs_before


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_refresh_states_refuses_when_a_card_is_missing(work, monkeypatch, tmp_path):
    pytest.importorskip("app.tasks.catalog_update")  # backend priklausomybės (CI jas turi)
    setup_work(records())
    dump = tmp_path / "scryfall_oracle_cards.jsonl"
    dump.write_text(json.dumps({**ALTAR, "legalities": {"commander": "legal"}}))
    monkeypatch.setattr(sources, "download_scryfall_cards", lambda: dump)
    with pytest.raises(SystemExit, match="nerasta 4"):
        pipeline.refresh_states()


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_relabel_clears_only_the_first_labelled_pairs_and_they_go_first(work):
    setup_work(records())
    write_jsonl(pipeline.LINKS, [{"id": "p1", "pair": [uid(1), uid(2)], "split": "train", "links": [{"x": 1}]},
                                 {"id": "p2", "pair": [uid(4), uid(5)], "split": "test", "links": []}])
    write_jsonl(pipeline.CANDIDATES, [{"id": "c1", "pair_id": "p1"}, {"id": "c2", "pair_id": "p2"}])
    write_jsonl(pipeline.TRIPLETS, [{"id": "c1", "pair_id": "p1"}, {"id": "c2", "pair_id": "p2"}])
    write_jsonl(pipeline.REJECTED, [{"id": "p1", "stage": "label"}, {"id": "c3", "pair_id": "p1", "stage": "confirm"},
                                    {"id": "c4", "pair_id": "p2", "stage": "confirm"}])
    assert pipeline.relabel(1) == {"pairs": 1, "pairs_with_links": 1,
                                   "removed": {"links": 1, "candidates": 1, "triplets": 1, "rejected": 2}}
    assert [r["id"] for r in read_jsonl(pipeline.LINKS)] == ["p2"]
    assert [r["id"] for r in read_jsonl(pipeline.TRIPLETS)] == ["c2"]
    assert [r["id"] for r in read_jsonl(pipeline.REJECTED)] == ["c4"]
    sent = []

    def transport(provider, body):
        sent.append(body["messages"][1]["content"])
        return {"choices": [{"message": {"content": '{"pairs": [{"n": 1, "links": []}]}'}}], "usage": {"total_tokens": 9}}

    pipeline.label(llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None))
    rows = list(read_jsonl(pipeline.LINKS))
    assert [r["id"] for r in rows] == ["p2", "p1"] and rows[1]["reasoning"] == config.LLM_REASONING
    assert pipeline.relabel(0) == {"pairs": 0}                     # numatytai (RELABEL_FIRST=0) – nieko


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_reset_labels_clears_llm_work_but_keeps_pairs_and_usage(work):
    setup_work(records())
    write_jsonl(pipeline.LINKS, [{"id": "p1", "links": []}])
    write_jsonl(pipeline.REJECTED, [{"id": "p2", "stage": "label"}])
    write_jsonl(pipeline.CANDIDATES, [{"id": "c1"}])
    write_jsonl(pipeline.TRIPLETS, [{"id": "t1"}])
    write_json(llm.USAGE_FILE, {"groq": {}})
    assert pipeline.reset_labels() == {"links": 1, "candidates": 1, "triplets": 1, "rejected": 1}
    assert not any(p.exists() for p in (pipeline.LINKS, pipeline.REJECTED, pipeline.CANDIDATES, pipeline.TRIPLETS))
    assert pipeline.PAIRS.exists() and pipeline.CARDS.exists() and llm.USAGE_FILE.exists()
    assert pipeline.reset_labels() == {"links": 0, "candidates": 0, "triplets": 0, "rejected": 0}


@pytest.mark.ta("TA-207")
@pytest.mark.req("NFR-66")
def test_llm_receives_only_public_card_texts(work):
    cards = records()
    setup_work(cards)
    note = sources.combo_note({"id": "1-x", "produces": [{"feature": {"name": "Infinite death triggers"}}],
                               "description": "Sacrifice a creature.\nArtist triggers."})
    write_jsonl(pipeline.COMBOS, [note])
    known_texts = {s["text"] for card in cards.values() for s in card["states"]}
    public = ({f"Card {side}: {c['name']}" for c in cards.values() for side in "AB"}
              | {"Combo: Infinite death triggers", "Steps: Sacrifice a creature. / Artist triggers."})
    prompts = []

    def transport(provider, body):
        prompts.extend(m["content"] for m in body["messages"])
        return {"choices": [{"message": {"content": '{"pairs": []}'}}], "usage": {"total_tokens": 10}}

    pipeline.label(llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None))
    user_prompts = prompts[1::2]
    assert user_prompts
    for prompt in user_prompts:
        for line in prompt.splitlines():
            if " | " in line:
                assert line.split(" | ", 1)[1] in known_texts  # kortų būsenos
            else:   # pavadinimai ir viešas Spellbook kombinacijos aprašymas – jokių aibių ar ID
                assert line == "" or line.startswith("Pair ") or line in public, line
    assert "Steps: Sacrifice a creature. / Artist triggers." in user_prompts[0]
    assert not any("@" in p for p in prompts)


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_first_llm_answers_are_logged_for_diagnosis(work, monkeypatch, caplog):
    setup_work(records())
    monkeypatch.setattr(config, "LLM_LOG_ANSWERS", 1)

    def transport(provider, body):
        return {"choices": [{"message": {"content": '{"pairs": []}'}}],
                "usage": {"total_tokens": 10, "completion_tokens": 4}}

    caplog.set_level("INFO")
    pipeline.label(llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None))
    logged = [r.getMessage() for r in caplog.records if r.getMessage().startswith("LLM užklausa")]
    assert len(logged) == 1 and "Pair 1" in logged[0] and '{"pairs": []}' in logged[0]
    assert any("(atsakymas 4)" in r.getMessage() for r in caplog.records)


@pytest.mark.ta("TA-203")
@pytest.mark.req("NI-24.6")
def test_combo_notes_are_saved_once_and_the_smallest_combo_is_used(work, monkeypatch):
    setup_work(records())
    write_jsonl(pipeline.PAIRS, [{"id": "p1", "pair": [uid(1), uid(2)], "split": "train",
                                  "combos": ["1-2-3-x", "1-x", "gone-x"]}])
    asked = []

    def fake(path, wanted):
        asked.append(set(wanted))
        return {c: sources.combo_note({"id": c, "description": "x" * 2000}) for c in wanted if c != "gone-x"}

    monkeypatch.setattr(sources, "download_spellbook", lambda: None)
    monkeypatch.setattr(sources, "combo_notes", fake)
    assert pipeline.combo_notes() == {"known": 0, "added": 2, "with_steps": 2, "missing": 1}
    assert pipeline.combo_notes()["added"] == 0 and len(asked) == 1   # nerastos nebeieškomos
    notes = {r["id"]: r for r in read_jsonl(pipeline.COMBOS)}
    assert len(notes["1-x"]["steps"]) == sources.NOTE_CHARS and notes["1-x"]["steps"].endswith("…")
    assert pipeline._pair_note(next(read_jsonl(pipeline.PAIRS)), notes)["id"] == "1-x"
    assert pipeline._pair_note({"combos": ["gone-x"]}, notes) is None


@pytest.mark.ta("TA-208")
@pytest.mark.req("NFR-58")
def test_new_llm_provider_is_configuration_only(work, monkeypatch):
    provider = {"name": "kitas", "url": "https://example.test/v1/chat/completions", "model": "gpt-oss-120b",
                "key_env": "KITAS_API_KEY", "requests_per_minute": 60, "requests_per_day": None,
                "tokens_per_day": None}
    monkeypatch.setenv("KITAS_API_KEY", "x")
    sent = []

    def transport(p, body):
        sent.append((p["name"], body["model"]))
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 5}}

    pool = llm.ProviderPool([provider], transport=transport, sleep=lambda s: None)
    assert pool.chat("s", "u") == "{}"
    assert sent == [("kitas", "gpt-oss-120b")]


@pytest.mark.ta("TA-208")
@pytest.mark.req("NFR-58")
def test_extra_key_accounts_used_only_with_key(work, monkeypatch):
    for p in config.LLM_PROVIDERS:
        monkeypatch.delenv(p["key_env"], raising=False)
    names = {p["name"]: p for p in config.LLM_PROVIDERS}
    assert names["groq-kostas"]["key_env"] == "GROQ_API_KEY_KOSTAS"
    assert names["cerebras-ernestas"]["key_env"] == "CEREBRAS_API_KEY_ERNESTAS"
    sent = []

    def transport(p, body):
        sent.append(p["name"])
        return {"choices": [{"message": {"content": "{}"}}], "usage": {"total_tokens": 5}}

    pool = llm.ProviderPool(config.LLM_PROVIDERS, transport=transport, sleep=lambda s: None)
    assert [p["name"] for p in pool.providers] == ["groq", "cerebras"]   # be raktų – tik pagrindinės

    monkeypatch.setenv("GROQ_API_KEY_KOSTAS", "k")
    only = [p for p in config.LLM_PROVIDERS if p["name"] == "groq-kostas"]
    pool = llm.ProviderPool(only, transport=transport, sleep=lambda s: None)
    assert pool.chat("s", "u") == "{}"
    assert sent == ["groq-kostas"] and pool._day("groq-kostas")["requests"] == 1   # atskiras sunaudojimas
    assert pool._day("groq")["requests"] == 0


def processed_row(n: int, split: str, anchor: int, positive: int, negative: int, **extra) -> dict:
    def state(card):
        return {"card_id": uid(card), "state_id": f"{uid(card)}::1:c", "text": f"Creates: {card}"}
    return {"id": f"t{n}", "split": split, "kind": "tokens", "sentence": "I need tokens.",
            "negative_source": "model", "anchor": state(anchor), "positive": state(positive),
            "negative": state(negative), **extra}


@pytest.mark.ta("TA-203", "TA-204", "TA-205")
@pytest.mark.req("NI-24.6", "NI-24.7", "NFR-13")
def test_verify_accepts_consistent_data_and_reports_every_rule(work):
    assignment = {uid(1): "train", uid(2): "train", uid(3): "train", uid(4): "validation", uid(5): "test"}
    write_json(pipeline.ASSIGNMENT, assignment)
    write_jsonl(pipeline.PAIRS, [{"id": "p1", "pair": [uid(1), uid(2)], "split": "train"},
                                 {"id": "p2", "pair": [uid(1), uid(5)], "split": "test"}])
    manual = [{"id": "m1", "kind": "life",
               "requires": {"card_id": uid(5), "state_id": "a", "text": "Requires: x"},
               "creates": {"card_id": uid(5), "state_id": "b", "text": "Creates: y"}}]
    write_jsonl(config.PROCESSED_DIR / "test_manual.jsonl", manual)
    write_jsonl(config.PROCESSED_DIR / "train.jsonl", [processed_row(1, "train", 1, 2, 3)])
    write_jsonl(config.PROCESSED_DIR / "validation.jsonl", [processed_row(2, "validation", 4, 1, 4)])
    write_jsonl(config.PROCESSED_DIR / "test.jsonl", [processed_row(3, "test", 5, 1, 3)])
    result = pipeline.verify()
    assert result["problems"] == 0 and result["administrator_reviewed"] is False

    write_jsonl(pipeline.PAIRS, [{"id": "p1", "pair": [uid(1), uid(5)], "split": "train"}])  # turėtų būti test
    write_jsonl(config.PROCESSED_DIR / "train.jsonl", [
        processed_row(1, "train", 1, 2, 4),                    # neigiamas iš validacijos aibės
        processed_row(4, "train", 1, 2, 3, kind="explosions"),  # schema: nežinoma rūšis
        {k: v for k, v in processed_row(5, "train", 1, 2, 3).items() if k != "sentence"},
    ])
    assignment[uid(5)] = "train"                                 # rankinės poros korta ne testavimo
    write_json(pipeline.ASSIGNMENT, assignment)
    assert pipeline.verify()["problems"] >= 5


@pytest.mark.ta("TA-202")
@pytest.mark.req("NI-24.5")
def test_review_evidence_requires_sample_and_error_rate(work):
    write_jsonl(config.PROCESSED_DIR / "train.jsonl", [processed_row(n, "train", 1, 2, 3) for n in range(5)])
    write_json(pipeline.DECISIONS, {"error_rate": 0.2, "reviewed": 5, "decisions": {}})
    assert pipeline.verify()["administrator_reviewed"] is False
    write_json(pipeline.DECISIONS, {"error_rate": 0.0, "reviewed": 5, "decisions": {}})
    assert pipeline.verify()["administrator_reviewed"] is True


@pytest.mark.ta("TA-202")
@pytest.mark.req("NI-24.5")
def test_review_sample_is_proportional_to_interaction_kinds(work):
    rows = [processed_row(n, "train", 1, 2, 3, kind="tokens" if n < 80 else "mana") for n in range(100)]
    write_jsonl(pipeline.TRIPLETS, rows)
    pipeline.review_sample(size=10)
    with pipeline.REVIEW.open(encoding="utf-8-sig", newline="") as file:
        kinds = [r["kind"] for r in csv.DictReader(file, delimiter=";")]
    assert kinds.count("tokens") == 8 and kinds.count("mana") == 2

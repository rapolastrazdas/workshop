import csv
import hashlib
import logging
import os
import random
from collections import Counter, defaultdict

from . import config, llm, sources, splits
from .jsonl import append_jsonl, read_json, read_jsonl, write_json, write_jsonl

LOG = logging.getLogger(__name__)
W = config.WORK_DIR
CARDS, ASSIGNMENT, PAIRS = W / "cards.jsonl", W / "assignment.json", W / "pairs.jsonl"
LINKS, REJECTED = W / "links.jsonl", W / "rejected.jsonl"
CANDIDATES, TRIPLETS = W / "candidates.jsonl", W / "triplets.jsonl"
REVIEW, DECISIONS = W / "review.csv", W / "review_decisions.json"
MANUAL_RESOLVED = W / "manual_pairs.jsonl"
COMBOS = W / "combos.jsonl"   # kombinacijų aprašymai (Spellbook) LLM užklausai


def short_id(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:12]


def _cards() -> dict[str, dict]:
    return {card["id"]: card for card in read_jsonl(CARDS)}


MANUAL_COLUMNS = ["kind", "requires_card", "requires_excerpt", "creates_card", "creates_excerpt", "note"]


def manual_rows() -> list[dict]:
    """Rankinės poros iš trafareto (CSV) ir (ar) JSONL; tuščios trafareto eilutės praleidžiamos."""
    rows = list(read_jsonl(config.MANUAL_PAIRS))
    if config.MANUAL_PAIRS_CSV.exists():
        with config.MANUAL_PAIRS_CSV.open(encoding="utf-8-sig", newline="") as file:
            for number, row in enumerate(csv.DictReader(file, delimiter=";"), start=2):
                row = {key: (value or "").strip() for key, value in row.items() if key}
                if row.get("requires_card") or row.get("creates_card"):
                    rows.append({**row, "line": number})
    return rows


def check_manual() -> dict:
    """Patikrina trafaretą: kiekvienai eilutei – būsenos arba klaida su galimomis būsenomis."""
    all_cards = sources.load_cards(sources.download_scryfall_cards())
    rows, ok, errors = manual_rows(), 0, []
    for row in rows:
        try:
            resolve_manual_pairs([row], all_cards)
            ok += 1
        except (ValueError, KeyError) as error:
            errors.append(f"eilutė {row.get('line', '?')}: {error}")
    for error in errors:
        LOG.warning(error)
    return {"tinkamos": ok, "klaidos": len(errors), "rūšys": dict(Counter(r.get("kind") for r in rows))}


def resolve_manual_pairs(rows: list[dict], all_cards: dict[str, dict]) -> list[dict]:
    by_name = {card["name"].lower(): card for card in all_cards.values()}

    def find(name: str, excerpt: str, kind: str) -> tuple[dict, dict]:
        card = by_name.get(name.lower())
        if not card:
            raise ValueError(f"Rankinėje poroje nerasta korta „{name}“")
        wanted, states = excerpt.lower(), sources.states_of(card, kind)
        # Pirmiausia pačios būsenos tekstas: vienas gebėjimas gali turėti kelias tos pačios rūšies būsenas.
        for field in ("text", "ability_text"):
            for state in states:
                if wanted in state[field].lower():
                    return card, state
        options = "; ".join(s["text"] for s in sources.states_of(card, kind))
        raise ValueError(f"„{name}“ neturi {kind} būsenos su „{excerpt}“. Yra: {options}")

    resolved = []
    for row in rows:
        missing = [key for key in MANUAL_COLUMNS[:5] if not row.get(key)]
        if missing:
            raise ValueError(f"neužpildyta: {', '.join(missing)}")
        req_card, req = find(row["requires_card"], row["requires_excerpt"], "requires")
        cre_card, cre = find(row["creates_card"], row["creates_excerpt"], "creates")
        if row.get("kind") not in config.INTERACTION_KINDS:
            raise ValueError(f"Nežinoma sąveikos rūšis: {row.get('kind')}")
        resolved.append({
            "id": short_id("manual", req["id"], cre["id"]), "kind": row["kind"],
            "requires": {"card_id": req_card["id"], "state_id": req["id"], "text": req["text"]},
            "creates": {"card_id": cre_card["id"], "state_id": cre["id"], "text": cre["text"]},
        })
    return resolved


def prepare() -> None:
    spellbook, scryfall = sources.download_spellbook(), sources.download_scryfall_cards()
    combos = sources.load_combos(spellbook)
    pairs = sources.combo_pairs(combos)
    all_cards = sources.load_cards(scryfall)
    manual = resolve_manual_pairs(manual_rows(), all_cards)
    manual_cards = {p[side]["card_id"] for p in manual for side in ("requires", "creates")}

    combo_cards = {card for pair in pairs for card in pair}
    cards = {card_id: all_cards[card_id] for card_id in combo_cards if card_id in all_cards}
    pairs = {pair: ids for pair, ids in pairs.items() if all(card in cards for card in pair)}
    for card_id in manual_cards:
        cards.setdefault(card_id, all_cards[card_id])

    assignment = splits.assign_cards(cards, pairs, sources.functional_key, manual_cards)
    sample = splits.sample_pairs(list(pairs), assignment)
    for row in sample:
        row["id"] = short_id(*row["pair"])
        row["combos"] = pairs[tuple(row["pair"])][:5]
    write_jsonl(CARDS, (cards[card_id] for card_id in sorted(cards)))
    write_json(ASSIGNMENT, assignment)
    write_jsonl(PAIRS, sample)
    write_json(W / "known_pairs.json", sorted(map(list, pairs)))
    write_jsonl(MANUAL_RESOLVED, manual)
    LOG.info("Kombinacijų: %d, porų: %d, kortų: %d, imtis: %s, rankinių porų: %d",
             len(combos), len(pairs), len(cards), dict(Counter(r["split"] for r in sample)), len(manual))


def _combo_ids_by_pair() -> dict[tuple[str, str], list[str]]:
    """Poros → jos kombinacijų ID (Spellbook, srautu), kad „combo-notes“ rastų žingsnius ir naujoms poroms."""
    return sources.combo_pairs(sources.load_combos(sources.download_spellbook()))


def extra_sample(count: int | None = None) -> dict:
    """Papildoma mokymo porų imtis (aibės, validavimo ir testo poros nesikeičia; ≤ MAX_PAIRS_PER_CARD
    porų kortai). Naujoms ir anksčiau be kombinacijų pridėtoms poroms įrašomi kombinacijų ID."""
    count = count or config.EXTRA_PAIRS
    assignment = read_json(ASSIGNMENT)
    known = [tuple(pair) for pair in read_json(W / "known_pairs.json")]
    taken = list(read_jsonl(PAIRS))
    used = Counter(card for row in taken for card in row["pair"])
    extra = splits.sample_pairs(known, assignment, targets={"train": count}, used=used,
                                exclude={tuple(row["pair"]) for row in taken},
                                seed=config.SEED + len(taken))
    combos = _combo_ids_by_pair()
    backfilled = 0
    for row in taken:
        if not row.get("combos") and (found := combos.get(tuple(row["pair"]))):
            row["combos"] = found[:5]
            backfilled += 1
    for row in extra:
        row["id"] = short_id(*row["pair"])
        row["combos"] = combos.get(tuple(row["pair"]), [])[:5]
    write_jsonl(PAIRS, taken + extra)
    result = {"asked": count, "added": len(extra), "with_combos": sum(1 for r in extra if r["combos"]),
              "backfilled_combos": backfilled, "pairs": len(taken) + len(extra),
              "train_pairs": sum(1 for r in taken + extra if r["split"] == "train")}
    LOG.info("extra: %s", result)
    if len(extra) < count:
        LOG.warning("extra: pridėta tik %d iš %d – kitos mokymo poros viršytų %d porų kortai ribą",
                    len(extra), count, config.MAX_PAIRS_PER_CARD)
    return result


def _batches(rows: list, size: int = config.PAIRS_PER_REQUEST):
    for start in range(0, len(rows), size):
        yield rows[start:start + size]


def combo_notes() -> dict:
    """Išsaugo porų kombinacijų aprašymus (ką sukuria, prielaidos, žingsniai) „label“ užklausoms.
    Papildo tik trūkstamus; Spellbook faile nerastos kombinacijos pažymimos, kad nebūtų ieškoma vėl."""
    known = {row["id"] for row in read_jsonl(COMBOS)}
    wanted = {combo for row in read_jsonl(PAIRS) for combo in row.get("combos", [])} - known
    if not wanted:
        LOG.info("combo-notes: visi %d aprašymai jau yra", len(known))
        return {"known": len(known), "added": 0, "missing": 0}
    LOG.info("combo-notes: ieškoma %d kombinacijų Spellbook faile", len(wanted))
    found = sources.combo_notes(sources.download_spellbook(), wanted)
    missing = sorted(wanted - set(found))
    for note in found.values():
        append_jsonl(COMBOS, note)
    for combo in missing:
        append_jsonl(COMBOS, {"id": combo, "missing": True})
    with_steps = sum(1 for note in found.values() if note["steps"])
    result = {"known": len(known), "added": len(found), "with_steps": with_steps, "missing": len(missing)}
    LOG.info("combo-notes: %s", result)
    if missing:
        LOG.warning("combo-notes: Spellbook faile nerasta %d kombinacijų, pvz., %s", len(missing), missing[:3])
    return result


def _pair_note(row: dict, notes: dict[str, dict]) -> dict | None:
    """Mažiausios (mažiausiai kortų) kombinacijos aprašymas – joje poros sąveika aiškiausia."""
    usable = [notes[c] for c in row.get("combos", []) if c in notes and not notes[c].get("missing")]
    return min(usable, key=lambda note: len(note["id"].split("-")), default=None)


def label(pool: llm.ProviderPool | None = None) -> None:
    pool = pool or llm.ProviderPool()
    cards = _cards()
    notes = {row["id"]: row for row in read_jsonl(COMBOS)}
    if not notes:
        LOG.warning("label: nėra kombinacijų aprašymų (paleiskite „combo-notes“) – LLM matys tik būsenas")
    done = {row["id"] for row in read_jsonl(LINKS)} | {row["id"] for row in read_jsonl(REJECTED)}
    pending = [row for row in read_jsonl(PAIRS) if row["id"] not in done]
    prompt = llm.link_prompt()
    labelled = rejected = 0
    LOG.info("label: %d porų dar nepažymėta", len(pending))
    for batch in _batches(pending):
        if (share := pool.share_used()) >= config.LABEL_BUDGET_SHARE:
            LOG.info("label: panaudota %.0f %% šiandienos LLM limitų (riba %.0f %%) – likusi dalis paliekama "
                     "confirm; tęsiama kitą kartą (pažymėta %d, liko %d porų)", share * 100,
                     config.LABEL_BUDGET_SHARE * 100, labelled, len(pending) - labelled - rejected)
            return
        if config.time_is_up() or config.time_is_up(config.LABEL_DEADLINE):
            LOG.info("label: pasiekta laiko riba – tęsiama kitą kartą (pažymėta %d, atmesta %d, liko %d porų)",
                     labelled, rejected, len(pending) - labelled - rejected)
            return
        pairs = [(*(cards[card_id] for card_id in row["pair"]), _pair_note(row, notes)) for row in batch]
        same_card = llm.STATS["same_card"]
        try:
            results, errors = llm.ask_batch(pool, prompt, pairs, llm.link_batch,
                                            llm.validate_link_entry, "pairs")
        except llm.QuotaExhausted:
            LOG.warning("Šiandienos LLM limitai išnaudoti. Paleiskite „label“ rytoj – darbas tęsis.")
            return
        except llm.ProviderError as error:
            LOG.warning("LLM teikėjas nepasiekiamas (%s). Paleiskite „label“ vėliau – darbas tęsis.", error)
            return
        for index, row in enumerate(batch):
            if index in results:
                append_jsonl(LINKS, {**row, "links": results[index], "reasoning": config.LLM_REASONING})
            else:
                append_jsonl(REJECTED, {**row, "stage": "label", "error": errors[index]})
        labelled += len(results)
        rejected += len(errors)
        links = sum(len(r) for r in results.values())
        LOG.info("label: paketas %d porų (%d su kombinacijos žingsniais) – %d ryšių, %d tos pačios kortos "
                 "praleista, %d atmesta; iš viso pažymėta %d, atmesta %d, liko %d",
                 len(batch), sum(1 for p in pairs if p[2]), links, llm.STATS["same_card"] - same_card,
                 len(errors), labelled, rejected, len(pending) - labelled - rejected)
    if pending:
        LOG.info("label: visos poros apdorotos (šįkart pažymėta %d, atmesta %d)", labelled, rejected)


def load_encoder():
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(config.BASE_MODEL)
    return lambda texts: model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)


def _pool_splits(split: str) -> set[str]:
    return {"train"} if split == "train" else {"train", split}


def _known_answers(cards: dict, links_rows: list[dict] | None = None) -> dict[str, set[str]]:
    """Visi LLM susieti teisingi atsakymai (kuriamų būsenų tekstai) kiekvienam reikalaujamos būsenos tekstui.
    Daug kortų turi pažodžiui vienodas būsenas, todėl neigiamas negali būti nei toks pat tekstas kaip
    teigiamas, nei kitas tai pačiai užklausai žinomas teisingas atsakymas."""
    known: dict[str, set[str]] = defaultdict(set)
    for row in read_jsonl(LINKS) if links_rows is None else links_rows:
        for link in row["links"]:
            known[_state(cards, link["requires"])["text"]].add(_state(cards, link["creates"])["text"])
    return known


def clean_negatives() -> dict:
    """Pašalina tripletus, kurių neigiamas tekstas lygus teigiamam ar kitam žinomam tos pačios užklausos
    teisingam atsakymui; kitas „mine“ ir „confirm“ jiems parenka tikrus sunkius neigiamus (tie patys ID)."""
    cards = _cards()
    known = _known_answers(cards)
    kept, removed = [], Counter()
    for row in read_jsonl(TRIPLETS):
        correct = known.get(row["anchor"]["text"], set()) | {row["positive"]["text"]}
        if row["negative"]["text"] in correct:
            removed[row["split"]] += 1
        else:
            kept.append(row)
    if removed:
        write_jsonl(TRIPLETS, kept)
        LOG.warning("clean-negatives: pašalinta %d tripletų su teisingu atsakymu kaip neigiamu %s – "
                    "jie bus patvirtinti iš naujo", sum(removed.values()), dict(removed))
    else:
        LOG.info("clean-negatives: visi %d tripletų neigiami švarūs", len(kept))
    return {"removed": dict(removed), "kept": len(kept)}


def mine_candidates(encode=None) -> None:
    import numpy as np

    encode = encode or load_encoder()
    cards, assignment = _cards(), read_json(ASSIGNMENT)
    partners = defaultdict(set)
    for a, b in read_json(W / "known_pairs.json"):
        partners[a].add(b)
        partners[b].add(a)
    pool = [(card_id, state) for card_id, card in sorted(cards.items())
            for state in sources.states_of(card, "creates")]
    links_rows = list(read_jsonl(LINKS))
    LOG.info("mine: %d pažymėtų porų, %d ryšių; koduojama %d kuriamų būsenų iš %d kortų",
             len(links_rows), sum(len(r["links"]) for r in links_rows), len(pool), len(cards))
    import time as _time
    started = _time.monotonic()
    vectors = np.asarray(encode([state["text"] for _, state in pool]))
    LOG.info("mine: būsenos užkoduotos per %.0f s", _time.monotonic() - started)
    index = {state["id"]: i for i, (_, state) in enumerate(pool)}
    known = _known_answers(cards, links_rows)

    rows, skipped = [], 0
    for row in links_rows:
        allowed = _pool_splits(row["split"])
        for link in row["links"]:
            anchor_card = link["requires"].split(":")[0]
            blocked = partners[anchor_card] | {anchor_card}
            # Ne tik kitos kortos: ir ne tas pats tekstas kaip teigiamas, ne kitas žinomas teisingas
            # atsakymas, be pasikartojančių tekstų (anksčiau ~1/3 neigiamų buvo lygūs teigiamam).
            correct = known[_state(cards, link["requires"])["text"]] | {_state(cards, link["creates"])["text"]}
            scores = vectors @ vectors[index[link["creates"]]]
            candidates, texts = [], set()
            for i in np.argsort(-scores):
                card_id, state = pool[i]
                if card_id in blocked or assignment.get(card_id) not in allowed:
                    continue
                if state["text"] in correct or state["text"] in texts:
                    skipped += 1
                    continue
                texts.add(state["text"])
                candidates.append({"id": state["id"], "text": state["text"]})
                if len(candidates) == config.HARD_NEGATIVE_CANDIDATES:
                    break
            rows.append({"id": short_id(row["id"], link["requires"], link["creates"]),
                         "pair_id": row["id"], "split": row["split"], "link": link,
                         "candidates": candidates})
    write_jsonl(CANDIDATES, rows)
    LOG.info("mine: kandidatų eilučių %d (%s); be kandidatų %d; praleista teisingų ar pasikartojančių "
             "tekstų %d", len(rows), dict(Counter(r["split"] for r in rows)),
             sum(1 for r in rows if not r["candidates"]), skipped)


def _state(cards: dict, state_id: str) -> dict:
    card = cards[state_id.split(":")[0]]
    state = next(s for s in card["states"] if s["id"] == state_id)
    return {"card_id": card["id"], "state_id": state_id, "text": state["text"]}


def confirm(pool: llm.ProviderPool | None = None, seed: int = config.SEED) -> None:
    pool = pool or llm.ProviderPool()
    cards, assignment = _cards(), read_json(ASSIGNMENT)
    rng = random.Random(seed)
    done = {row["id"] for row in read_jsonl(TRIPLETS)} | {row["id"] for row in read_jsonl(REJECTED)}
    partners = defaultdict(set)
    for a, b in read_json(W / "known_pairs.json"):
        partners[a].add(b)
        partners[b].add(a)
    train_creates = [(card_id, s) for card_id, card in sorted(cards.items())
                     if assignment.get(card_id) == "train" for s in sources.states_of(card, "creates")]
    pending = [row for row in read_jsonl(CANDIDATES) if row["id"] not in done]
    known = _known_answers(cards)
    LOG.info("confirm: %d kandidatų sąrašų dar nepatvirtinta", len(pending))
    processed = 0
    for batch in _batches(pending):
        if config.time_is_up():
            LOG.info("confirm: pasiekta laiko riba – tęsiama kitą kartą (apdorota %d iš %d)",
                     processed, len(pending))
            return
        anchors = [_state(cards, row["link"]["requires"]) for row in batch]
        asked = [i for i, row in enumerate(batch) if row["candidates"]]
        try:
            results, errors = llm.ask_batch(
                pool, llm.CONFIRM_PROMPT, [(anchors[i], batch[i]["candidates"]) for i in asked],
                llm.confirm_batch, llm.validate_confirmation, "tasks")
        except llm.QuotaExhausted:
            LOG.warning("Šiandienos LLM limitai išnaudoti. Paleiskite „confirm“ rytoj.")
            return
        except llm.ProviderError as error:
            LOG.warning("LLM teikėjas nepasiekiamas (%s). Paleiskite „confirm“ vėliau.", error)
            return
        confirmed = {asked[k]: ids for k, ids in results.items()}
        failed = {asked[k]: error for k, error in errors.items()}
        for index, row in enumerate(batch):
            if index in failed:
                append_jsonl(REJECTED, {"id": row["id"], "pair_id": row["pair_id"], "stage": "confirm",
                                        "error": failed[index]})
                continue
            anchor, negative, source = anchors[index], None, "model"
            if confirmed.get(index):
                negative = _state(cards, confirmed[index][0])
            else:
                blocked = partners[anchor["card_id"]] | {anchor["card_id"]}
                correct = known[anchor["text"]] | {_state(cards, row["link"]["creates"])["text"]}
                _, choice = rng.choice([item for item in train_creates
                                        if item[0] not in blocked and item[1]["text"] not in correct])
                negative, source = _state(cards, choice["id"]), "random"
            link = row["link"]
            append_jsonl(TRIPLETS, {
                "id": row["id"], "split": row["split"], "pair_id": row["pair_id"],
                "anchor": anchor, "positive": _state(cards, link["creates"]), "negative": negative,
                "negative_source": source, "kind": link["kind"], "sentence": link["sentence"],
            })
        processed += len(batch)
        LOG.info("confirm: paketas %d – %d atmesta; iš viso apdorota %d iš %d", len(batch), len(failed),
                 processed, len(pending))


REVIEW_COLUMNS = ["id", "kind", "anchor", "positive", "negative", "sentence",
                  "verdict", "fixed_kind", "fixed_sentence", "note"]


def review_sample(size: int = config.REVIEW_SAMPLE, seed: int = config.SEED) -> None:
    triplets = list(read_jsonl(TRIPLETS))
    by_kind = defaultdict(list)
    for row in triplets:
        by_kind[row["kind"]].append(row)
    rng = random.Random(seed)
    chosen = []
    for _kind, rows in sorted(by_kind.items()):
        quota = max(1, round(size * len(rows) / max(1, len(triplets))))
        chosen.extend(rng.sample(rows, min(quota, len(rows))))
    REVIEW.parent.mkdir(parents=True, exist_ok=True)
    with REVIEW.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, REVIEW_COLUMNS, delimiter=";")
        writer.writeheader()
        for row in chosen:
            writer.writerow({"id": row["id"], "kind": row["kind"], "anchor": row["anchor"]["text"],
                             "positive": row["positive"]["text"], "negative": row["negative"]["text"],
                             "sentence": row["sentence"], "verdict": "ok"})
    LOG.info("Peržiūrai paruošta %d tripletų: %s", len(chosen), REVIEW)


def review_apply() -> float:
    with REVIEW.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file, delimiter=";"))
    decisions, errors = {}, 0
    for row in rows:
        verdict = (row.get("verdict") or "ok").strip().lower()
        if verdict not in {"ok", "fix", "reject"}:
            raise ValueError(f"{row['id']}: verdict turi būti ok, fix arba reject")
        if verdict == "fix" and row.get("fixed_kind") and row["fixed_kind"] not in config.INTERACTION_KINDS:
            raise ValueError(f"{row['id']}: nežinoma rūšis {row['fixed_kind']}")
        errors += verdict != "ok"
        decisions[row["id"]] = {"verdict": verdict, "kind": row.get("fixed_kind") or None,
                                "sentence": row.get("fixed_sentence") or None}
    rate = errors / max(1, len(rows))
    write_json(DECISIONS, {"error_rate": rate, "reviewed": len(rows), "decisions": decisions})
    if rate > config.REVIEW_MAX_ERROR_RATE:
        LOG.warning("Klaidų %.1f %% > 10 %%: pataisykite LLM užklausą (llm.py) ir sudarykite rinkinius "
                    "iš naujo (ištrinkite links.jsonl, candidates.jsonl, triplets.jsonl).", rate * 100)
    else:
        LOG.info("Klaidų %.1f %%: pataisymai bus pritaikyti eksportuojant.", rate * 100)
    return rate


def cap_per_anchor(rows: list[dict], limit: int) -> tuple[list[dict], dict]:
    """Ne daugiau kaip `limit` eilučių vienam reikalaujamos būsenos tekstui. Pirmiausia paliekami skirtingi
    teisingi atsakymai (įvairovė), toliau – pagal ID (tolygiai, atkartojamai); eilių tvarka nesikeičia."""
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[row["anchor"]["text"]].append(row)
    keep: set[str] = set()
    for group in groups.values():
        if len(group) <= limit:
            keep.update(r["id"] for r in group)
            continue
        seen, first, rest = set(), [], []
        for row in sorted(group, key=lambda r: r["id"]):
            (rest if row["positive"]["text"] in seen else first).append(row)
            seen.add(row["positive"]["text"])
        keep.update(r["id"] for r in (first + rest)[:limit])
    kept = [r for r in rows if r["id"] in keep]
    over = sorted(((len(g), a) for a, g in groups.items() if len(g) > limit), reverse=True)
    return kept, {"limit": limit, "dropped": len(rows) - len(kept),
                  "anchors_over_limit": len(over), "largest": [[a, n] for n, a in over[:5]]}


def export() -> dict:
    review = read_json(DECISIONS, {"decisions": {}, "error_rate": None})
    decisions = review["decisions"]
    out = {name: [] for name in splits.SPLITS}
    for row in read_jsonl(TRIPLETS):
        decision = decisions.get(row["id"], {"verdict": "ok"})
        if decision["verdict"] == "reject":
            continue
        if decision["verdict"] == "fix":
            row = {**row, "kind": decision.get("kind") or row["kind"],
                   "sentence": decision.get("sentence") or row["sentence"], "reviewed": "fixed"}
        elif row["id"] in decisions:
            row = {**row, "reviewed": "ok"}
        out[row["split"]].append(row)
    out["train"], capped = cap_per_anchor(out["train"], config.MAX_TRAIN_ROWS_PER_ANCHOR)
    counts = {name: write_jsonl(config.PROCESSED_DIR / f"{name}.jsonl", rows) for name, rows in out.items()}
    counts["test_manual"] = write_jsonl(config.PROCESSED_DIR / "test_manual.jsonl", read_jsonl(MANUAL_RESOLVED))
    summary = {
        "seed": config.SEED, "base_model": config.BASE_MODEL, "counts": counts,
        "kinds": {name: dict(Counter(r["kind"] for r in rows)) for name, rows in out.items()},
        "negative_sources": dict(Counter(r["negative_source"] for rows in out.values() for r in rows)),
        "rejected_by_llm": sum(1 for _ in read_jsonl(REJECTED)),
        "train_capped_per_anchor": capped,
        "review_error_rate": review["error_rate"],
    }
    write_json(config.PROCESSED_DIR / "summary.json", summary)
    LOG.info("export: tripletai %s, rankinių porų %d, neigiami %s; mokymo eilučių virš %d vienam "
             "užklausos tekstui praleista %d", {k: v for k, v in counts.items() if k != "test_manual"},
             counts["test_manual"], summary["negative_sources"], config.MAX_TRAIN_ROWS_PER_ANCHOR, capped["dropped"])
    if counts["train"] < config.MIN_TRAIN_PAIRS:
        LOG.warning("Mokymo tripletų %d < %d: paleiskite „extra“, tada „label“, „mine“, „confirm“.",
                    counts["train"], config.MIN_TRAIN_PAIRS)
    return summary


def status() -> dict:
    result = {
        "pairs": Counter(r["split"] for r in read_jsonl(PAIRS)),
        "labelled": sum(1 for _ in read_jsonl(LINKS)),
        "links": sum(len(r["links"]) for r in read_jsonl(LINKS)),
        "triplets": Counter(r["split"] for r in read_jsonl(TRIPLETS)),
        "rejected": Counter(r["stage"] for r in read_jsonl(REJECTED)),
        "llm_usage": read_json(llm.USAGE_FILE, {}),
    }
    return result


def refresh_states() -> dict:
    """Perskaičiuoja kortų būsenas (FR-33) toms pačioms kortoms, nekeičiant aibių ir porų imties.
    Naudojama pakeitus būsenų taisykles; po to – „reset-labels“ ir žymėjimas iš naujo."""
    old = _cards()
    fresh = sources.load_cards(sources.download_scryfall_cards(), wanted=set(old))
    missing = sorted(set(old) - set(fresh))
    if missing:
        raise SystemExit(f"Scryfall faile nerasta {len(missing)} kortų, pvz., {missing[:3]}")
    def count(cards, kind):
        return sum(1 for c in cards.values() for s in c["states"] if s["kind"] == kind)
    write_jsonl(CARDS, (fresh[card_id] for card_id in sorted(fresh)))
    result = {"cards": len(fresh),
              "requires": {"before": count(old, "requires"), "after": count(fresh, "requires")},
              "creates": {"before": count(old, "creates"), "after": count(fresh, "creates")},
              "cards_without_requires": {"before": sum(1 for c in old.values() if not sources.states_of(c, "requires")),
                                         "after": sum(1 for c in fresh.values() if not sources.states_of(c, "requires"))}}
    LOG.info("refresh-states: %s", result)
    return result


def relabel(first: int | None = None) -> dict:
    """Pirmąsias `first` pažymėtų porų (žymėjimo eilės tvarka) grąžina žymėti iš naujo: pašalina jų ryšius,
    kandidatus, tripletus ir atmetimus. Kitos poros ir jų tripletai lieka. Pvz., pirmosios 1060 porų buvo
    pažymėtos su „low“ samprotavimu – jose ryšių dvigubai mažiau."""
    first = first or config.RELABEL_FIRST
    links = list(read_jsonl(LINKS))
    chosen = {row["id"] for row in links[:first]}
    if not chosen:
        LOG.info("relabel: nėra ką žymėti iš naujo")
        return {"pairs": 0}
    kept = {"links": [r for r in links if r["id"] not in chosen],
            "candidates": [r for r in read_jsonl(CANDIDATES) if r["pair_id"] not in chosen],
            "triplets": [r for r in read_jsonl(TRIPLETS) if r["pair_id"] not in chosen],
            "rejected": [r for r in read_jsonl(REJECTED) if r["id"] not in chosen and r.get("pair_id") not in chosen]}
    before = {"links": len(links), "candidates": sum(1 for _ in read_jsonl(CANDIDATES)),
              "triplets": sum(1 for _ in read_jsonl(TRIPLETS)), "rejected": sum(1 for _ in read_jsonl(REJECTED))}
    for name, path in (("links", LINKS), ("candidates", CANDIDATES), ("triplets", TRIPLETS), ("rejected", REJECTED)):
        write_jsonl(path, kept[name])
    result = {"pairs": len(chosen), "pairs_with_links": sum(1 for r in links[:first] if r["links"]),
              "removed": {name: before[name] - len(kept[name]) for name in before}}
    LOG.warning("relabel: %s – šios poros bus pažymėtos pirmos", result)
    return result


def reset_labels() -> dict:
    """Išvalo LLM žymėjimus (ryšius, kandidatus, tripletus, jų atmetimus), kad poros būtų
    pažymėtos iš naujo. Poros, aibės, rankinės poros ir LLM sunaudojimas lieka."""
    removed = {"links": sum(1 for _ in read_jsonl(LINKS)), "candidates": sum(1 for _ in read_jsonl(CANDIDATES)),
               "triplets": sum(1 for _ in read_jsonl(TRIPLETS)), "rejected": sum(1 for _ in read_jsonl(REJECTED))}
    for path in (LINKS, CANDIDATES, TRIPLETS, REJECTED):
        path.unlink(missing_ok=True)
    for split in splits.SPLITS:
        (config.PROCESSED_DIR / f"{split}.jsonl").unlink(missing_ok=True)
    LOG.warning("reset-labels: pašalinta %s – poros bus žymimos iš naujo", removed)
    return removed


def _rejected_reasons(limit: int = 5) -> list[tuple[str, int]]:
    reasons = Counter()
    for row in read_jsonl(REJECTED):
        reason = str(row.get("error") or "?")
        reason = reason.split(":")[0] if reason.startswith(("groq", "cerebras")) else reason
        reasons[f"{row.get('stage')}: {reason[:80]}"] += 1
    return reasons.most_common(limit)


def report() -> str:
    """Paleidimo ataskaita (markdown) GitHub Actions santraukai; įrašo eigą į progress.jsonl."""
    from datetime import UTC, datetime

    pairs = list(read_jsonl(PAIRS))
    links = list(read_jsonl(LINKS))
    rejected = Counter(r["stage"] for r in read_jsonl(REJECTED))
    triplets = Counter(r["split"] for r in read_jsonl(TRIPLETS))
    candidates = sum(1 for _ in read_jsonl(CANDIDATES))
    processed = {s: sum(1 for _ in read_jsonl(config.PROCESSED_DIR / f"{s}.jsonl")) for s in splits.SPLITS}
    done = len(links) + rejected["label"]
    now = datetime.now(UTC)
    history = list(read_jsonl(config.PROGRESS_FILE))
    entry = {"at": now.isoformat(timespec="minutes"), "labelled": done, "triplets": sum(triplets.values())}
    append_jsonl(config.PROGRESS_FILE, entry)
    history.append(entry)

    total = len(pairs) or 1
    lines = ["## Mokymo duomenys (NI-24)", "",
             "| Rodiklis | Reikšmė |", "|---|---|",
             f"| Poros apdorotos (label) | {done} / {len(pairs)} ({100 * done / total:.0f} %) |",
             f"| – su ryšiais | {sum(1 for r in links if r['links'])} ({sum(len(r['links']) for r in links)} ryšių) |",
             f"| – atmesta | {rejected['label']} |",
             f"| Kandidatų sąrašai (mine) | {candidates} |",
             f"| Tripletai (confirm) | {sum(triplets.values())} – {dict(triplets)} (atmesta {rejected['confirm']}) |",
             f"| Eksportuota (data/processed) | {processed} |",
             f"| Mokymui reikia | ≥ {config.MIN_TRIPLETS_TO_TRAIN} mokymo tripletų |"]
    if len(history) >= 2:
        first, last = history[max(0, len(history) - 9)], history[-1]
        runs = len(history[max(0, len(history) - 9):]) - 1
        per_run = (last["labelled"] - first["labelled"]) / max(1, runs)
        remaining = len(pairs) - done
        eta = f"~{remaining / per_run:.0f} paleidimų (~{remaining / per_run / 4:.1f} d.)" if per_run > 0 else "–"
        lines.append(f"| Tempas | ~{per_run:.0f} porų per paleidimą; liko {eta} |")
    usage = read_json(llm.USAGE_FILE, {}).get(now.date().isoformat(), {})
    lines += ["", "### LLM sunaudojimas šiandien (UTC)", "", "| Teikėjas | Užklausos | Žetonai |", "|---|---|---|"]
    for provider in config.LLM_PROVIDERS:
        if provider.get("extra") and provider["name"] not in usage and not os.getenv(provider["key_env"]):
            continue   # nenaudojama papildoma paskyra
        used = usage.get(provider["name"], {"requests": 0, "tokens": 0})
        lines.append(f"| {provider['name']} | {used['requests']} / {provider['requests_per_day'] or '∞'} | "
                     f"{used['tokens']} / {provider['tokens_per_day'] or '∞'} |")
    kinds = Counter(link["kind"] for row in links for link in row["links"])
    if kinds:
        lines += ["", "### Ryšių rūšys", "", ", ".join(f"{k}: {n}" for k, n in kinds.most_common())]
    reasons = _rejected_reasons()
    if reasons:
        lines += ["", "### Dažniausios atmetimo priežastys", ""] + [f"- {r} – {n}" for r, n in reasons]
    review = read_json(DECISIONS)
    state = read_json(W / "model_state.json")
    lines += ["", "### Būsena", "",
              f"- Administratoriaus peržiūra: {'atlikta, klaidų ' + format(review['error_rate'], '.1%') if review else 'neatlikta'}",
              f"- Paskutinis modelis: {state['version'] + ' (' + str(state['train_triplets']) + ' tripletų)' if state else 'dar netreniruotas'}"]
    return "\n".join(lines) + "\n"


# --- 7. Duomenų patikra (NI-24 6–7, NFR-13) ------------------------------------------

STATE_KEYS = {"card_id", "state_id", "text"}


def _schema_problems(row: dict, manual: bool) -> list[str]:
    if manual:
        sides, required = ("requires", "creates"), {"id", "kind", "requires", "creates"}
    else:
        sides = ("anchor", "positive", "negative")
        required = {"id", "split", "kind", "sentence", "negative_source", *sides}
    problems = [f"trūksta lauko {key}" for key in sorted(required - row.keys())]
    for side in sides:
        if side in row and not (isinstance(row[side], dict) and STATE_KEYS <= row[side].keys()):
            problems.append(f"{side} be {', '.join(sorted(STATE_KEYS))}")
    if row.get("kind") not in config.INTERACTION_KINDS:
        problems.append(f"nežinoma rūšis {row.get('kind')!r}")
    if not manual:
        if not str(row.get("sentence") or "").strip():
            problems.append("tuščias sakinys")
        if row.get("negative_source") not in {"model", "random"}:
            problems.append("negative_source turi būti model arba random")
    return problems


def verify() -> dict:
    """Patikrina tikrus rezultatus: aibių taisykles, porų ribą, rankines poras ir JSONL schemą."""
    assignment = read_json(ASSIGNMENT, {})
    problems: list[str] = []
    pairs = list(read_jsonl(PAIRS))
    per_card = Counter(card for row in pairs for card in row["pair"])
    for row in pairs:
        if row["split"] != splits.pair_split(tuple(row["pair"]), assignment):
            problems.append(f"pora {row['id']}: aibė {row['split']} neatitinka kortų aibių")
    problems += [f"korta {card}: {n} porų > {config.MAX_PAIRS_PER_CARD}"
                 for card, n in per_card.items() if n > config.MAX_PAIRS_PER_CARD]

    manual = list(read_jsonl(config.PROCESSED_DIR / "test_manual.jsonl")) or list(read_jsonl(MANUAL_RESOLVED))
    manual_cards = {row[side]["card_id"] for row in manual for side in ("requires", "creates")}
    problems += [f"rankinės poros korta {card} ne testavimo aibėje"
                 for card in sorted(manual_cards) if assignment.get(card) != "test"]
    for row in manual:
        problems += [f"rankinė pora {row.get('id')}: {p}" for p in _schema_problems(row, manual=True)]

    counts = {}
    for split in splits.SPLITS:
        rows = list(read_jsonl(config.PROCESSED_DIR / f"{split}.jsonl"))
        counts[split] = len(rows)
        allowed_negatives = {"train"} if split == "train" else {"train", split}
        for row in rows:
            problems += [f"{split} {row.get('id')}: {p}" for p in _schema_problems(row, manual=False)]
            cards = tuple((row.get(side) or {}).get("card_id") for side in ("anchor", "positive"))
            if all(cards) and all(c in assignment for c in cards) and splits.pair_split(cards, assignment) != split:
                problems.append(f"{split} {row['id']}: ankerinės ir panašios būsenų kortos ne šios aibės")
            negative = (row.get("negative") or {}).get("card_id")
            if negative and assignment.get(negative) not in allowed_negatives:
                problems.append(f"{split} {row['id']}: neigiamas pavyzdys iš aibės {assignment.get(negative)}")
            if split == "train" and {(row.get(s) or {}).get("card_id") for s in ("anchor", "positive")} & manual_cards:
                problems.append(f"train {row['id']}: rankinės poros korta mokymo rinkinyje")

    review = read_json(DECISIONS)
    reviewed = bool(review) and review["reviewed"] >= min(config.REVIEW_SAMPLE, counts.get("train", 0)) \
        and review["error_rate"] <= config.REVIEW_MAX_ERROR_RATE
    for problem in problems[:50]:
        LOG.warning(problem)
    if len(problems) > 50:
        LOG.warning("… ir dar %d problemų", len(problems) - 50)
    LOG.info("verify: %d problemų; poros %d, tripletai %s, rankinių porų %d, administratoriaus peržiūra: %s",
             len(problems), len(pairs), counts, len(manual), "yra" if review else "nėra")
    return {"problems": len(problems), "pairs": len(pairs), "triplets": counts, "manual_pairs": len(manual),
            "administrator_reviewed": reviewed}

import logging
import sys
import urllib.error
import urllib.request
from itertools import combinations
from pathlib import Path

from . import config

sys.path.insert(0, str(config.ML_DIR.parent / "backend"))
from app.domain.state_split import BODY_ABILITY, CREATES, REQUIRES, is_mana_only, split_card  # noqa: E402

LOG = logging.getLogger(__name__)
HEADERS = {"User-Agent": "UrzasWorkshop/1.0 (NI-24 training data)", "Accept": "application/json"}


def is_mana_requirement(text: str) -> bool:
    """Atpažįsta serializuotą manos reikalavimą ir senesniuose rinkiniuose be būsenos požymių."""
    prefix = "Requires: "
    if not text.startswith(prefix):
        return False
    requirement = text.removeprefix(prefix)
    if requirement.startswith("casting "):
        _, _, requirement = requirement.partition(" spell with mana cost ")
    return is_mana_only(requirement)


def download_once(url: str, target: Path, attempts: int = 5) -> Path:
    """Atsisiunčia failą vieną kartą; nutrūkus tęsia nuo ten, kur sustojo (HTTP Range)."""
    if target.exists():
        LOG.info("%s jau atsisiųstas, nesiunčiama iš naujo", target.name)
        return target
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(target.suffix + ".part")
    for attempt in range(1, attempts + 1):
        offset = partial.stat().st_size if partial.exists() else 0
        headers = {**HEADERS, **({"Range": f"bytes={offset}-"} if offset else {})}
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as response:
                resumed = offset and response.status == 206
                with partial.open("ab" if resumed else "wb") as file:
                    while block := response.read(1 << 20):
                        file.write(block)
            partial.replace(target)
            return target
        except (OSError, urllib.error.URLError) as error:
            LOG.warning("Atsisiuntimas nutrūko (%s), bandymas %d/%d", error, attempt, attempts)
    raise RuntimeError(f"Nepavyko atsisiųsti {url}")


def download_spellbook() -> Path:
    return download_once(config.SPELLBOOK_URL, config.RAW_DIR / "spellbook_variants.json")


def download_scryfall_cards() -> Path:
    """„Oracle Cards“ failas per backend „Scryfall“ klientą, kaip NI-23 kortų atnaujinimo užduotyje:
    dabartinis jsonl_download_uri (JSONL, gali būti gzip) arba ankstesnis download_uri (JSON masyvas)."""
    for existing in (config.RAW_DIR / "scryfall_oracle_cards.jsonl", config.RAW_DIR / "scryfall_oracle_cards.json"):
        if existing.exists():
            return existing
    from app.data import scryfall
    with scryfall.bulk_client() as client:
        descriptor = scryfall.oracle_cards_descriptor(client)
        jsonl_url = descriptor.get("jsonl_download_uri")
        target = config.RAW_DIR / ("scryfall_oracle_cards.jsonl" if jsonl_url else "scryfall_oracle_cards.json")
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(target.suffix + ".part")
        with partial.open("wb") as file:
            scryfall.download_to(client, jsonl_url or descriptor["download_uri"], file)
    partial.replace(target)
    return target


def _feature_names(variant: dict) -> list[str]:
    names = []
    for produced in variant.get("produces") or []:
        feature = produced.get("feature", produced) if isinstance(produced, dict) else {}
        names.append(str(feature.get("name") or ""))
    return names


def _card_ids(variant: dict) -> list[tuple[str, str]]:
    cards = []
    for used in variant.get("uses") or []:
        card = used.get("card", used) if isinstance(used, dict) else {}
        oracle_id = card.get("oracleId") or card.get("oracle_id")
        if oracle_id:
            cards.append((str(oracle_id), str(card.get("name") or "")))
    return cards


def infinite_combos(variants: list[dict]) -> list[dict]:
    combos = []
    for variant in variants:
        if variant.get("status", "OK") not in {"OK", "E"}:
            continue
        if not any(name.lower().startswith("infinite") for name in _feature_names(variant)):
            continue
        cards = dict(_card_ids(variant))
        if len(cards) >= 2:
            combos.append({"id": str(variant.get("id")), "cards": sorted(cards), "names": cards})
    return combos


def load_combos(path: Path) -> list[dict]:
    """Spellbook failas yra keli GB, todėl variantai skaitomi srautu (ijson)."""
    import ijson

    with path.open("rb") as file:
        first = file.read(64).lstrip()
        file.seek(0)
        prefix = "item" if first.startswith(b"[") else "variants.item"
        return infinite_combos(ijson.items(file, prefix, use_float=True))


NOTE_CHARS = 900  # kombinacijos žingsnių ilgis LLM užklausoje (~200 žetonų)


def _one_line(text: object, limit: int = NOTE_CHARS) -> str:
    line = " / ".join(part.strip() for part in str(text or "").splitlines() if part.strip())
    return line if len(line) <= limit else line[:limit - 1].rstrip() + "…"


def combo_note(variant: dict) -> dict:
    """Kaip kombinacija veikia (Commander Spellbook): ką sukuria, prielaidos ir žingsniai."""
    return {"id": str(variant.get("id")), "produces": [n for n in _feature_names(variant) if n],
            "prerequisites": _one_line(variant.get("notablePrerequisites"), 300),
            "steps": _one_line(variant.get("description"))}


def combo_notes(path: Path, wanted: set[str]) -> dict[str, dict]:
    """Nurodytų kombinacijų aprašymai, skaitant Spellbook failą srautu (ijson)."""
    import ijson

    notes = {}
    with path.open("rb") as file:
        first = file.read(64).lstrip()
        file.seek(0)
        prefix = "item" if first.startswith(b"[") else "variants.item"
        for variant in ijson.items(file, prefix, use_float=True):
            if str(variant.get("id")) in wanted:
                notes[str(variant["id"])] = combo_note(variant)
                if len(notes) == len(wanted):
                    break
    return notes


def combo_pairs(combos: list[dict]) -> dict[tuple[str, str], list[str]]:
    pairs: dict[tuple[str, str], list[str]] = {}
    for combo in combos:
        for pair in combinations(combo["cards"], 2):
            pairs.setdefault(tuple(sorted(pair)), []).append(combo["id"])
    return pairs


def card_record(card: dict) -> dict:
    oracle_id = card.get("oracle_id") or (card.get("card_faces") or [{}])[0].get("oracle_id")
    states = []
    for state in split_card(card):
        # Visos būsenos, kaip ir serveryje (FR-33): ir išleidimo kaina („casting … with mana cost …“),
        # nes pakartotinio išleidimo kombinacijose (Dockside + Sabertooth, Peregrine Drake + Deadeye)
        # sugeneruota mana ją padengia; ir aktyvuojamų gebėjimų kainos ({T}, {2}{U}).
        casting = state.kind == REQUIRES and state.mana_only and state.ability == BODY_ABILITY
        states.append({
            "id": f"{oracle_id}:{state.key}", "kind": state.kind, "text": state.text,
            "ability_text": state.ability_text, "self_satisfied": state.self_satisfied,
            **({"casting_cost": True} if casting else {}),
        })
    return {"id": oracle_id, "name": card.get("name", ""), "type_line": card.get("type_line", ""),
            "states": states}


def functional_key(record: dict) -> tuple:
    """Funkciniai dublikatai – tas pats tekstas, kita kaina: išleidimo kaina į raktą neįeina."""
    return (record["type_line"].split("—")[0].strip(),
            tuple(sorted(state["text"] for state in record["states"] if not state.get("casting_cost"))))


def load_cards(path: Path, wanted: set[str] | None = None) -> dict[str, dict]:
    """Pagrindinio žaidimo kortos (tas pats filtras ir skaitymas kaip NI-23), srautu."""
    from app.tasks.catalog_update import dump_records, is_game_card

    cards = {}
    with path.open("rb") as file:
        for card in dump_records(file, jsonl=path.suffix == ".jsonl"):
            if not is_game_card(card):
                continue
            record = card_record(card)
            if record["id"] and (wanted is None or record["id"] in wanted):
                cards[record["id"]] = record
    return cards


def states_of(record: dict, kind: str) -> list[dict]:
    return [state for state in record["states"] if state["kind"] == kind]


__all__ = ["CREATES", "REQUIRES", "card_record", "combo_note", "combo_notes", "combo_pairs", "download_scryfall_cards",
           "download_spellbook", "functional_key", "infinite_combos", "load_cards", "load_combos",
           "states_of"]

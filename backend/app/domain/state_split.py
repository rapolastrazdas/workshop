import re
from dataclasses import dataclass

REQUIRES = "requires"
CREATES = "creates"
BODY_ABILITY = 0

KEYWORDS = (
    "absorb", "affinity", "afflict", "annihilator", "bestow", "blitz", "bushido", "buyback",
    "cascade", "changeling", "companion", "convoke", "crew", "cycling", "dash", "deathtouch",
    "defender", "delve", "devoid", "disturb", "double strike", "dredge", "echo", "embalm",
    "emerge", "enchant", "entwine", "equip", "escape", "eternalize", "evoke", "evolve",
    "exalted", "exploit", "extort", "fabricate", "fear", "first strike", "flanking", "flash",
    "flashback", "flying", "foretell", "fortify", "haste", "hexproof", "horsemanship",
    "improvise", "indestructible", "infect", "intimidate", "kicker", "landwalk", "lifelink",
    "living weapon", "madness", "menace", "mentor", "miracle", "modular", "morph", "multikicker",
    "mutate", "myriad", "ninjutsu", "offspring", "outlast", "overload", "partner", "persist",
    "phasing", "plot", "protection", "prowess", "prototype", "reach", "rebound", "reconfigure",
    "renown", "riot", "scavenge", "shadow", "shroud", "skulk", "soulbond", "spectacle",
    "split second", "storm", "sunburst", "surveil", "suspend", "toxic", "training", "trample",
    "transmute", "undying", "unearth", "vanishing", "vigilance", "ward", "wither",
)
_KEYWORD = re.compile(
    r"^(?P<word>" + "|".join(re.escape(word) for word in sorted(KEYWORDS, key=len, reverse=True))
    + r"|\w+walk)(?P<tail>.*)$",
    re.IGNORECASE,
)
_KEYWORD_TAIL = re.compile(r"^(?:|\s*[—{\dX].*|\s+(?:from|with|of)\b.*)$")
_FREE_TAIL_KEYWORDS = {"enchant", "equip", "partner", "protection", "companion"}
_REMINDER = re.compile(r"\s*\([^()]*\)")
_ABILITY_WORD = re.compile(r"^(?!Choose\b)[A-Z][\w'’ -]{1,30} — (?=\S)")
_SELF_REFERENCE = re.compile(
    r"\bthis (?:creature|artifact|enchantment|land|planeswalker|permanent|spell|vehicle|"
    r"equipment|aura|battle|saga|class|case|room)\b",
    re.IGNORECASE,
)
_TRIGGER = re.compile(r"^(?:when|whenever|at)\b", re.IGNORECASE)
_CONDITION = re.compile(r"^as long as\b", re.IGNORECASE)
_ADDITIONAL_COST = re.compile(r"^as an additional cost to cast this card,\s*(.+)$", re.IGNORECASE)
_MANA_SYMBOLS = re.compile(r"^(?:\{[^}]+\})+$")
_SIMPLE_LAND_MANA = re.compile(
    r"^\{T\}: Add (?:\{[WUBRGC]\}|one mana of any (?:color|type)\b[^.]*)\.$"
)
_SELF_COST = re.compile(r"^(?:\{[TQ]\}|[+−-]?(?:\d+|X)|.*\bthis card\b.*)$", re.IGNORECASE)


@dataclass(frozen=True)
class CardState:

    face: int | None
    ability: int
    kind: str
    text: str
    ability_text: str
    mana_only: bool = False
    self_satisfied: bool = False

    @property
    def key(self) -> str:
        face = "" if self.face is None else self.face
        return f"{face}:{self.ability}:{self.kind[0]}"


def mana_value(mana_cost: str) -> float:
    total = 0.0
    for symbol in re.findall(r"\{([^}]+)\}", mana_cost or ""):
        parts = symbol.split("/")
        if parts[0].isdigit():
            total += int(parts[0])
        elif parts[0] not in {"X", "Y", "Z"}:
            total += 1
    return total


def prepare_text(text: str, name: str) -> str:
    text = _REMINDER.sub("", text or "")
    names = {name}
    if ", " in name:
        names.add(name.split(", ")[0])
    for alias in sorted(filter(None, names), key=len, reverse=True):
        text = re.sub(rf"(?<!\w){re.escape(alias)}(?!\w)", "this card", text)
    return _SELF_REFERENCE.sub("this card", text)


def split_abilities(text: str) -> list[str]:
    raw_lines = [line.strip() for line in (text or "").split("\n")]
    abilities: list[list[str]] = []
    for line in raw_lines:
        if not line:
            continue
        if line.startswith("•") and abilities:
            abilities[-1].append(line)
        else:
            abilities.append([line])
    return [" ".join(lines) for lines in abilities]


def _is_keyword(part: str) -> bool:
    match = _KEYWORD.match(part)
    if not match:
        return False
    tail = match["tail"]
    if tail and tail[0] not in " —{":
        return False
    return match["word"].lower() in _FREE_TAIL_KEYWORDS or bool(_KEYWORD_TAIL.match(tail))


def is_keyword_line(line: str) -> bool:
    parts = [part.strip() for part in re.split(r"[,;]\s*", line) if part.strip()]
    return bool(parts) and all(_is_keyword(part) for part in parts)


def _sentence(text: str) -> str:
    return text.strip().rstrip(".").strip()


def _is_mana_only(requirement: str) -> bool:
    parts = [part.strip() for part in requirement.split(",")]
    return all(_MANA_SYMBOLS.match(part) and part not in {"{T}", "{Q}"} for part in parts)


def _cost_self_satisfied(cost: str) -> bool:
    parts = [part.strip() for part in cost.split(",") if part.strip()]
    if not parts:
        return False
    if any(not (_MANA_SYMBOLS.match(part) or _SELF_COST.match(part)) for part in parts):
        return False
    return any(_SELF_COST.match(part) for part in parts)


def _condition_self_satisfied(condition: str) -> bool:
    lowered = condition.lower()
    return "this card" in lowered and "another" not in lowered and " or " not in lowered


def _split_activated(text: str) -> tuple[str, str] | None:
    head, colon, effect = text.partition(":")
    if not colon or not effect.strip() or "." in head or len(head) > 120:
        return None
    if _TRIGGER.match(head) or _CONDITION.match(head) or '"' in head:
        return None
    return head.strip(), effect.strip()


def _split_conditional(text: str) -> tuple[str, str] | None:
    condition, comma, effect = text.partition(", ")
    if not comma:
        return None
    if effect.lower().startswith("if "):
        extra, comma, rest = effect.partition(", ")
        if comma:
            condition, effect = f"{condition}, {extra}", rest
    return condition.strip(), effect.strip()


def ability_states(prepared: str, original: str, face: int | None, ability: int,
                   is_land: bool) -> list[CardState]:
    text = _ABILITY_WORD.sub("", prepared).strip()
    if not text:
        return []
    if is_land and _SIMPLE_LAND_MANA.match(text):
        return []

    def state(kind: str, body: str, **flags) -> CardState:
        prefix = "Requires: " if kind == REQUIRES else "Creates: "
        return CardState(face, ability, kind, prefix + _sentence(body), original, **flags)

    additional = _ADDITIONAL_COST.match(text)
    if additional:
        cost = _sentence(additional.group(1))
        return [state(REQUIRES, cost, self_satisfied=_cost_self_satisfied(cost))]

    activated = _split_activated(text)
    if activated:
        cost, effect = activated
        return [
            state(REQUIRES, cost, mana_only=_is_mana_only(cost), self_satisfied=_cost_self_satisfied(cost)),
            state(CREATES, effect),
        ]

    if _TRIGGER.match(text) or _CONDITION.match(text):
        conditional = _split_conditional(text)
        if conditional:
            condition, effect = conditional
            return [
                state(REQUIRES, condition, self_satisfied=_condition_self_satisfied(condition)),
                state(CREATES, effect),
            ]
    return [state(CREATES, text)]


def body_states(face_data: dict, face: int | None, keywords: list[str],
                card_mana_value: float | None) -> list[CardState]:
    type_line = face_data.get("type_line") or ""
    mana_cost = face_data.get("mana_cost") or ""
    value = card_mana_value if card_mana_value is not None else mana_value(mana_cost)
    parts = [type_line]
    if face_data.get("power") is not None and face_data.get("toughness") is not None:
        parts.append(f"power {face_data['power']}, toughness {face_data['toughness']}")
    if face_data.get("loyalty") is not None:
        parts.append(f"loyalty {face_data['loyalty']}")
    if face_data.get("defense") is not None:
        parts.append(f"defense {face_data['defense']}")
    parts.append(f"mana value {value:g}")
    if keywords:
        parts.append("keywords: " + ", ".join(keywords))
    original = " ".join(keywords)
    states = [CardState(face, BODY_ABILITY, CREATES, "Creates: " + ", ".join(parts), original)]
    if mana_cost:
        types = type_line.split("—")[0].strip().lower() or "card"
        states.insert(0, CardState(
            face, BODY_ABILITY, REQUIRES, f"Requires: casting a {types} spell with mana cost {mana_cost}",
            original, mana_only=True,
        ))
    return states


def split_face(face_data: dict, face: int | None, card_mana_value: float | None = None) -> list[CardState]:
    name = face_data.get("name") or ""
    is_land = "Land" in (face_data.get("type_line") or "")
    keywords: list[str] = []
    states: list[CardState] = []
    ability = BODY_ABILITY
    for original in split_abilities(face_data.get("oracle_text") or ""):
        prepared = prepare_text(original, name).strip()
        if not prepared:
            continue
        if is_keyword_line(prepared):
            keywords.extend(part.strip() for part in re.split(r"[,;]\s*", prepared) if part.strip())
            continue
        ability += 1
        states.extend(ability_states(prepared, original, face, ability, is_land))
    return body_states(face_data, face, keywords, card_mana_value) + states


def split_card(card: dict) -> list[CardState]:
    faces = card.get("card_faces") or []
    if faces:
        states = []
        for number, face in enumerate(faces):
            data = {**face, "name": face.get("name") or card.get("name", "")}
            data.setdefault("type_line", card.get("type_line"))
            states.extend(split_face(data, number))
        return states
    return split_face(card, None, card.get("cmc"))

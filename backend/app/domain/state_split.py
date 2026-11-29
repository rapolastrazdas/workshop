import re
from dataclasses import dataclass

REQUIRES = "requires"
CREATES = "creates"
BODY_ABILITY = 0

KEYWORDS = (
    "absorb", "affinity", "afflict", "afterlife", "basic landcycling", "encore", "annihilator", "bestow", "blitz", "bushido", "buyback",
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
    + r"|\w+walk|\w+cycling)(?P<tail>.*)$",
    re.IGNORECASE,
)
_KEYWORD_TAIL = re.compile(r"^(?:|\s*[—{\dX].*|\s+(?:from|with|of|for)\b.*)$")
_FREE_TAIL_KEYWORDS = {"enchant", "equip", "partner", "protection", "companion"}
# Raktažodžiai, kurie iš tikrųjų yra gebėjimai su kaina ar sąlyga ir efektu. Jie skaidomi kaip
# atskiri gebėjimai pagal raktažodžio taisyklę (priminimo tekstą), o ne dedami į kortos kūną.
# Vietos: {cost} – kaina, {n} – skaičius, {type} – tipas (pvz., Swampcycling), {rest} – likęs tekstas.
_TRIGGER_KEYWORD, _COST_KEYWORD = "trigger", "cost"
_GRAVEYARD_CAST = "this card is in your graveyard, {cost}"
KEYWORD_ABILITIES = {
    "persist": (_TRIGGER_KEYWORD, "When this card dies, if it had no -1/-1 counters on it",
                "return it to the battlefield under its owner's control with a -1/-1 counter on it"),
    "undying": (_TRIGGER_KEYWORD, "When this card dies, if it had no +1/+1 counters on it",
                "return it to the battlefield under its owner's control with a +1/+1 counter on it"),
    "afterlife": (_TRIGGER_KEYWORD, "When this card dies",
                  "create {n} 1/1 white and black Spirit creature tokens with flying"),
    "modular": (_TRIGGER_KEYWORD, "When this card dies",
                "put each +1/+1 counter on it on target artifact creature"),
    "fabricate": (_TRIGGER_KEYWORD, "When this card enters",
                  "put {n} +1/+1 counters on it or create {n} 1/1 colorless Servo artifact creature tokens"),
    "exploit": (_TRIGGER_KEYWORD, "When this card enters", "you may sacrifice a creature"),
    "living weapon": (_TRIGGER_KEYWORD, "When this card enters",
                      "create a 0/0 black Phyrexian Germ creature token, then attach this card to it"),
    "evolve": (_TRIGGER_KEYWORD, "Whenever a creature you control with greater power or toughness enters",
               "put a +1/+1 counter on this card"),
    "prowess": (_TRIGGER_KEYWORD, "Whenever you cast a noncreature spell",
                "this card gets +1/+1 until end of turn"),
    "exalted": (_TRIGGER_KEYWORD, "Whenever a creature you control attacks alone",
                "that creature gets +1/+1 until end of turn"),
    "annihilator": (_TRIGGER_KEYWORD, "Whenever this card attacks", "defending player sacrifices {n} permanents"),
    "extort": (_TRIGGER_KEYWORD, "Whenever you cast a spell, you may pay {W/B}",
               "each opponent loses 1 life and you gain that much life"),
    "ward": (_TRIGGER_KEYWORD,
             "Whenever this card becomes the target of a spell or ability an opponent controls",
             "counter it unless that player pays {cost}"),
    "cascade": (_TRIGGER_KEYWORD, "When you cast this card",
                "exile cards from the top of your library until you exile a nonland card with lesser "
                "mana value, then you may cast it without paying its mana cost"),
    "storm": (_TRIGGER_KEYWORD, "When you cast this card", "copy it for each spell cast before it this turn"),
    "dredge": (_TRIGGER_KEYWORD, "If you would draw a card while this card is in your graveyard",
               "mill {n} cards and return this card to your hand instead"),
    "echo": (_TRIGGER_KEYWORD, "At the beginning of your upkeep, if this card came under your control "
             "since your last upkeep", "sacrifice it unless you pay {cost}"),
    "cycling": (_COST_KEYWORD, "{cost}, Discard this card", "Draw a card"),
    "typecycling": (_COST_KEYWORD, "{cost}, Discard this card",
                    "Search your library for a {type} card, reveal it, put it into your hand"),
    "transmute": (_COST_KEYWORD, "{cost}, Discard this card",
                  "Search your library for a card with the same mana value as this card, put it into your hand"),
    "madness": (_COST_KEYWORD, "Discard this card", "cast this card for {cost}"),
    "flashback": (_COST_KEYWORD, _GRAVEYARD_CAST, "cast this card from your graveyard, then exile it"),
    "escape": (_COST_KEYWORD, _GRAVEYARD_CAST, "cast this card from your graveyard"),
    "disturb": (_COST_KEYWORD, _GRAVEYARD_CAST, "cast this card transformed from your graveyard"),
    "unearth": (_COST_KEYWORD, _GRAVEYARD_CAST,
                "return this card to the battlefield with haste, exile it at the beginning of the next end step"),
    "embalm": (_COST_KEYWORD, _GRAVEYARD_CAST + ", Exile this card", "create a token that's a copy of this card"),
    "eternalize": (_COST_KEYWORD, _GRAVEYARD_CAST + ", Exile this card",
                   "create a token that's a copy of this card, except it's a 4/4 black Zombie"),
    "encore": (_COST_KEYWORD, _GRAVEYARD_CAST + ", Exile this card",
               "for each opponent, create a token copy of this card that attacks that opponent this turn"),
    "scavenge": (_COST_KEYWORD, _GRAVEYARD_CAST + ", Exile this card",
                 "put +1/+1 counters equal to this card's power on target creature"),
    "evoke": (_COST_KEYWORD, "{cost}", "this card enters the battlefield and is sacrificed"),
    "kicker": (_COST_KEYWORD, "{cost} paid as kicker", "this spell is kicked"),
    "multikicker": (_COST_KEYWORD, "{cost} paid any number of times as kicker",
                    "this spell is kicked once for each time"),
    "buyback": (_COST_KEYWORD, "{cost} paid as buyback", "put this card into your hand as it resolves"),
    "entwine": (_COST_KEYWORD, "{cost} paid as entwine", "choose all modes of this spell"),
    "offspring": (_COST_KEYWORD, "{cost} paid as offspring",
                  "When this card enters, create a 1/1 token copy of it"),
    "equip": (_COST_KEYWORD, "{cost}", "attach this card to target creature you control"),
    "reconfigure": (_COST_KEYWORD, "{cost}", "attach this card to target creature you control or unattach it"),
    "bestow": (_COST_KEYWORD, "{cost}", "this card enters attached to target creature as an Aura"),
    "overload": (_COST_KEYWORD, "{cost}", "this spell affects each object instead of one target"),
    "dash": (_COST_KEYWORD, "{cost}",
             "this card gains haste and returns to its owner's hand at the beginning of the next end step"),
    "blitz": (_COST_KEYWORD, "{cost}",
              "this card gains haste and \"When this creature dies, draw a card\" and is sacrificed at the "
              "beginning of the next end step"),
    "ninjutsu": (_COST_KEYWORD, "{cost}, Return an unblocked attacking creature you control to its owner's hand",
                 "put this card onto the battlefield tapped and attacking"),
    "mutate": (_COST_KEYWORD, "{cost}, target non-Human creature you own",
               "this card merges with that creature"),
    "crew": (_COST_KEYWORD, "Tap any number of untapped creatures you control with total power {n} or more",
             "this card becomes an artifact creature until end of turn"),
    "outlast": (_COST_KEYWORD, "{cost}, {T}", "put a +1/+1 counter on this card"),
    "suspend": (_COST_KEYWORD, "{cost}, Exile this card from your hand with {n} time counters on it",
                "cast it without paying its mana cost when the last time counter is removed"),
    "foretell": (_COST_KEYWORD, "{2}, Exile this card from your hand face down",
                 "cast it on a later turn for {cost}"),
    "plot": (_COST_KEYWORD, "{cost}, Exile this card from your hand",
             "cast it without paying its mana cost on a later turn"),
    "spectacle": (_COST_KEYWORD, "an opponent lost life this turn, {cost}", "cast this card for {cost}"),
    "miracle": (_COST_KEYWORD, "this card is the first card you drew this turn, {cost}",
                "cast this card for {cost}"),
    "emerge": (_COST_KEYWORD, "Sacrifice a creature, {cost}",
               "cast this spell, reducing its cost by the sacrificed creature's mana value"),
    "convoke": (_COST_KEYWORD, "Tap untapped creatures you control",
                "each tapped creature pays for {1} or one mana of its color of this spell"),
    "improvise": (_COST_KEYWORD, "Tap untapped artifacts you control",
                  "each tapped artifact pays for {1} of this spell"),
    "delve": (_COST_KEYWORD, "Exile cards from your graveyard", "each exiled card pays for {1} of this spell"),
    "affinity": (_COST_KEYWORD, "{rest} you control", "this spell costs {1} less to cast for each of them"),
}
_DASH_KEYWORD = re.compile(r"^(?P<word>[A-Za-z][a-z ]*?)(?: \d+)?—(?P<tail>.+)$")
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


def keyword_ability(part: str) -> tuple[str, str, str] | None:
    """Raktažodis su kaina ar sąlyga -> (tipas, reikalaujama, kuriama); paprastas raktažodis -> None."""
    match = _KEYWORD.match(part)
    if not match:
        return None
    word, tail = match["word"].lower(), match["tail"].strip()
    kind_type = ""
    if word.endswith("cycling") and word != "cycling":
        kind_type, word = word.removesuffix("cycling").strip(), "typecycling"
    template = KEYWORD_ABILITIES.get(word)
    if not template:
        return None
    number = re.search(r"\d+", tail)
    cost = tail.split("—", 1)[1] if "—" in tail else tail
    if word == "suspend" or (number and "{" not in cost and "—" not in tail):
        cost = tail.split("—", 1)[1] if "—" in tail else ""
    if word in {"ward", "echo"}:
        cost = re.sub(r"(?i)^pay\s+", "", cost)  # „Ward—Pay 3 life“ -> „pays 3 life“
    values = {"{cost}": _sentence(cost), "{n}": number.group() if number else "1",
              "{type}": kind_type, "{rest}": tail.removeprefix("for ").strip()}

    def fill(text: str) -> str:
        for key, value in values.items():
            text = text.replace(key, value)
        return re.sub(r"^,\s*|,\s*(?=,|$)", "", text).strip()

    return template[0], fill(template[1]), fill(template[2])


def keyword_line_parts(line: str) -> list[str] | None:
    """Raktažodžių eilutės dalys; „Escape—{3}{B}{B}, Exile …“ – viena dalis su kableliais."""
    dashed = _DASH_KEYWORD.match(line)
    if dashed and dashed["word"].lower() in KEYWORD_ABILITIES:
        return [line]
    parts = [part.strip() for part in re.split(r"[,;]\s*", line) if part.strip()]
    if parts and all(_is_keyword(part) for part in parts):
        return parts
    return None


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


def keyword_states(part: str, face: int | None, ability: int) -> list[CardState]:
    kind, requirement, effect = keyword_ability(part)
    if kind == _COST_KEYWORD:
        flags = {"mana_only": _is_mana_only(requirement),
                 "self_satisfied": _cost_self_satisfied(requirement)}
    else:
        flags = {"self_satisfied": _condition_self_satisfied(requirement)}
    return [
        CardState(face, ability, REQUIRES, "Requires: " + _sentence(requirement), part, **flags),
        CardState(face, ability, CREATES, "Creates: " + _sentence(effect), part),
    ]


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
        parts = keyword_line_parts(prepared)
        if parts:
            for part in parts:
                # Visi raktažodžiai – kortos kūne („Whenever you cycle …“ turi rasti kortas su
                # „Cycling“), o gebėjimai su kaina ar sąlyga dar ir skaidomi atskirai.
                keywords.append(part.split(", ")[0])
                if keyword_ability(part):
                    ability += 1
                    states.extend(keyword_states(part, face, ability))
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

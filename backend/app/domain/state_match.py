"""Aiškiai nesuderinamų būsenų atmetimas po vektorių palyginimo."""

import re

from .mana_match import can_contribute_mana, mana_cost

_CAST_TRIGGER = re.compile(r"^(?:(?:whenever|when|if) )?(?:(?:you|a player|an opponent) )?casts?\b( or cop(?:y|ies)\b)?",
                           re.IGNORECASE)
_SPELL_ACTION = re.compile(r"\b(?:(can't|can’t|cannot|never)\s+)?(casts?|cop(?:y|ies))\b", re.IGNORECASE)
_SPELL_NOUN = re.compile(r"\b(?:spells?|cards?)\b")
_SPELL_TYPE = re.compile(r"\b(?:non)?(?:artifact|battle|creature|enchantment|instant|planeswalker|sorcery)\b")
_SPELL_CATEGORIES = ({"instant"}, {"sorcery"}, {"artifact", "battle", "creature", "enchantment", "planeswalker"})
_RESTRICTED_CAST = re.compile(
    r"\bspend (?:this mana|it)\b|\bthis mana (?:can|may) (?:only be|be only) spent\b|"
    r"\bcasts?\b[^.\n;]*\bonly (?:any time|as though|during|on)\b",
    re.IGNORECASE,
)
_CREATURE_DEATH = re.compile(r"\bcreatures?\b[^.,;]*\bdies?\b", re.IGNORECASE)
_NONCREATURE_SACRIFICE = re.compile(
    r"(?:you )?sacrifice (?:a|an|one|two|three|\d+) (?:treasures?|clues?|foods?|blood|maps?|powerstones?|gold|junks?)"
    r"(?: tokens?)?[.!]?",
    re.IGNORECASE,
)


def spell_type_options(description: str) -> list[set[str]]:
    noun = _SPELL_NOUN.search(description)
    if not noun:
        return [set()]
    return [set(_SPELL_TYPE.findall(option)) for option in description[:noun.start()].split(" or ")]


def compatible_spell_types(left: set[str], right: set[str]) -> bool:
    types = left | right
    positive = {kind for kind in types if not kind.startswith("non")}
    if any("non" + kind in types for kind in positive):
        return False
    return sum(bool(positive & category) for category in _SPELL_CATEGORIES) <= 1


def casts_required_spell(action: str, requirement: str, can_copy: bool) -> bool:
    wanted = spell_type_options(requirement.casefold())
    for clause in re.split(r"[.\n;]", action.casefold()):
        if _RESTRICTED_CAST.search(clause):
            continue
        for spell_action in _SPELL_ACTION.finditer(clause):
            if spell_action[1] or (spell_action[2].startswith("cop") and not can_copy):
                continue
            produced = spell_type_options(clause[spell_action.end():])
            if any(compatible_spell_types(given, required) for given in produced for required in wanted):
                return True
    return False


def enables_requirement(effect: str, requirement: str, mana_only: bool) -> bool:
    """Vektoriaus atitiktis negali pakeisti reikalingo veiksmo ar manos rūšies."""
    if mana_only:
        cost = mana_cost(requirement)
        return cost is not None and can_contribute_mana(effect, cost)

    trigger = requirement.removeprefix("Requires: ").strip()
    action = effect.removeprefix("Creates: ").strip()
    casting = _CAST_TRIGGER.match(trigger)
    if casting:
        return casts_required_spell(action, trigger[casting.end():], bool(casting[1]))
    if _CREATURE_DEATH.search(trigger) and _NONCREATURE_SACRIFICE.fullmatch(action):
        return False
    return True

"""Aiškiai nesuderinamų būsenų atmetimas po vektorių palyginimo."""

import re

from .mana_match import can_contribute_mana, mana_cost

_CAST_TRIGGER = re.compile(r"^(?:(?:whenever|when|if) )?(?:(?:you|a player|an opponent) )?casts?\b( or cop(?:y|ies)\b)?",
                           re.IGNORECASE)
_CAST_ACTION = re.compile(r"\bcasts?\b", re.IGNORECASE)
_COPY_ACTION = re.compile(r"\bcop(?:y|ies)\b", re.IGNORECASE)
_MANA_SPENDING = re.compile(r"\bspend (?:this mana|it)\b[^.\n;]*", re.IGNORECASE)
_CREATURE_DEATH = re.compile(r"\bcreatures?\b[^.,;]*\bdies?\b", re.IGNORECASE)
_NONCREATURE_SACRIFICE = re.compile(
    r"(?:you )?sacrifice (?:a|an|one|two|three|\d+) (?:treasures?|clues?|foods?|blood|maps?|powerstones?|gold|junks?)"
    r"(?: tokens?)?[.!]?",
    re.IGNORECASE,
)


def enables_requirement(effect: str, requirement: str, mana_only: bool) -> bool:
    """Vektoriaus atitiktis negali pakeisti reikalingo veiksmo ar manos rūšies."""
    if mana_only:
        cost = mana_cost(requirement)
        return cost is not None and can_contribute_mana(effect, cost)

    trigger = requirement.removeprefix("Requires: ").strip()
    action = effect.removeprefix("Creates: ").strip()
    casting = _CAST_TRIGGER.match(trigger)
    if casting:
        action = _MANA_SPENDING.sub("", action)
        return bool(_CAST_ACTION.search(action) or (casting[1] and _COPY_ACTION.search(action)))
    if _CREATURE_DEATH.search(trigger) and _NONCREATURE_SACRIFICE.fullmatch(action):
        return False
    return True

"""Manos šaltinio ir kainos suderinamumas kortų rekomendacijose."""

import re
from dataclasses import dataclass

from .card_catalog import MANA_COLORS

# Kuriama būsena gamina maną: „Add {G}“, „Add {C}{C}“, „Add one mana of any color“, „Add X mana …“.
_MANA_PRODUCTION = re.compile(
    r"\badd\s+(?:\{[^}]+\}|(?:one|two|three|four|five|x|that much|an amount of)\b[^.]*\bmana\b)",
    re.IGNORECASE,
)

_MANA_TYPES = frozenset((*MANA_COLORS, "C"))
_SYMBOL = re.compile(r"\{([^{}]+)\}")
_ACTIVATION_COST = re.compile(r"(?:\{[^{}]+\}|[,\s])+")
_CASTING_COST = re.compile(r"casting (?:an? )?(.+?) spell with mana cost (.+)", re.IGNORECASE)
_OUTPUT_SYMBOLS = re.compile(r"\badd\s+(\{[WUBRGC]\}(?:[\s,]*(?:(?:and|or)\s+)?\{[WUBRGC]\})*)",
                             re.IGNORECASE)
_ANY_COLOR = re.compile(r"\badd\b[^.\n;]*\bmana\s+(?:of any(?: one)? color|in any combination of colors)\b",
                        re.IGNORECASE)
_ANY_TYPE = re.compile(r"\badd\b[^.\n;]*\bmana\s+of any(?: one)? type\b", re.IGNORECASE)
_RESTRICTED = re.compile(r"\bspend (?:this mana|it) only\b|\bthis mana (?:can|may) (?:only be|be only) spent\b",
                         re.IGNORECASE)
_ALLOWED_SPELLS = re.compile(r"\bspend this mana only to cast ([a-z -]+?) spells?(?=$|[.\n;]| or activate\b)",
                             re.IGNORECASE)


def produces_mana(text: str) -> bool:
    return bool(_MANA_PRODUCTION.search(text.removeprefix("Creates: ")))


@dataclass(frozen=True)
class ManaCost:
    types: frozenset[str]
    generic: bool
    spell_types: frozenset[str]


def mana_cost(state_text: str) -> ManaCost | None:
    cost = state_text.removeprefix("Requires: ").strip()
    casting = _CASTING_COST.fullmatch(cost)
    spell_types = frozenset()
    if casting:
        spell_types = frozenset(casting[1].casefold().split())
        cost = casting[2]
    if not _ACTIVATION_COST.fullmatch(cost):
        return None
    symbols = {symbol for token in _SYMBOL.findall(cost.upper()) for symbol in token.split("/")}
    generic = "X" in symbols or any(symbol.isdecimal() and int(symbol) > 0 for symbol in symbols)
    return ManaCost(frozenset(symbols & _MANA_TYPES), generic, spell_types)


def is_mana_sink(state_text: str) -> bool:
    """Ar vien manos reikalavimui papildomas manos šaltinis iš tikrųjų reikalingas (manos ryšys).

    Kortos manos kaina (burto sužaidimas) manos ryšio nesudaro: ją moka kaladės manos pagrindas, todėl
    manos šaltinis tokios kortos neįgalina. Manos ryšį sudaro tik manos „išlaidos“: aktyvuojamo
    gebėjimo kaina, sudaryta tik iš manos (pvz., „{2}, {T}: Draw a card“), ir burto kaina su {X}.
    """
    casting = _CASTING_COST.fullmatch(state_text.removeprefix("Requires: ").strip())
    return casting is None or "{X}" in casting[2].upper()


def can_contribute_mana(effect: str, cost: ManaCost) -> bool:
    if not produces_mana(effect):
        return False
    if _RESTRICTED.search(effect):
        allowed = _ALLOWED_SPELLS.search(effect)
        if not allowed or not (set(allowed[1].casefold().split()) - {"and", "or"}) & cost.spell_types:
            return False
    if cost.generic:
        return True
    if not cost.types:
        return False
    produced = {symbol.upper() for output in _OUTPUT_SYMBOLS.findall(effect) for symbol in _SYMBOL.findall(output)}
    if _ANY_TYPE.search(effect):
        produced.update(_MANA_TYPES)
    elif _ANY_COLOR.search(effect):
        produced.update(MANA_COLORS)
    return bool(produced & cost.types)

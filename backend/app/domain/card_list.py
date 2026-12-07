import re
import unicodedata
from dataclasses import dataclass

from pydantic import BaseModel, Field
PRINTING_SUFFIX = re.compile(r"\s+\([A-Za-z0-9]{2,8}\)(?:\s+[0-9][A-Za-z0-9★†/.\-]*)?$")
MAX_IMPORT_LINES = 1000
MAX_IMPORT_LENGTH = 200_000
MAX_LINE_QUANTITY = 500


def normalize_card_name(name: str) -> str:
    name = unicodedata.normalize("NFKC", name).casefold()
    return " ".join(name.translate(str.maketrans("", "", ",'’‘")).split())


def card_name_keys(name: str) -> list[str]:
    return sorted({normalize_card_name(name), normalize_card_name(name.split("//", 1)[0])})


@dataclass
class ImportLine:
    text: str
    name: str
    quantity: int
    list_name: str


class UnrecognizedLine(BaseModel):
    text: str
    list_name: str


class ImportResult(BaseModel):
    imported: int = 0
    unrecognized_lines: list[UnrecognizedLine] = Field(default_factory=list)
    moved_to_maybeboard: int = 0
    main_card_limit: int = 500


def parse_card_list(card_list: str) -> tuple[list[ImportLine], list[UnrecognizedLine]]:
    lines = []
    unrecognized = []
    list_name = "main"
    for raw in card_list.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.casefold() in {"svarstomos", "maybeboard"}:
            list_name = "maybeboard"
            continue
        if line.casefold() in {"deck", "sideboard"}:
            unrecognized.append(UnrecognizedLine(text=line, list_name=list_name))
            continue
        match = re.fullmatch(r"([0-9]+)[xX]?\s+(.+)", line)
        quantity = 1
        name = line
        if match:
            amount, name = match.groups()
            amount = amount.lstrip("0")
            if not amount or len(amount) > 3 or int(amount) > MAX_LINE_QUANTITY:
                unrecognized.append(UnrecognizedLine(text=line, list_name=list_name))
                continue
            quantity = int(amount)
        elif re.match(r"^[+-]?[0-9]+(?:[xX]|\.[0-9]+)?\s", line):
            unrecognized.append(UnrecognizedLine(text=line, list_name=list_name))
            continue
        name = PRINTING_SUFFIX.sub("", name).strip()
        if not name:
            unrecognized.append(UnrecognizedLine(text=line, list_name=list_name))
            continue
        lines.append(ImportLine(line, normalize_card_name(name), quantity, list_name))
    return lines, unrecognized

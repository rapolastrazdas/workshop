"""Vektorizavimo komponentas «DI»: kortų būsenas paverčia vektoriais suderintu teksto įterpimo modeliu.

Kol NI-25 neįgyvendinta, čia aprašoma tik sąsaja, kurią naudoja kortų atnaujinimo užduotis.
"""

from typing import Protocol


class CardEncoder(Protocol):
    """NI-25 supplies the version, Qdrant vector schema and encoded states."""

    version: str
    vector_config: dict

    def encode(self, payload: dict) -> dict:
        ...

from uuid import UUID

from ..data import vector
from .card_list import card_name_keys, normalize_card_name

MANA_COLORS = ("W", "U", "B", "R", "G")


class CardCatalogUnavailable(Exception):
    pass


class CardCatalog:
    """Read public card metadata by Oracle ID; deck ownership stays in PostgreSQL."""

    def __init__(self, base_url: str | None = None, collection: str | None = None,
                 fallback_collection: str | None = None):
        self.base_url = base_url or vector.qdrant_url()
        self.collection = collection or vector.cards_collection()
        self.fallback_collection = fallback_collection

    def _points(self) -> vector.CardPoints:
        return vector.CardPoints(self.base_url, self.collection, self.fallback_collection)

    def colors_for(self, oracle_ids: set[str]) -> dict[str, list[str]]:
        return self.colors_from(self.payloads_for(oracle_ids, ["colors"]))

    @staticmethod
    def colors_from(payloads: dict[str, dict]) -> dict[str, list[str]]:
        result = {}
        for oracle_id, payload in payloads.items():
            colors = payload.get("colors")
            if isinstance(colors, list) and all(color in MANA_COLORS for color in colors):
                result[oracle_id] = [color for color in MANA_COLORS if color in colors]
        return result

    def payloads_for(self, oracle_ids: set[str], fields: list[str]) -> dict[str, dict]:
        if not oracle_ids:
            return {}
        try:
            return self._points().retrieve(sorted(oracle_ids), fields)
        except vector.CollectionMissing:
            # Before NI-23 imports cards there may be no collection yet.
            return {}
        except vector.ERRORS as error:
            raise CardCatalogUnavailable from error

    def find_by_names(self, names: set[str]) -> dict[str, str]:
        if not names:
            return {}
        wanted = set(names)
        exact_matches: dict[str, set[str]] = {}
        alias_matches: dict[str, set[str]] = {}
        try:
            for point in self._points().scroll_matching("name_keys", sorted(wanted), ["name", "name_keys"]):
                oracle_id = str(UUID(str(point["id"])))
                payload = point.get("payload") or {}
                name = payload.get("name", "")
                exact = normalize_card_name(name)
                aliases = payload.get("name_keys") or card_name_keys(name)
                for key in wanted.intersection(aliases):
                    matches = exact_matches if key == exact else alias_matches
                    matches.setdefault(key, set()).add(oracle_id)
        except vector.CollectionMissing:
            return {}
        except vector.ERRORS as error:
            raise CardCatalogUnavailable from error
        preferred = {**alias_matches, **exact_matches}
        return {key: next(iter(ids)) for key, ids in preferred.items() if len(ids) == 1}


def get_card_catalog() -> CardCatalog:
    legacy = vector.cards_collection()
    return CardCatalog(collection=f"{legacy}__current", fallback_collection=legacy)

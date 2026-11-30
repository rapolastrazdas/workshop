"""Pytest įskiepis: testavimo atvejų ir reikalavimų žymės (docs/testavimas/README.md).

    @pytest.mark.ta("TA-154")
    @pytest.mark.req("FR-33")
    def test_...

Žymės įrašomos į JUnit XML kaip <properties> (pytest.ini: junit_family = xunit1), iš kur jas
surenka tools/atsekamumas.py. Įjungiama pytest.ini eilute „addopts = -p pytest_traceability“.
Jei įdiegtas PyYAML, jau surinkimo metu tikrinama, ar atvejis yra docs/testavimas/scenarijai.yml
ir ar žymėti reikalavimai priklauso tam atvejui.
"""

from pathlib import Path
import re

import pytest

_ID = re.compile(r"^(TA-\d{3}|(?:FR|NFR|UI|MSG|L)-\d{2}|NI-\d{2}(?:\.\d+)?)$")
_CATALOG = Path(__file__).resolve().parent.parent / "docs/testavimas/scenarijai.yml"


def pytest_configure(config):
    config.addinivalue_line("markers", "ta(*ids): testavimo atvejai, kuriuos tikrina testas (TA-xxx)")
    config.addinivalue_line("markers", "req(*ids): reikalavimai, kuriuos tikrina testas (NI, FR, NFR, UI, L, MSG)")
    config.addinivalue_line("markers", "slow: lėti testai (tikras modelis); CI leidžiami atskirai")


def _ids(item, name: str) -> list[str]:
    ids = []
    for marker in item.iter_markers(name=name):
        for value in marker.args:
            if not _ID.match(value):
                raise pytest.UsageError(f"{item.nodeid}: netinkamas ID {value!r} žymėje {name}")
            ids.append(value)
    return sorted(set(ids))


def _catalog() -> dict[str, set[str]] | None:
    try:
        import yaml
    except ImportError:
        return None
    if not _CATALOG.exists():
        return None
    data = yaml.safe_load(_CATALOG.read_text(encoding="utf-8"))
    return {ta["id"]: set(ta.get("reikalavimai") or []) for ta in data["atvejai"]}


def pytest_collection_modifyitems(items):
    catalog = _catalog()
    for item in items:
        ta, req = _ids(item, "ta"), _ids(item, "req")
        if catalog is not None and ta:
            unknown = [t for t in ta if t not in catalog]
            if unknown:
                raise pytest.UsageError(f"{item.nodeid}: atvejų {unknown} nėra scenarijai.yml")
            allowed = set().union(*(catalog[t] for t in ta))
            extra = [r for r in req if r not in allowed]
            if extra:
                raise pytest.UsageError(f"{item.nodeid}: reikalavimų {extra} nėra atvejo {ta} reikalavimuose")
        for name, ids in (("ta", ta), ("req", req)):
            if ids:
                item.user_properties.append((name, ",".join(ids)))

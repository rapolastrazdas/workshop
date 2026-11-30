"""Pytest įskiepis: testavimo atvejų ir reikalavimų žymės (testavimo plano 4.3 skyrius).

    @pytest.mark.ta("TA-154")
    @pytest.mark.req("FR-33")
    def test_...

Žymės įrašomos į JUnit XML kaip <properties> (pytest.ini: junit_family = xunit1), iš kur jas
surenka tools/atsekamumas.py. Įjungiama pytest.ini eilute „addopts = -p pytest_traceability“.
"""

import re

import pytest

_ID = re.compile(r"^(TA-\d{3}|(?:FR|NFR|UI|MSG)-\d{2}|NI-\d{2}(?:\.\d+)?)$")


def pytest_configure(config):
    config.addinivalue_line("markers", "ta(*ids): testavimo atvejai, kuriuos tikrina testas (TA-xxx)")
    config.addinivalue_line("markers", "req(*ids): reikalavimai, kuriuos tikrina testas (FR, NFR, UI, MSG, NI)")
    config.addinivalue_line("markers", "slow: lėti testai (tikras modelis); CI leidžiami atskirai")


def _ids(item, name: str) -> list[str]:
    ids = []
    for marker in item.iter_markers(name=name):
        for value in marker.args:
            if not _ID.match(value):
                raise pytest.UsageError(f"{item.nodeid}: netinkamas ID {value!r} žymėje {name}")
            ids.append(value)
    return sorted(set(ids))


def pytest_collection_modifyitems(items):
    for item in items:
        for name in ("ta", "req"):
            ids = _ids(item, name)
            if ids:
                item.user_properties.append((name, ",".join(ids)))

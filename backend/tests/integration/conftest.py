"""Integracinių testų fiktūros: tikri PostgreSQL ir „Qdrant“.

CI (backend.yml) juos paleidžia kaip service konteinerius ir perduoda adresus aplinkos kintamaisiais.
Vietoje: `docker compose up -d db qdrant` ir nurodyti tuos pačius kintamuosius; be jų testai praleidžiami.
"""

import os

import pytest


@pytest.fixture(scope="session")
def postgres_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL nenurodytas: integracinis testas su PostgreSQL praleidžiamas")
    return url


@pytest.fixture(scope="session")
def qdrant_url() -> str:
    url = os.environ.get("TEST_QDRANT_URL")
    if not url:
        pytest.skip("TEST_QDRANT_URL nenurodytas: integracinis testas su Qdrant praleidžiamas")
    return url

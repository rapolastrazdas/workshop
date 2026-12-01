from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.data import database


@pytest.mark.ta("TA-009")
@pytest.mark.req("NFR-59")
def test_migration_creates_model_schema_and_can_run_again(tmp_path, monkeypatch):
    engine = database.make_engine(f"sqlite:///{(tmp_path / 'migration.db').as_posix()}")
    monkeypatch.setattr(database, "engine", engine)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    command.upgrade(config, "head")
    schema = inspect(engine)
    tables = schema.get_table_names()
    assert set(tables) == {"users", "auth_sessions", "decks", "deck_cards", "alembic_version"}
    assert {column["name"] for column in schema.get_columns("users")} == {"id", "email", "password_hash", "created_at"}
    for table in tables:
        assert not any("ip" in column["name"].split("_") for column in schema.get_columns(table))
    with engine.connect() as connection:
        assert compare_metadata(MigrationContext.configure(connection), database.Base.metadata) == []
    engine.dispose()


def test_audit_upgrade_preserves_existing_accounts_decks_and_cards(tmp_path, monkeypatch):
    engine = database.make_engine(f"sqlite:///{(tmp_path / 'existing.db').as_posix()}")
    monkeypatch.setattr(database, "engine", engine)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    command.upgrade(config, "0003")
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO users (id, email, password_hash) VALUES (1, 'user@example.com', 'hash')"))
        connection.execute(text("INSERT INTO decks (id, user_id, name) VALUES (1, 1, 'Deck')"))
        connection.execute(text(
            "INSERT INTO deck_cards (deck_id, oracle_id, list_name, quantity) VALUES "
            "(1, '00000000000000000000000000000001', 'main', 4)"
        ))
        connection.execute(text("INSERT INTO auth_sessions (token_hash, user_id, expires_at) VALUES ('old', 1, 1000)"))
    command.upgrade(config, "head")
    with engine.connect() as connection:
        assert connection.execute(text("SELECT created_at FROM users")).scalar_one() is not None
        assert connection.execute(text("SELECT name FROM decks")).scalar_one() == "Deck"
        assert connection.execute(text("SELECT quantity FROM deck_cards")).scalar_one() == 4
        assert connection.execute(text("SELECT token_hash FROM auth_sessions")).scalar_one() == "old"
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    engine.dispose()

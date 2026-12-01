import time
from collections import OrderedDict
from datetime import datetime
from types import SimpleNamespace

import jwt
import pytest
from sqlalchemy import event, select

from app.domain import accounts
from app.domain.auth import fingerprint, signing_key
from app.data.models import AuthSession, Deck, DeckCard, User

PASSWORD = "TvirtasSlaptazodis9!"


def register(http, email="player@example.com", password=PASSWORD):
    return http.post("/api/auth/register", json={
        "email": email, "password": password, "password_confirmation": password,
    })


def header(token):
    return {"Authorization": f"Bearer {token}"}

def expired_token(token):
    claims = jwt.decode(token, signing_key, algorithms=["HS256"])
    claims["exp"] = claims["iat"] - 1
    return jwt.encode(claims, signing_key, algorithm="HS256")



@pytest.mark.ta("TA-001", "TA-007")
@pytest.mark.req("NI-01.4", "NI-01.5")
def test_registration_signs_in_and_stores_only_hashes(client):
    http, factory = client
    response = register(http, " Player@Example.com ")
    assert response.status_code == 201
    data = response.json()
    assert data["user"]["email"] == "player@example.com"
    assert data["expires_at"] > time.time()
    assert "password" not in response.text
    assert response.headers["cache-control"] == "no-store"
    assert http.get("/api/auth/me", headers=header(data["access_token"])).json() == data["user"]
    with factory() as db:
        user = db.scalar(select(User))
        session = db.scalar(select(AuthSession))
        assert user.password_hash.startswith("$argon2id$")
        assert PASSWORD not in user.password_hash
        assert session is None
        assert user.created_at is not None
    claims = jwt.decode(data["access_token"], signing_key, algorithms=["HS256"])
    assert claims["sub"] == str(data["user"]["id"])
    assert claims["exp"] == data["expires_at"]
    assert claims["exp"] - claims["iat"] == 7 * 24 * 60 * 60


@pytest.mark.ta("TA-002", "TA-004")
@pytest.mark.req("NI-01.2")
def test_all_field_errors_do_not_create_account(client):
    http, factory = client
    response = http.post("/api/auth/register", json={
        "email": "not-an-email", "password": "12345678", "password_confirmation": "different",
    })
    assert response.status_code == 422
    assert set(response.json()["detail"]["errors"]) == {"email", "password", "password_confirmation"}
    with factory() as db:
        assert db.scalar(select(User)) is None
        assert db.scalar(select(AuthSession)) is None


@pytest.mark.ta("TA-003")
@pytest.mark.req("NI-01.2")
def test_registration_password_length_is_9_to_128(client):
    http, _ = client
    assert register(http, password="12345678").status_code == 422
    assert register(http, password="123456789").status_code == 201
    assert register(http, "max@example.com", password="ą" * 128).status_code == 201
    assert register(http, "over@example.com", password="ą" * 129).status_code == 422


@pytest.mark.ta("TA-005")
@pytest.mark.req("NI-01.3")
def test_duplicate_email_case_insensitive(client):
    http, factory = client
    assert register(http).status_code == 201
    response = register(http, "PLAYER@example.com")
    assert response.status_code == 409
    assert response.json()["detail"]["errors"]["email"] == "Šis el. paštas jau užregistruotas."
    with factory() as db:
        assert len(db.scalars(select(User)).all()) == 1


@pytest.mark.ta("TA-010", "TA-012")
@pytest.mark.req("NI-01.6", "NI-01.7")
def test_login_uniform_failure(client):
    http, _ = client
    register(http)
    failures = []
    for email, password in [("player@example.com", "wrong"), ("unknown@example.com", PASSWORD), ("invalid", PASSWORD)]:
        result = http.post("/api/auth/login", json={"email": email, "password": password})
        assert result.status_code == 401
        failures.append(result.json())
    assert failures[0] == failures[1] == failures[2]
    result = http.post("/api/auth/login", json={"email": "PLAYER@example.com", "password": PASSWORD})
    assert result.status_code == 200
    assert http.get("/api/auth/me", headers=header(result.json()["access_token"])).status_code == 200


@pytest.mark.ta("TA-008")
@pytest.mark.req("FR-01")
def test_password_whitespace_is_preserved(client):
    http, _ = client
    password = f" {PASSWORD} "
    assert register(http, password=password).status_code == 201
    assert http.post("/api/auth/login", json={"email": "player@example.com", "password": password}).status_code == 200
    assert http.post("/api/auth/login", json={"email": "player@example.com", "password": PASSWORD}).status_code == 401


@pytest.mark.ta("TA-011")
@pytest.mark.req("FR-02")
def test_login_normalizes_email_case_and_whitespace(client):
    http, _ = client
    assert register(http).status_code == 201
    response = http.post("/api/auth/login", json={"email": " PLAYER@EXAMPLE.COM ", "password": PASSWORD})
    assert response.status_code == 200
    assert response.json()["user"]["email"] == "player@example.com"


@pytest.mark.ta("TA-015")
@pytest.mark.req("FR-02", "NFR-62")
def test_login_token_at_seven_day_expiry_boundary(client, monkeypatch):
    http, _ = client
    assert register(http).status_code == 201
    login = http.post("/api/auth/login", json={"email": "player@example.com", "password": PASSWORD})
    assert login.status_code == 200
    token = login.json()["access_token"]
    claims = jwt.decode(token, signing_key, algorithms=["HS256"])
    deadline = claims["iat"] + 7 * 24 * 60 * 60
    assert claims["exp"] == deadline == login.json()["expires_at"]

    for when, status in [(deadline - 60, 200), (deadline + 60, 401)]:
        monkeypatch.setattr(jwt.api_jwt, "datetime", SimpleNamespace(
            now=lambda tz: datetime.fromtimestamp(when, tz),
        ))
        assert http.get("/api/auth/me", headers=header(token)).status_code == status


@pytest.mark.ta("TA-019")
@pytest.mark.req("NFR-62")
def test_session_rejects_token_signed_with_a_different_key(client):
    http, _ = client
    token = register(http).json()["access_token"]
    claims = jwt.decode(token, signing_key, algorithms=["HS256"])
    assert http.get("/api/auth/me", headers=header(token)).status_code == 200
    other_signature = jwt.encode(claims, "test-only-different-signing-key".ljust(32), algorithm="HS256")
    assert http.get("/api/auth/me", headers=header(other_signature)).status_code == 401


@pytest.mark.ta("TA-019")
@pytest.mark.req("NFR-62")
@pytest.mark.parametrize("path", ["/api/auth/me", "/api/decks", "/api/decks/123"])
def test_private_endpoints_reject_guests_and_forged_tokens(client, path):
    http, _ = client
    assert http.get(path).status_code == 401
    assert http.get(path, headers=header("forged-token")).status_code == 401


@pytest.mark.ta("TA-013", "TA-014")
@pytest.mark.req("FR-02", "NFR-67", "MSG-36")
def test_login_is_blocked_for_one_minute_after_five_failures(client, monkeypatch):
    http, _ = client
    register(http, "rate@example.com")
    now = [1000.0]
    monkeypatch.setattr(accounts, "time", SimpleNamespace(monotonic=lambda: now[0]))
    monkeypatch.setattr(accounts, "login_attempts", OrderedDict())
    for address, password, unblocked in [
        ("rate@example.com", PASSWORD, 200), ("unknown-rate@example.com", PASSWORD, 401),
    ]:
        for _ in range(5):
            result = http.post("/api/auth/login", json={"email": address.upper(), "password": "wrong"})
            assert result.status_code == 401
        blocked = http.post("/api/auth/login", json={"email": address, "password": password})
        assert blocked.status_code == 429
        assert blocked.json()["detail"] == "Per daug nesėkmingų bandymų. Bandykite po 1 minutės."
        now[0] += 60
        assert http.post("/api/auth/login", json={"email": address, "password": password}).status_code == unblocked


def test_legacy_logout_revokes_only_legacy_session(client):
    http, factory = client
    account = register(http).json()
    with factory() as db:
        db.add(AuthSession(token_hash=fingerprint("legacy-token"), user_id=account["user"]["id"],
                           expires_at=int(time.time()) + 60))
        db.commit()
    assert http.get("/api/auth/me", headers=header("legacy-token")).status_code == 200
    assert http.post("/api/auth/logout", headers=header("legacy-token")).status_code == 204
    assert http.get("/api/auth/me", headers=header("legacy-token")).status_code == 401
    assert http.get("/api/decks", headers=header(account["access_token"])).status_code == 200


@pytest.mark.ta("TA-018")
@pytest.mark.req("FR-04", "MSG-07")
def test_expired_token_rejected(client):
    http, _ = client
    token = expired_token(register(http).json()["access_token"])
    for path in ["/api/auth/me", "/api/decks", "/api/decks/1"]:
        response = http.get(path, headers=header(token))
        assert response.status_code == 401
        assert response.json()["detail"] == "Sesija baigėsi. Prisijunkite iš naujo."
    assert http.post("/api/auth/logout", headers=header(token)).status_code == 401
    edit = http.post("/api/decks/1/cards", headers=header(token), json={
        "oracle_id": "00000000-0000-0000-0000-000000000001", "list_name": "main", "action": "add",
    })
    assert edit.status_code == 401
    assert edit.json()["detail"] == "Sesija baigėsi. Prisijunkite iš naujo."


@pytest.mark.parametrize("password", ["wrong-password", "", "x" * 1025])
@pytest.mark.ta("TA-022")
@pytest.mark.req("NI-02.3")
def test_account_wrong_password_preserves_all_data(client, password):
    http, factory = client
    account = register(http).json()
    with factory() as db:
        db.add(Deck(user_id=account["user"]["id"], name="Keep this deck"))
        db.commit()
    response = http.request("DELETE", "/api/auth/account", headers=header(account["access_token"]), json={"password": password})
    assert response.status_code == 403
    assert response.json()["detail"]["errors"]["password"] == "Neteisingas slaptažodis."
    with factory() as db:
        assert db.get(User, account["user"]["id"]) is not None
        assert len(db.scalars(select(Deck)).all()) == 1
    assert http.get("/api/auth/me", headers=header(account["access_token"])).status_code == 200


@pytest.mark.ta("TA-023", "TA-025")
@pytest.mark.req("NI-02.4", "NI-02.5", "NFR-62")
def test_account_deletion_removes_decks_and_all_sessions_only_for_owner(client):
    http, factory = client
    account = register(http).json()
    second_token = http.post("/api/auth/login", json={"email": account["user"]["email"], "password": PASSWORD}).json()["access_token"]
    other = register(http, "other@example.com").json()
    with factory() as db:
        db.add_all([
            Deck(user_id=account["user"]["id"], name="First deck"),
            Deck(user_id=account["user"]["id"], name="Second deck"),
            Deck(user_id=other["user"]["id"], name="Other player's deck"),
        ])
        db.flush()
        for deck in db.scalars(select(Deck)):
            db.add(DeckCard(deck_id=deck.id, oracle_id="00000000-0000-0000-0000-000000000001", quantity=4))
        db.commit()
    # A submitted user ID cannot redirect deletion to somebody else's account.
    response = http.request("DELETE", "/api/account", headers=header(account["access_token"]),
                            json={"password": PASSWORD, "user_id": other["user"]["id"]})
    assert response.status_code == 200
    with factory() as db:
        assert db.get(User, account["user"]["id"]) is None
        assert db.get(User, other["user"]["id"]) is not None
        assert [deck.user_id for deck in db.scalars(select(Deck))] == [other["user"]["id"]]
        remaining_cards = db.scalars(select(DeckCard)).all()
        assert len(remaining_cards) == 1
        assert db.get(Deck, remaining_cards[0].deck_id).user_id == other["user"]["id"]
    for token in [account["access_token"], second_token]:
        assert http.get("/api/auth/me", headers=header(token)).status_code == 401
        assert http.get("/api/decks", headers=header(token)).status_code == 401
    assert http.get("/api/auth/me", headers=header(other["access_token"])).status_code == 200
    assert http.post("/api/auth/login", json={"email": account["user"]["email"], "password": PASSWORD}).status_code == 401
    # No account record remains reserving the old email.
    assert register(http).status_code == 201


@pytest.mark.parametrize("credential", [
    pytest.param("missing", marks=[pytest.mark.ta("TA-024"), pytest.mark.req("NFR-65")]),
    "forged",
    pytest.param("expired", marks=[pytest.mark.ta("TA-026"), pytest.mark.req("FR-05", "MSG-07")]),
])
def test_account_deletion_requires_valid_session(client, credential):
    http, factory = client
    account = register(http).json()
    with factory() as db:
        deck = Deck(user_id=account["user"]["id"], name="Keep draft")
        db.add(deck)
        db.flush()
        deck_id = deck.id
        db.add(DeckCard(deck_id=deck_id, oracle_id="00000000-0000-0000-0000-000000000001", quantity=4))
        db.commit()
    headers = {} if credential == "missing" else header(expired_token(account["access_token"]) if credential == "expired" else "fake")
    response = http.request("DELETE", "/api/auth/account", headers=headers, json={"password": PASSWORD})
    assert response.status_code == 401
    with factory() as db:
        assert db.get(User, account["user"]["id"]) is not None
        assert db.get(Deck, deck_id).name == "Keep draft"
        assert db.get(DeckCard, (deck_id, "00000000-0000-0000-0000-000000000001", "main")).quantity == 4


@pytest.mark.ta("TA-092")
@pytest.mark.req("NFR-31", "NFR-04")
def test_account_deletion_rolls_back_when_transaction_fails(client):
    http, factory = client
    account = register(http).json()
    with factory() as db:
        db.add(Deck(user_id=account["user"]["id"], name="Keep after rollback"))
        db.commit()

    def fail_after_delete(db):
        db.flush()
        raise RuntimeError("Simulated commit failure")

    event.listen(factory.class_, "before_commit", fail_after_delete)
    try:
        with pytest.raises(RuntimeError, match="Simulated commit failure"):
            http.request("DELETE", "/api/auth/account", headers=header(account["access_token"]), json={"password": PASSWORD})
    finally:
        event.remove(factory.class_, "before_commit", fail_after_delete)
    with factory() as db:
        assert db.get(User, account["user"]["id"]) is not None
        assert len(db.scalars(select(Deck)).all()) == 1
    assert http.get("/api/auth/me", headers=header(account["access_token"])).status_code == 200

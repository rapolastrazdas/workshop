"""Autentifikacijos komponentas: slaptažodžių maišos reikšmės, prieigos žetonai ir jų tikrinimas."""

import hashlib
import hmac
import os
import secrets
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict
from pwdlib import PasswordHash
from sqlalchemy import delete
from sqlalchemy.orm import Session

from ..data.database import Db
from ..data.models import AuthSession, User

passwords = PasswordHash.recommended()
# Verify a real hash for unknown accounts too, avoiding an obvious timing shortcut.
dummy_hash = passwords.hash(secrets.token_urlsafe(32))
bearer = HTTPBearer(auto_error=False)
session_minutes = int(os.getenv("SESSION_MINUTES", "10080"))
if not 1 <= session_minutes <= 10080:
    raise ValueError("SESSION_MINUTES must be between 1 and 10080")

EXPIRED_SESSION = "Sesija baigėsi. Prisijunkite iš naujo."


def load_signing_key() -> str:
    configured = os.getenv("SESSION_SIGNING_KEY")
    if configured:
        return configured
    filename = os.getenv("SESSION_SIGNING_KEY_FILE")
    if not filename:
        return secrets.token_urlsafe(32)
    path = Path(filename)
    try:
        return path.read_text(encoding="ascii")
    except FileNotFoundError:
        pass
    # Publish a complete key atomically so concurrent workers share it.
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="ascii", delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(secrets.token_urlsafe(32))
        handle.flush()
        os.fsync(handle.fileno())
    try:
        os.link(temporary, path)
    except FileExistsError:
        pass
    finally:
        temporary.unlink()
    return path.read_text(encoding="ascii")


signing_key = load_signing_key()
if len(signing_key.encode()) < 32:
    raise ValueError("SESSION_SIGNING_KEY must contain at least 32 bytes")


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str


class SessionOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: int
    user: UserOut


def fingerprint(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def account_binding(user: User) -> str:
    return hmac.digest(signing_key.encode(), user.password_hash.encode(), "sha256").hex()


def new_session(db: Session, user: User) -> SessionOut:
    now = int(time.time())
    expires_at = now + session_minutes * 60
    token = jwt.encode({
        "sub": str(user.id), "iat": now, "exp": expires_at, "jti": secrets.token_hex(16),
        "account": account_binding(user),
    }, signing_key, algorithm="HS256")
    # Clean up sessions issued by older versions while they expire.
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
    return SessionOut(access_token=token, expires_at=expires_at, user=UserOut.model_validate(user))


@dataclass(frozen=True)
class AuthenticatedSession:
    user_id: int
    legacy: AuthSession | None = None


def require_session(
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AuthenticatedSession:
    if credentials:
        token = credentials.credentials
        if "." not in token:
            legacy = db.get(AuthSession, fingerprint(token))
            if legacy and legacy.expires_at > time.time() and db.get(User, legacy.user_id):
                return AuthenticatedSession(legacy.user_id, legacy)
        else:
            try:
                claims = jwt.decode(token, signing_key, algorithms=["HS256"],
                                    options={"require": ["sub", "iat", "exp", "account"]})
                subject = claims["sub"]
                if not isinstance(subject, str) or not subject.isascii() or not subject.isdecimal() or len(subject) > 10:
                    raise jwt.InvalidTokenError("Invalid user ID")
                user_id = int(subject)
                user = db.get(User, user_id) if 0 < user_id <= 2_147_483_647 else None
                account = claims["account"]
                if (user and isinstance(account, str) and account.isascii()
                        and secrets.compare_digest(account, account_binding(user))):
                    return AuthenticatedSession(user_id)
            except jwt.InvalidTokenError:
                pass
    raise HTTPException(401, EXPIRED_SESSION, headers={"WWW-Authenticate": "Bearer"})


CurrentSession = Annotated[AuthenticatedSession, Depends(require_session)]

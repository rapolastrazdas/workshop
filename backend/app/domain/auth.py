"""Autentifikacijos komponentas: slaptažodžių maišos reikšmės, prieigos žetonai ir jų tikrinimas."""

import hashlib
import os
import secrets
import time
from typing import Annotated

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

EXPIRED_SESSION = "Jūsų sesija baigėsi. Prisijunkite iš naujo."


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


def new_session(db: Session, user: User) -> SessionOut:
    token = secrets.token_urlsafe(32)
    expires_at = int(time.time()) + session_minutes * 60
    # Remove expired credentials instead of accumulating them indefinitely.
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= int(time.time())))
    db.add(AuthSession(token_hash=fingerprint(token), user_id=user.id, expires_at=expires_at))
    return SessionOut(access_token=token, expires_at=expires_at, user=UserOut.model_validate(user))


def require_session(
    db: Db,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> AuthSession:
    session = db.get(AuthSession, fingerprint(credentials.credentials)) if credentials else None
    if session is None or session.expires_at <= int(time.time()):
        raise HTTPException(401, EXPIRED_SESSION, headers={"WWW-Authenticate": "Bearer"})
    return session


CurrentSession = Annotated[AuthSession, Depends(require_session)]

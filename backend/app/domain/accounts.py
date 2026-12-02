"""Paskyrų komponentas: registracija, prisijungimas, atsijungimas ir paskyros šalinimas."""

import hashlib
import secrets
import time
from collections import OrderedDict
from threading import Lock

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..data.database import Db
from ..data.models import User
from .auth import EXPIRED_SESSION, CurrentSession, SessionOut, UserOut, dummy_hash, new_session, passwords

router = APIRouter()
email_adapter = TypeAdapter(EmailStr)
INVALID_LOGIN = "Neteisingas el. pašto adresas arba slaptažodis."
REQUIRED_FIELD = "Užpildykite šį lauką."
INVALID_EMAIL = "Įveskite teisingą el. pašto adresą."
LOGIN_BLOCKED = "Per daug nesėkmingų bandymų. Bandykite po 1 minutės."
login_attempts: OrderedDict[str, tuple[int, float]] = OrderedDict()
attempts_lock = Lock()
account_locks = [Lock() for _ in range(64)]
attempt_key = secrets.token_bytes(32)


class Registration(BaseModel):
    email: str
    password: str
    password_confirmation: str


class Login(BaseModel):
    email: str
    password: str


class AccountDeletion(BaseModel):
    password: str



@router.post("/api/auth/register", response_model=SessionOut, status_code=201)
def register(data: Registration, db: Db):
    errors = {}
    email = data.email.strip()
    if not email:
        errors["email"] = REQUIRED_FIELD
    else:
        try:
            email = str(email_adapter.validate_python(email)).lower()
        except ValidationError:
            errors["email"] = INVALID_EMAIL
        if len(email) > 254:
            errors["email"] = INVALID_EMAIL
    if not data.password:
        errors["password"] = REQUIRED_FIELD
    elif not 9 <= len(data.password) <= 128:
        errors["password"] = "Slaptažodį turi sudaryti nuo 9 iki 128 simbolių."
    if not data.password_confirmation:
        errors["password_confirmation"] = REQUIRED_FIELD
    elif data.password != data.password_confirmation:
        errors["password_confirmation"] = "Slaptažodžiai nesutampa."
    if errors:
        raise HTTPException(422, {"errors": errors})
    user = User(email=email, password_hash=passwords.hash(data.password))
    db.add(user)
    try:
        db.flush()
        result = new_session(db, user)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, {"errors": {"email": "Šis el. paštas jau užregistruotas."}}) from None
    return result


@router.post("/api/auth/login", response_model=SessionOut)
def login(data: Login, db: Db):
    email = data.email.strip().lower()
    if len(email) > 254:
        raise HTTPException(401, INVALID_LOGIN)
    key = hashlib.blake2b(email.encode(), key=attempt_key, digest_size=16).hexdigest()
    with account_locks[hash(key) % len(account_locks)]:
        with attempts_lock:
            count, blocked_until = login_attempts.get(key, (0, 0.0))
            remaining = blocked_until - time.monotonic()
            if remaining > 0:
                raise HTTPException(429, LOGIN_BLOCKED, headers={"Retry-After": str(int(remaining) + 1)})
            if blocked_until:
                count = 0
        user = db.scalar(select(User).where(User.email == email))
        # Existing accounts may have been created with the former password limit.
        password = data.password if len(data.password) <= 1024 else ""
        valid = passwords.verify(password, user.password_hash if user else dummy_hash)
        if user is None or not valid or len(data.password) > 1024:
            count += 1
            with attempts_lock:
                login_attempts[key] = (count, time.monotonic() + 60 if count == 5 else 0.0)
                login_attempts.move_to_end(key)
                if len(login_attempts) > 8192:
                    login_attempts.popitem(last=False)
            raise HTTPException(401, INVALID_LOGIN)
        with attempts_lock:
            login_attempts.pop(key, None)
        result = new_session(db, user)
        db.commit()
        return result


@router.get("/api/auth/me", response_model=UserOut)
def me(session: CurrentSession, db: Db):
    user = db.get(User, session.user_id)
    if user is None:
        raise HTTPException(401, EXPIRED_SESSION)
    return user


@router.post("/api/auth/logout", status_code=204)
def logout(session: CurrentSession, db: Db):
    if session.legacy:
        db.delete(session.legacy)
        db.commit()
    return Response(status_code=204)


@router.delete("/api/auth/account", status_code=204)
@router.delete("/api/account")
def delete_account(data: AccountDeletion, session: CurrentSession, db: Db):
    # Lock the account while confirming and deleting its dependent records.
    user = db.scalar(select(User).where(User.id == session.user_id).with_for_update())
    if user is None:
        raise HTTPException(401, EXPIRED_SESSION)
    password = data.password if len(data.password) <= 1024 else ""
    if not passwords.verify(password, user.password_hash) or len(data.password) > 1024:
        raise HTTPException(403, {"errors": {"password": "Neteisingas slaptažodis."}})
    # Foreign keys cascade to decks and every session in the same transaction.
    db.delete(user)
    db.commit()
    return None

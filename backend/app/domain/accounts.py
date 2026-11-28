"""Paskyrų komponentas: registracija, prisijungimas, atsijungimas ir paskyros šalinimas."""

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
    try:
        email = str(email_adapter.validate_python(data.email.strip())).lower()
    except ValidationError:
        email = ""
        errors["email"] = "Įveskite teisingą el. pašto adresą."
    if len(data.password) <= 8:
        errors["password"] = "Slaptažodį turi sudaryti daugiau nei 8 simboliai."
    elif len(data.password) > 1024:
        errors["password"] = "Slaptažodis negali būti ilgesnis nei 1024 simboliai."
    if data.password != data.password_confirmation:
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
    user = db.scalar(select(User).where(User.email == email))
    # Bound hashing work for unreasonable input without revealing account existence.
    password = data.password if len(data.password) <= 1024 else ""
    valid = passwords.verify(password, user.password_hash if user else dummy_hash)
    if user is None or not valid or len(data.password) > 1024:
        raise HTTPException(401, INVALID_LOGIN)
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
    db.delete(session)
    db.commit()
    return Response(status_code=204)


@router.delete("/api/auth/account", status_code=204)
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
    return Response(status_code=204)

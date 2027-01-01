"""Sign-in for the two panels: salted password hashes and a signed cookie. The server checks every request."""
import hashlib
import hmac
import os
import secrets
import time

from fastapi import Cookie, Depends, HTTPException
from sqlalchemy import insert, select, update

from .. import db, store
from ..config import settings
from ..rules.policy import BASE

COOKIE, HOURS = "golden_hour", 12
_SECRET = (settings.session_secret or secrets.token_hex(32)).encode()


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or os.urandom(16).hex()
    return salt + "$" + hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2 ** 14, r=8, p=1).hex()


def password_fits(password: str, stored: str) -> bool:
    return hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)


def make_cookie(user_id: int) -> str:
    body = f"{user_id}.{int(time.time()) + HOURS * 3600}"
    return body + "." + hmac.new(_SECRET, body.encode(), "sha256").hexdigest()


def _user_id(cookie: str) -> int | None:
    try:
        user, until, signature = cookie.split(".")
        good = hmac.new(_SECRET, f"{user}.{until}".encode(), "sha256").hexdigest()
        return int(user) if hmac.compare_digest(signature, good) and int(until) > time.time() else None
    except ValueError:
        return None


def current_user(golden_hour: str = Cookie("")) -> dict:
    """Read from the database each time, so a suspension works at once."""
    user_id = _user_id(golden_hour)
    user = store.one(select(db.users).where(db.users.c.id == user_id)) if user_id else None
    if not user:
        raise HTTPException(401, "Please sign in")
    if user["role"] == "OFFICER":
        bank = store.one(select(db.banks).where(db.banks.c.id == user["bank"]))
        user["bank_status"] = bank["status"] if bank else "NONE"
    return user


def admin(user: dict = Depends(current_user)) -> dict:
    if user["role"] != "ADMIN":
        raise HTTPException(403, "Only for the Golden Hour team")
    return user


def officer(user: dict = Depends(current_user)) -> dict:
    """An officer sees data only when both the account and the bank are approved."""
    if user["role"] != "OFFICER":
        raise HTTPException(403, "Only for bank officers")
    if user["status"] != "APPROVED" or user["bank_status"] != "APPROVED":
        raise HTTPException(403, "Your bank's access is waiting for approval or suspended")
    return user


def prepare_accounts() -> None:
    """Create the bank rows and the admin login from the environment."""
    known = {b["id"] for b in store.rows(select(db.banks))}
    for bank, rules in BASE.items():
        if bank not in known:
            store.write(insert(db.banks).values(id=bank, name=rules["name"], status="NONE"))
    if not settings.admin_password:
        return
    values = {"password": hash_password(settings.admin_password), "role": "ADMIN", "status": "APPROVED"}
    if store.one(select(db.users).where(db.users.c.email == settings.admin_email)):
        store.write(update(db.users).where(db.users.c.email == settings.admin_email).values(**values))
    else:
        store.write(insert(db.users).values(email=settings.admin_email, name="Golden Hour admin", created=time.time(), **values))

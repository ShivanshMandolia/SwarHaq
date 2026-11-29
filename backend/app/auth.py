import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from fastapi import Depends, Request
from sqlalchemy.orm import Session as DBSession
from .database import get_db
from .guidance import GuidanceError
from .models import Session, User


def hash_password(password: str, salt: str | None = None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), 200000
    ).hex()
    return f"{salt}${digest}"


def verify_password(password, stored):
    return hmac.compare_digest(hash_password(password, stored.split("$")[0]), stored)


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


def create_session(db, user):
    token = secrets.token_urlsafe(32)
    db.add(
        Session(
            token_hash=token_hash(token),
            user_id=user.id,
            expires_at=datetime.now(timezone.utc) + timedelta(hours=12),
        )
    )
    db.commit()
    return token


def current_user(request: Request, db: DBSession = Depends(get_db)):
    token = request.cookies.get("swarhaq_session", "")
    session = db.get(Session, token_hash(token))
    if not session or session.expires_at.replace(tzinfo=timezone.utc) < datetime.now(
        timezone.utc
    ):
        raise GuidanceError(401, "Sign in to continue.", "आगे बढ़ने के लिए साइन इन करें।")
    return db.get(User, session.user_id)


def public_user(user):
    return {"id": user.id, "name": user.name, "role": user.role, "email": user.email}


COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() == "true"

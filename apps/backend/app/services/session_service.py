import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import update

from app.core.config import settings
from app.models.auth_session import AuthSession


SECURE_COOKIES = os.getenv("ENVIRONMENT") == "production"
SESSION_COOKIE = "__Host-officer_session" if SECURE_COOKIES else "officer_session"
CSRF_COOKIE = "__Host-officer_csrf" if SECURE_COOKIES else "officer_csrf"
SESSION_HEADER = "X-Officer-Session"
MUTATIONS = {"POST", "PUT", "PATCH", "DELETE"}


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def authority(request: Request) -> str:
    host = request.headers.get("host", "").lower()
    origin = request.headers.get("origin")
    if not host or len(host) > 255:
        raise HTTPException(400, "Invalid portal host")
    if SECURE_COOKIES:
        portal = f"https://{host}"
        if portal not in settings.BACKEND_CORS_ORIGINS:
            raise HTTPException(403, "Untrusted portal host")
        login_request = request.method == "POST" and request.url.path == f"{settings.API_V1_STR}/auth/login"
        if (origin is not None or login_request) and origin != portal:
            raise HTTPException(403, "Untrusted Origin")
    return host


def new_session(user_id, portal):
    secret = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    session = AuthSession(
        user_id=user_id,
        authority=portal,
        credential_hash=digest(secret),
        csrf_hash=digest(csrf),
        created_at=now,
        expires_at=now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return session, secret, csrf


async def revoke_session(db, portal, credential_hash):
    await db.execute(
        update(AuthSession)
        .where(
            AuthSession.authority == portal,
            AuthSession.credential_hash == credential_hash,
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(timezone.utc))
    )

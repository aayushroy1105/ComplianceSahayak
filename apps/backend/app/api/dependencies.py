import secrets
from datetime import datetime, timezone
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyCookie
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.services.session_service import (
    CSRF_COOKIE, MUTATIONS, SESSION_COOKIE, SESSION_HEADER, authority, digest,
)

session_cookie = APIKeyCookie(name=SESSION_COOKIE, auto_error=False)
Database = Annotated[AsyncSession, Depends(get_db)]


async def get_current_session(
    request: Request,
    db: Database,
    token: Annotated[str | None, Depends(session_cookie)],
) -> AuthSession:
    portal = authority(request)
    expected = request.headers.get(SESSION_HEADER)
    if not token or not expected:
        raise HTTPException(401, "Sign in to continue")
    session = await db.scalar(select(AuthSession).where(
        AuthSession.credential_hash == digest(token),
        AuthSession.authority == portal,
        AuthSession.expires_at > datetime.now(timezone.utc),
        AuthSession.revoked_at.is_(None),
    ))
    if session is None or expected != str(session.id):
        raise HTTPException(401, "Your session changed or expired. Sign in to continue.")

    if request.method in MUTATIONS:
        header = request.headers.get("x-csrf-token")
        cookie = request.cookies.get(CSRF_COOKIE)
        if not header or not cookie or not (
            secrets.compare_digest(digest(header), session.csrf_hash)
            and secrets.compare_digest(digest(cookie), session.csrf_hash)
        ):
            raise HTTPException(403, "CSRF validation failed")
    return session


async def get_current_user(
    db: Database,
    session: Annotated[AuthSession, Depends(get_current_session)],
) -> User:
    user = await db.scalar(select(User).options(selectinload(User.officer_profile)).where(
        User.id == session.user_id,
    ))
    if user is None or not user.is_active:
        raise HTTPException(401, "Sign in to continue")
    return user


def require_role(allowed_roles: list[str]):
    async def role_dependency(current_user: Annotated[User, Depends(get_current_user)]) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(403, "Not enough permissions")
        return current_user
    return role_dependency


require_user = require_role(["OFFICER", "ADMIN"])
require_officer = require_role(["OFFICER", "ADMIN"])
require_admin = require_role(["ADMIN"])

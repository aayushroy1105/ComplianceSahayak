from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from app.api.dependencies import Database, get_current_session
from app.core.config import settings
from app.models.auth_session import AuthSession
from app.schemas.auth import SessionLogin
from app.schemas.user import UserResponse
from app.services import login_throttle
from app.services.auth_service import authenticate
from app.services.session_service import (
    CSRF_COOKIE, SECURE_COOKIES, SESSION_COOKIE, authority, digest, new_session, revoke_session,
)

router = APIRouter()


@router.post("/login", response_model=SessionLogin)
async def login(
    request: Request,
    response: Response,
    db: Database,
    form_data: Annotated[OAuth2PasswordRequestForm, Depends()],
) -> SessionLogin:
    portal = authority(request)
    if wait := login_throttle.seconds_to_wait(form_data.username):
        raise HTTPException(429, f"Too many attempts. Try again in {wait} seconds.", headers={"Retry-After": str(wait)})
    user = await authenticate(db, email=form_data.username, password=form_data.password)
    if user is None:
        login_throttle.record_failure(form_data.username)
        raise HTTPException(400, "Incorrect email or password")
    login_throttle.reset(form_data.username)
    if user.role not in {"ADMIN", "OFFICER"} or not user.is_active:
        raise HTTPException(400, "Inactive user")

    previous = request.cookies.get(SESSION_COOKIE)
    if previous:
        await revoke_session(db, portal, digest(previous))
    session, secret, csrf = new_session(user.id, portal)
    db.add(session)
    await db.flush()
    result = SessionLogin(
        session_id=session.id,
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=UserResponse.model_validate(user),
    )
    await db.commit()
    response.set_cookie(SESSION_COOKIE, secret, path="/", secure=SECURE_COOKIES, httponly=True, samesite="lax")
    response.set_cookie(CSRF_COOKIE, csrf, path="/", secure=SECURE_COOKIES, samesite="lax")
    return result


@router.post("/logout", status_code=204)
async def logout(db: Database, session: Annotated[AuthSession, Depends(get_current_session)]):
    await revoke_session(db, session.authority, session.credential_hash)
    await db.commit()

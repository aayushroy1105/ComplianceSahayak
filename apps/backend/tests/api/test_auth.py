import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from app.models.user import User
from app.models.officer import Officer
from app.core.security import get_password_hash, create_access_token
from app.models.auth_session import AuthSession
from app.services.session_service import CSRF_COOKIE, SESSION_COOKIE, SESSION_HEADER, digest
from conftest import issue_fixture_session, session_headers
from app.core.config import settings

@pytest.fixture
async def setup_users(db: AsyncSession):
    user = User(
        name="Test User",
        email="user@example.com",
        password_hash=get_password_hash("password123"),
        role="USER",
        is_active=True
    )
    officer = User(
        name="Test Officer",
        email="officer@example.com",
        password_hash=get_password_hash("password123"),
        role="OFFICER",
        is_active=True
    )
    admin = User(
        name="Test Admin",
        email="admin@example.com",
        password_hash=get_password_hash("password123"),
        role="ADMIN",
        is_active=True
    )
    db.add_all([user, officer, admin])
    await db.flush()
    db.add(Officer(user_id=officer.id, badge_number="LOGIN-TEST"))
    await db.commit()
    return user, officer, admin

@pytest.mark.asyncio
async def test_1_valid_officer_credentials(client: AsyncClient, setup_users):
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login",
        data={"username": "officer@example.com", "password": "password123"}
    )
    assert response.status_code == 200
    data = response.json()
    assert data["session_id"]
    assert SESSION_COOKIE in response.cookies
    assert "password_hash" not in data.get("user", {})
    profile = data["user"]["officer_profile"]
    assert profile["badge_number"] == "LOGIN-TEST"
    assert (await client.get(f"{settings.API_V1_STR}/users/me", headers={SESSION_HEADER: data["session_id"]})).json() == data["user"]

@pytest.mark.asyncio
async def test_2_invalid_password(client: AsyncClient, setup_users):
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login",
        data={"username": "officer@example.com", "password": "wrongpassword"}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Incorrect email or password"

@pytest.mark.asyncio
async def test_3_nonexistent_user(client: AsyncClient, setup_users):
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login",
        data={"username": "nonexistent@example.com", "password": "password123"}
    )
    assert response.status_code == 400
    assert response.json()["detail"] == "Incorrect email or password"


@pytest.mark.asyncio
async def test_historical_citizen_account_cannot_sign_in(client: AsyncClient, setup_users):
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login",
        data={"username": "user@example.com", "password": "password123"},
    )
    assert response.status_code == 400
    assert SESSION_COOKIE not in response.cookies

@pytest.mark.asyncio
async def test_4_successful_token_issuance(client: AsyncClient, setup_users):
    response = await client.post(
        f"{settings.API_V1_STR}/auth/login",
        data={"username": "officer@example.com", "password": "password123"}
    )
    assert response.status_code == 200
    assert response.json()["session_id"]
    assert SESSION_COOKIE in response.cookies

@pytest.mark.asyncio
async def test_5_valid_token_authentication(client: AsyncClient, setup_users, db):
    token = await issue_fixture_session(db, "officer@example.com")
    response = await client.get(
        f"{settings.API_V1_STR}/users/me",
        headers=session_headers(token)
    )
    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "officer@example.com"
    assert "password_hash" not in data # test 13

@pytest.mark.asyncio
async def test_6_invalid_token(client: AsyncClient, setup_users):
    response = await client.get(
        f"{settings.API_V1_STR}/users/me",
        headers=session_headers("invalidtoken")
    )
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_7_expired_token(client: AsyncClient, setup_users, db):
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import update

    token = await issue_fixture_session(db, "officer@example.com")
    await db.execute(update(AuthSession).where(AuthSession.credential_hash == digest(token))
                     .values(expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)))
    response = await client.get(
        f"{settings.API_V1_STR}/users/me",
        headers=session_headers(token)
    )
    assert response.status_code == 401

@pytest.mark.asyncio
async def test_8_missing_token(client: AsyncClient, setup_users):
    response = await client.get(f"{settings.API_V1_STR}/users/me")
    assert response.status_code == 401

# For testing authorization, we need mock routes that use the role dependencies
from fastapi import APIRouter, Depends
from app.api.dependencies import require_user, require_officer, require_admin
from app.backend_api import app

auth_router = APIRouter()

@auth_router.get("/test-user")
def user_route(user=Depends(require_user)): return {"status": "ok"}

@auth_router.get("/test-officer")
def officer_route(user=Depends(require_officer)): return {"status": "ok"}

@auth_router.get("/test-admin")
def admin_route(user=Depends(require_admin)): return {"status": "ok"}

app.include_router(auth_router, prefix="/test")

@pytest.mark.asyncio
async def test_9_user_authorization(client: AsyncClient, setup_users, db):
    token = await issue_fixture_session(db, "user@example.com")
    # User can access require_user
    res = await client.get("/test/test-user", headers=session_headers(token))
    assert res.status_code == 403
    # User cannot access require_officer or require_admin
    res2 = await client.get("/test/test-officer", headers=session_headers(token))
    assert res2.status_code == 403
    res3 = await client.get("/test/test-admin", headers=session_headers(token))
    assert res3.status_code == 403

@pytest.mark.asyncio
async def test_10_officer_authorization(client: AsyncClient, setup_users, db):
    token = await issue_fixture_session(db, "officer@example.com")
    # Officer can access require_user and require_officer
    assert (await client.get("/test/test-user", headers=session_headers(token))).status_code == 200
    assert (await client.get("/test/test-officer", headers=session_headers(token))).status_code == 200
    # Officer cannot access require_admin
    assert (await client.get("/test/test-admin", headers=session_headers(token))).status_code == 403

@pytest.mark.asyncio
async def test_11_admin_authorization(client: AsyncClient, setup_users, db):
    token = await issue_fixture_session(db, "admin@example.com")
    # Admin can access all
    assert (await client.get("/test/test-user", headers=session_headers(token))).status_code == 200
    assert (await client.get("/test/test-officer", headers=session_headers(token))).status_code == 200
    assert (await client.get("/test/test-admin", headers=session_headers(token))).status_code == 200

@pytest.mark.asyncio
async def test_12_role_escalation_attempt(client: AsyncClient, setup_users, db):
    token = await issue_fixture_session(db, "officer@example.com")
    response = await client.get("/test/test-admin", headers=session_headers(token))
    assert response.status_code == 403
    assert response.json()["detail"] == "Not enough permissions"

@pytest.mark.asyncio
async def test_14_jwt_secret_not_hardcoded():
    # Verify the secret key is not any of the known insecure defaults
    insecure_defaults = {
        "hardcoded",
        "a-very-secret-key-change-in-production",
        "your-super-secret-key-for-jwt-do-not-use-in-production",
    }
    assert settings.SECRET_KEY not in insecure_defaults, (
        f"SECRET_KEY must not be an insecure default placeholder"
    )
    assert len(settings.SECRET_KEY) >= 32, "SECRET_KEY must be at least 32 characters"



@pytest.mark.asyncio
async def test_shared_cookie_cannot_switch_stale_tab_and_logout_revokes(plain_client, setup_users):
    path = settings.API_V1_STR

    async def login(email):
        response = await plain_client.post(path + "/auth/login", data={"username": email, "password": "password123"})
        assert response.status_code == 200
        assert response.headers["cache-control"] == "no-store"
        return {SESSION_HEADER: response.json()["session_id"],
                "X-CSRF-Token": response.cookies[CSRF_COOKIE]}

    headers_a = await login("officer@example.com")
    cookie_a = dict(plain_client.cookies)
    assert (await plain_client.get(path + "/users/me", headers=headers_a)).status_code == 200

    headers_b = await login("admin@example.com")
    cookie_b = dict(plain_client.cookies)
    stale = {**headers_b, SESSION_HEADER: headers_a[SESSION_HEADER]}
    assert (await plain_client.post(path + "/inspections", headers=stale, json={})).status_code == 401
    assert (await plain_client.post(path + "/auth/logout", headers=stale)).status_code == 401
    assert (await plain_client.get(path + "/users/me", headers=headers_b)).json()["role"] == "ADMIN"
    assert (await plain_client.get(path + "/users/me")).status_code == 401
    assert (await plain_client.post(path + "/auth/logout", headers={
        **headers_b, "X-CSRF-Token": headers_a["X-CSRF-Token"],
    })).status_code == 403
    assert (await plain_client.post(path + "/auth/logout", headers=headers_b)).status_code == 204
    plain_client.cookies.update(cookie_b)
    assert (await plain_client.get(path + "/users/me", headers=headers_b)).status_code == 401
    plain_client.cookies.update(cookie_a)
    assert (await plain_client.get(path + "/users/me", headers=headers_a)).status_code == 401

    old_jwt = create_access_token("officer@example.com")
    plain_client.cookies.set("access_token", old_jwt)
    assert (await plain_client.get(path + "/users/me", headers={
        **headers_a, "Authorization": f"Bearer {old_jwt}",
    })).status_code == 401


@pytest.mark.asyncio
async def test_existing_sessions_respect_live_account_changes(plain_client, setup_users, db):
    _, officer, _ = setup_users
    base = settings.API_V1_STR
    response = await plain_client.post(base + "/auth/login", data={
        "username": officer.email, "password": "password123",
    })
    headers = {SESSION_HEADER: response.json()["session_id"]}
    assert (await plain_client.get(base + "/users/me", headers=headers)).status_code == 200
    officer.role = "USER"
    await db.flush()
    assert (await plain_client.get(base + "/users/me", headers=headers)).status_code == 403
    officer.role = "OFFICER"
    officer.is_active = False
    await db.flush()
    assert (await plain_client.get(base + "/users/me", headers=headers)).status_code == 401


@pytest.mark.asyncio
async def test_repeated_wrong_passwords_are_slowed_but_never_locked_out(client: AsyncClient, setup_test_users):
    from app.services import login_throttle

    async def attempt(email):
        return await client.post("/api/v1/auth/login", data={"username": email, "password": "wrong"})

    for _ in range(login_throttle.FREE_ATTEMPTS):
        assert (await attempt("officer@example.com")).status_code == 400
    slowed = await attempt("OFFICER@example.com")
    assert slowed.status_code == 429 and int(slowed.headers["Retry-After"]) >= 1
    assert (await attempt("user@example.com")).status_code == 400  # another account is unaffected
    login_throttle.reset()
    for _ in range(200):
        login_throttle.record_failure("officer@example.com", now=0.0)
    assert login_throttle.seconds_to_wait("officer@example.com", now=0.0) == login_throttle.MAX_WAIT_SECONDS
    assert login_throttle.seconds_to_wait("officer@example.com", now=31.0) == 0

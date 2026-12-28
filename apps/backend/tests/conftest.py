from http.cookies import SimpleCookie

import pytest
from typing import AsyncGenerator
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from app.backend_api import app
from app.core.config import settings
from app.db.session import get_db
import uuid
from app.models.user import User
from app.models.officer import Officer
from app.core.security import get_password_hash
from app.repositories.user_repository import get_user_by_email
from app.services import login_throttle
from app.services.session_service import CSRF_COOKIE, SESSION_COOKIE, SESSION_HEADER, new_session

_fixture_bindings: dict[str, tuple[str, str]] = {}


def session_headers(token: str) -> dict[str, str]:
    """Send a fixture session for one request without changing the client jar."""
    cookie = SimpleCookie()
    cookie[SESSION_COOKIE] = token
    return {"Cookie": cookie[SESSION_COOKIE].OutputString()}


async def issue_fixture_session(db, email):
    user = await get_user_by_email(db, email)
    session, secret, csrf = new_session(user.id, "test")
    db.add(session)
    await db.flush()
    _fixture_bindings[secret] = (str(session.id), csrf)
    return secret


async def bind_fixture_session(request):
    cookies = SimpleCookie(request.headers.get("cookie", ""))
    auth = cookies.get(SESSION_COOKIE)
    if auth and auth.value in _fixture_bindings:
        binding, csrf = _fixture_bindings[auth.value]
        request.headers.setdefault(SESSION_HEADER, binding)
        request.headers.setdefault("X-CSRF-Token", csrf)
        cookies[CSRF_COOKIE] = csrf
        request.headers["cookie"] = "; ".join(item.OutputString() for item in cookies.values())


@pytest.fixture(autouse=True)
def reset_login_throttle():
    login_throttle.reset()


@pytest.fixture(scope="function")
async def db() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine(settings.SQLALCHEMY_DATABASE_URI, pool_pre_ping=True)
    TestingSessionLocal = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    
    async with engine.begin() as conn:
        await conn.begin_nested()
        async_session = TestingSessionLocal(bind=conn)
        yield async_session
        await async_session.close()
        await conn.rollback()
        
    await engine.dispose()

@pytest.fixture(scope="function")
async def plain_client(db: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db
    
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
        
    app.dependency_overrides.clear()

@pytest.fixture
async def client(plain_client):
    plain_client.event_hooks["request"].append(bind_fixture_session)
    yield plain_client
    _fixture_bindings.clear()


@pytest.fixture
async def setup_test_users(db: AsyncSession):
    user_id = uuid.uuid4()
    officer_id = uuid.uuid4()
    officer_profile_id = uuid.uuid4()
    
    user = User(id=user_id, name="Test User", email="user@example.com", password_hash=get_password_hash("test"), role="USER", is_active=True)
    officer_user = User(id=officer_id, name="Test Officer", email="officer@example.com", password_hash=get_password_hash("test"), role="OFFICER", is_active=True)
    
    db.add_all([user, officer_user])
    await db.commit()
    await db.refresh(officer_user)
    
    officer_profile = Officer(id=officer_profile_id, user_id=officer_user.id, badge_number="BADGE001")
    db.add(officer_profile)
    await db.commit()
    
    return {
        "user": user,
        "officer": officer_user,
        "officer_profile": officer_profile,
        "user_token": await issue_fixture_session(db, user.email),
        "officer_token": await issue_fixture_session(db, officer_user.email)
    }

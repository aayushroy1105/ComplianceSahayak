import pytest
from sqlalchemy.engine import make_url
from app.core.config import Settings
from app.models import Base


def test_database_uris_encode_reserved_password_characters():
    password = "fixture:p@ss/%?#"
    config = Settings(_env_file=None, POSTGRES_PASSWORD=password, POSTGRES_SERVER="db.example.test")
    assert all(make_url(uri).password == password and make_url(uri).host == "db.example.test"
               for uri in (config.SQLALCHEMY_DATABASE_URI, config.SYNC_SQLALCHEMY_DATABASE_URI))

# We are testing if metadata is complete and can generate tables
# NOTE: This test might fail if PostgreSQL is not available locally without a password.
@pytest.mark.asyncio
async def test_metadata_tables():
    assert "users" in Base.metadata.tables
    assert "inspections" in Base.metadata.tables
    assert "evidence" in Base.metadata.tables
    assert "violations" in Base.metadata.tables
    assert "enforcement_notices" in Base.metadata.tables
    assert {"declaration_revisions", "inspection_assessments", "officer_decisions", "extraction_attempts"} <= Base.metadata.tables.keys()
    assert "legal_ruleset" in Base.metadata.tables
    assert "remediation_assessments" in Base.metadata.tables
    assert {"legal_corpus_releases", "legal_corpus_artifacts", "legal_corpus_members", "legal_corpus_records",
            "legal_corpus_edges", "legal_corpus_record_artifacts", "legal_corpus_review_events"} <= Base.metadata.tables.keys()
    assert "auth_sessions" in Base.metadata.tables
    assert len(Base.metadata.tables) == 29


def test_production_settings_fail_closed_without_echoing_configuration():
    with pytest.raises(ValueError):  # empty secrets are refused outright
        Settings(_env_file=None, SECRET_KEY="")
    invalid = Settings(_env_file=None, SECRET_KEY="short", POSTGRES_PASSWORD="isolated-fixture")
    with pytest.raises(RuntimeError, match="Configure a unique production SECRET_KEY"):
        invalid.validate_production()
    valid = Settings(_env_file=None, SECRET_KEY="fixture-" * 5, POSTGRES_PASSWORD="isolated-fixture",
                     BACKEND_CORS_ORIGINS=["https://officer.example.com"], DEBUG=False, MOCK_AI=False)
    valid.validate_production()
    valid.BACKEND_CORS_ORIGINS = ["http://officer.example.com"]
    with pytest.raises(RuntimeError, match="Configure exact HTTPS frontend origins"):
        valid.validate_production()


@pytest.mark.asyncio
async def test_readiness_reports_dependency_state(client, monkeypatch):
    from unittest.mock import AsyncMock
    from app.clients.ai_client import AIServiceClient

    assert (await client.get("/api/v1/health")).json() == {"status": "alive"}
    probe = AsyncMock(side_effect=[False, True])
    monkeypatch.setattr(AIServiceClient, "health_check", probe)
    assert (await client.get("/api/v1/ready")).status_code == 503
    assert (await client.get("/api/v1/ready")).json() == {"status": "ready"}


def test_secrets_have_no_built_in_default(monkeypatch):
    for name in ("SECRET_KEY", "POSTGRES_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValueError):
        Settings(_env_file=None)

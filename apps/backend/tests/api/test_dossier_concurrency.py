import asyncio
from io import BytesIO
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.config import settings
from conftest import bind_fixture_session, issue_fixture_session
from app.db.session import get_db
from app.backend_api import app
from app.models import Base, Officer, User
from app.models.workflow import LegalRuleset
from app.services.legal_ruleset import BUNDLED_VERSION, activate_ruleset
from app.services.storage_service import storage_service


@pytest.fixture
async def isolated_dossiers(monkeypatch, tmp_path):
    schema = f"dossier_test_{uuid4().hex}"
    base = create_async_engine(settings.SQLALCHEMY_DATABASE_URI)
    async with base.begin() as connection:
        await connection.execute(text(f"CREATE SCHEMA {schema}"))
    engine = create_async_engine(settings.SQLALCHEMY_DATABASE_URI,
                                 connect_args={"server_settings": {"search_path": schema}})
    session = async_sessionmaker(engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "UPLOAD_DIR", str(tmp_path))
    monkeypatch.setattr(storage_service, "upload_dir", tmp_path)
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        async with session.begin() as db:
            db.add(LegalRuleset(id=1, version=BUNDLED_VERSION, activated_versions=[BUNDLED_VERSION]))
            for email in ("first@audit.test", "second@audit.test"):
                officer = User(name="Audit fixture", email=email, role="OFFICER", password_hash="unused")
                db.add(officer)
                await db.flush()
                db.add(Officer(user_id=officer.id))
            db.add(User(name="Audit administrator", email="admin@audit.test", role="ADMIN", password_hash="unused"))
        async with session.begin() as db:
            tokens = {email: await issue_fixture_session(db, email) for email in
                      ("first@audit.test", "second@audit.test", "admin@audit.test")}
        yield session, tokens
    finally:
        app.dependency_overrides.pop(get_db, None)
        await engine.dispose()
        async with base.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA {schema} CASCADE"))
        await base.dispose()


def officer_client(tokens, email="first@audit.test"):
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test",
                       cookies={"officer_session": tokens[email]},
                       event_hooks={"request": [bind_fixture_session]})


@pytest.mark.asyncio
async def test_decision_order_uses_mutation_order_and_rejects_stale_sequence(isolated_dossiers):
    from fastapi import Request

    started, release = asyncio.Event(), asyncio.Event()

    async def override(request: Request):
        async with isolated_dossiers[0]() as db:
            if request.headers.get("x-test-lane") == "early":
                await db.execute(text("SELECT 1"))
                started.set()
                await release.wait()
            yield db

    app.dependency_overrides[get_db] = override
    async with officer_client(isolated_dossiers[1]) as client:
        created = await client.post("/api/v1/inspections", json={})
        path = "/api/v1/inspections/" + created.json()["id"]
        assert (await client.post(path + "/assess", json={"revision": 0, "evidence_revision": 0})).status_code == 204
        state = (await client.get(path + "/workflow")).json()
        body = {"revision": state["revision"], "evidence_revision": 0,
                "assessment_id": state["current_assessment_id"]}
        delayed = asyncio.create_task(client.post(path + "/decisions", json={**body, "outcome": "INCONCLUSIVE"},
                                                  headers={"X-Test-Lane": "early"}))
        try:
            await asyncio.wait_for(started.wait(), 5)
            first = await client.post(path + "/decisions", json={**body, "expected_sequence": 0,
                                                                "outcome": "COMPLIANT", "reason": "EVIDENCE"})
            assert first.status_code == 204
        finally:
            release.set()
            last = await delayed
        assert last.status_code == 204
        assert (await client.post(path + "/decisions", json={**body, "expected_sequence": 1,
                                                             "outcome": "INCONCLUSIVE"})).status_code == 409
        state = (await client.get(path + "/workflow")).json()
        assert [record["sequence"] for record in state["decisions"]] == [2, 1]
        assert state["decisions"][0]["outcome"] == "INCONCLUSIVE"
        assert state["decisions"][0]["id"] == state["current_decision_id"]
        assert state["audit"][-1]["details"]["previous_decision"] == state["decisions"][1]["id"]
        document = await client.get(path + "/report/download")
        assert "Officer decision: INCONCLUSIVE" in document.text
        assert "Approved legal scope is incomplete. Counts cover recorded findings only." in document.text


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["upload", "lock_unlock", "reassign", "newer_success"])
async def test_remote_ocr_releases_row_lock_and_rejects_obsolete_results(
    isolated_dossiers, mutation, monkeypatch,
):
    from app.api.routes.inspections import ai_client_instance

    async def override():
        async with isolated_dossiers[0]() as db:
            yield db

    app.dependency_overrides[get_db] = override
    started, release = asyncio.Event(), asyncio.Event()

    async def delayed_extract(**kwargs):
        if not started.is_set():
            started.set()
            await release.wait()
        return ai_client_instance._generate_mock_response(kwargs["scan_id"])

    monkeypatch.setattr(ai_client_instance, "analyze", delayed_extract)
    photo = BytesIO()
    Image.new("RGB", (10, 10)).save(photo, format="JPEG")
    files = {"image": ("photo.jpg", photo.getvalue(), "image/jpeg")}
    base = "/api/v1/inspections"
    async with officer_client(isolated_dossiers[1]) as owner, officer_client(isolated_dossiers[1], "second@audit.test") as other:
        created = await owner.post(base, json={})
        identifier = created.json()["id"]
        path = f"{base}/{identifier}"
        assert (await owner.post(path + "/images", files=files)).status_code == 201
        assert (await owner.post(path + "/assess", json={"revision": 0, "evidence_revision": 1})).status_code == 204
        view = (await owner.get(path + "/workflow")).json()
        assert (await owner.post(path + "/decisions", json={"revision": view["revision"],
            "assessment_id": view["current_assessment_id"], "outcome": "INCONCLUSIVE"})).status_code == 204
        view = (await owner.get(path + "/workflow")).json()
        lock = {"assessment_id":view["current_assessment_id"], "decision_id":view["current_decision_id"],
                "acknowledge_inconclusive":True}
        pending = asyncio.create_task(owner.post(path + "/extract"))
        try:
            await asyncio.wait_for(started.wait(), 5)
            payload = {"identifier": identifier, "reason": "Concurrency fixture"}
            unlock = await asyncio.wait_for(other.post(base + "/unlock", json=payload), 5)
            assert unlock.status_code == 204 and not unlock.content
            if mutation == "upload":
                changed = BytesIO()
                Image.new("RGB", (12, 10)).save(changed, format="JPEG")
                assert (await asyncio.wait_for(owner.post(path + "/images",
                    files={"image": ("fresh.jpg", changed.getvalue(), "image/jpeg")}), 5)).status_code == 201
            elif mutation == "lock_unlock":
                assert (await asyncio.wait_for(owner.post(path + "/lock", json=lock), 5)).status_code == 204
                assert (await asyncio.wait_for(owner.post(base + "/unlock", json=payload), 5)).status_code == 204
            elif mutation == "newer_success":
                assert (await asyncio.wait_for(owner.post(path + "/extract"), 5)).status_code == 200
            else:
                async with isolated_dossiers[0]() as db:
                    target = await db.scalar(select(Officer.id).join(User).where(User.email == "second@audit.test"))
                async with officer_client(isolated_dossiers[1], "admin@audit.test") as admin:
                    response = await asyncio.wait_for(admin.post(path + "/reassign", json={
                        "officer_id": str(target), "reason": "Transfer during extraction",
                    }), 5)
                    assert response.status_code == 204
            if mutation != "reassign":
                assert (await other.get(path + "/workflow")).status_code == 404
        finally:
            release.set()
            result = await pending
        assert result.status_code == (404 if mutation == "reassign" else 409)
        assignee = other if mutation == "reassign" else owner
        workflow = (await assignee.get(path + "/workflow")).json()
        assert workflow["revision"] == (2 if mutation == "newer_success" else 1)
        assert workflow["attempts"][0]["status"] == "STALE"
        if mutation == "newer_success":
            assert workflow["attempts"][1]["status"] == "SUCCESS"


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["edit", "decision", "archive", "upload", "replace", "reassess", "lock"])
async def test_lock_and_mutation_cannot_both_publish(isolated_dossiers, mutation):
    async def override():
        async with isolated_dossiers[0]() as db:
            yield db

    app.dependency_overrides[get_db] = override
    base = "/api/v1/inspections"
    async with officer_client(isolated_dossiers[1]) as client:
        created = await client.post(base, json={})
        path = base + "/" + created.json()["id"]
        photo = BytesIO()
        Image.new("RGB", (10, 10)).save(photo, format="JPEG")
        uploaded = await client.post(path + "/images", files={"image": ("photo.jpg", photo.getvalue(), "image/jpeg")})
        image = uploaded.json()["id"]
        assert (await client.post(path + "/assess", json={"revision": 0})).status_code == 204
        view = (await client.get(path + "/workflow")).json()
        decision = {"revision": view["revision"], "assessment_id": view["current_assessment_id"], "outcome": "INCONCLUSIVE"}
        assert (await client.post(path + "/decisions", json=decision)).status_code == 204
        view = (await client.get(path + "/workflow")).json()
        lock = {"assessment_id": view["current_assessment_id"], "decision_id": view["current_decision_id"],
                "acknowledge_inconclusive": True}
        if mutation == "edit":
            change = client.patch(path + "/declarations", json={"revision": view["revision"], "field": "MRP", "value": "15"})
        elif mutation == "decision":
            change = client.post(path + "/decisions", json={**decision, "outcome": "COMPLIANT", "reason": "EVIDENCE"})
        elif mutation == "archive":
            change = client.post(path + f"/images/{image}/archive", json={"reason": "Wrong image"})
        elif mutation in {"upload", "replace"}:
            second = BytesIO()
            Image.new("RGB", (20, 10)).save(second, format="JPEG")
            target = path + (f"/images/{image}/replace" if mutation == "replace" else "/images")
            change = client.post(target, files={"image": ("second.jpg", second.getvalue(), "image/jpeg")},
                                 data={"reason": "Better image"} if mutation == "replace" else None)
        elif mutation == "lock":
            change = client.patch(path + "/review-status", json={"status": "LOCKED", **lock})
        else:
            change = client.post(path + "/reassess", json={"revision": view["revision"]})
        results = await asyncio.gather(client.post(path + "/lock", json=lock), change)
        assert sorted(response.status_code for response in results) == (
            [201, 409] if mutation in {"upload", "replace"} and results[1].status_code == 201
            else [200, 409] if mutation == "lock" and results[1].status_code == 200 else [204, 409]
        )
        if mutation == "reassess":
            assert [response.status_code for response in results] == [204, 409]
        final = (await client.get(path + "/workflow")).json()
        assert final["locked"] == (results[0].status_code == 204 or mutation == "lock")
        if final["locked"]:
            assert final["current_decision_id"] == lock["decision_id"]
            assert [event["event"] for event in final["audit"]][-2:] == ["INCONCLUSIVE_ACKNOWLEDGED", "LOCKED"]
            assert sum(event["event"] == "LOCKED" for event in final["audit"]) == 1


@pytest.mark.asyncio
async def test_ruleset_activation_serializes_with_lock_and_requires_new_decision(isolated_dossiers, monkeypatch):
    from app.api.routes import workflow

    async def override():
        async with isolated_dossiers[0]() as db:
            yield db

    app.dependency_overrides[get_db] = override
    async with officer_client(isolated_dossiers[1]) as client:
        base = "/api/v1/inspections"
        path = base + "/" + (await client.post(base, json={})).json()["id"]

        async def state():
            return (await client.get(path + "/workflow")).json()

        assert (await client.post(path + "/assess", json={"revision": 0})).status_code == 204
        original = await state()
        old_decision = {"revision": original["revision"], "assessment_id": original["current_assessment_id"],
                        "outcome": "INCONCLUSIVE"}
        assert (await client.post(path + "/decisions", json=old_decision)).status_code == 204
        before = await state()
        old_lock = {"assessment_id": before["current_assessment_id"], "decision_id": before["current_decision_id"],
                    "acknowledge_inconclusive": True}

        version = "Phase 4 fixture version B"
        async with isolated_dossiers[0]() as db:
            assert await activate_ruleset(db, version)
            pending = asyncio.create_task(client.post(path + "/lock", json=old_lock))
            await asyncio.sleep(0.05)
            assert not pending.done()
            await db.commit()
        assert (await asyncio.wait_for(pending, 5)).status_code == 409
        assert (await client.patch(path + "/review-status", json={"status": "LOCKED", **old_lock})).status_code == 409
        stale = await state()
        assert stale["audit"] == before["audit"] and not stale["locked"]
        assert stale["active_legal_version"] == version and stale["assessment_state"] == "STALE"
        assert stale["current_assessment_id"] is stale["current_decision_id"] is None
        assert stale["assessments"][0]["result"]["legal_version"] == BUNDLED_VERSION
        assert not stale["decisions"][0]["current"]
        assert (await client.post(path + "/decisions", json=old_decision)).status_code == 409
        revisions = {"revision": before["revision"], "evidence_revision": before["evidence_revision"]}
        assert (await client.post(path + "/reassess", json=revisions)).status_code == 503
        monkeypatch.setattr(workflow, "BUNDLED_VERSION", version)
        monkeypatch.setattr(workflow, "SUPPORTED_VERSIONS", workflow.SUPPORTED_VERSIONS | {version})
        assert (await client.post(path + "/reassess", json=revisions)).status_code == 204
        fresh = await state()
        assert fresh["revision"] == before["revision"] and fresh["evidence_revision"] == before["evidence_revision"]
        assert len(fresh["assessments"]) == 2 and fresh["lock_requirement"] == "DECISION_MISSING"
        assert (await client.post(path + "/lock", json=old_lock)).status_code == 409
        assert (await client.post(path + "/decisions", json={**old_decision,
            "assessment_id": fresh["current_assessment_id"]})).status_code == 204
        fresh = await state()
        exact = {"assessment_id": fresh["current_assessment_id"], "decision_id": fresh["current_decision_id"],
                 "acknowledge_inconclusive": True}
        assert (await client.post(path + "/lock", json={**exact, "decision_id": old_lock["decision_id"]})).status_code == 409
        assert (await client.patch(path + "/review-status", json={"status": "LOCKED", **exact})).status_code == 200
        assert (await state())["audit"][-2]["details"]["legal_version"] == version

@pytest.mark.asyncio
async def test_unlock_assignment_and_concurrent_uuid_and_code(isolated_dossiers):
    from uuid import UUID
    from app.models.inspection import Inspection

    async def override():
        async with isolated_dossiers[0]() as db:
            yield db

    app.dependency_overrides[get_db] = override
    base = "/api/v1/inspections"
    async with officer_client(isolated_dossiers[1]) as owner, officer_client(isolated_dossiers[1], "second@audit.test") as other:
        created = (await owner.post(base, json={})).json()
        identifier = created["id"]
        path = f"{base}/{identifier}"
        assert (await owner.post(path + "/assess", json={"revision": 0})).status_code == 204
        view = (await owner.get(path + "/workflow")).json()
        assert view["assessments"][0]["result"]["assessment_coverage"]["counts"]["INCONCLUSIVE"] > 0
        assert (await owner.post(path + "/decisions", json={"revision": view["revision"],
            "assessment_id": view["current_assessment_id"], "outcome": "INCONCLUSIVE"})).status_code == 204
        decision_view = (await owner.get(path + "/workflow")).json()
        lock = {"assessment_id": decision_view["current_assessment_id"],
                "decision_id": decision_view["current_decision_id"], "acknowledge_inconclusive": True}
        assert (await owner.post(path + "/lock", json=lock)).status_code == 204
        before = (await owner.get(path + "/workflow")).json()
        async with isolated_dossiers[0]() as db:
            row = await db.get(Inspection, UUID(identifier))
            code, generation, assignee = row.inspection_code, row.dossier_generation, row.officer_id
        async def unlock(client, value, reason="Fixture correction"):
            return await client.post(base + "/unlock", json={"identifier": value, "reason": reason})

        for value in (identifier, code, str(uuid4())):
            response = await unlock(other, value)
            assert response.status_code == 204 and not response.content
        for reason in ("", "   "):
            assert (await unlock(owner, identifier, reason)).status_code == 422
        assert (await owner.get(path + "/workflow")).json() == before
        assert (await other.get(path + "/workflow")).status_code == 404
        async with isolated_dossiers[0]() as db:
            assert (await db.get(Inspection, UUID(identifier))).dossier_generation == generation

        for values in ((identifier, code), (code,)):
            responses = await asyncio.wait_for(asyncio.gather(
                *(unlock(owner, value, " Fixture correction ") for value in values)), timeout=10)
            assert all(response.status_code == 204 and not response.content for response in responses)
            view = (await owner.get(path + "/workflow")).json()
            assert not view["locked"]
            assert view["assessments"] == before["assessments"]
            assert view["decisions"] == before["decisions"]
            assert view["assessment_state"] == before["assessment_state"]
            event, = [item for item in view["audit"] if item["event"] == "UNLOCKED"]
            assert event["details"]["reason"] == "Fixture correction"
            assert event["details"]["previous"] == "LOCKED"
            async with isolated_dossiers[0]() as db:
                row = await db.get(Inspection, UUID(identifier))
                actor = await db.scalar(select(User.id).where(User.email == "first@audit.test"))
                assert event["actor"] == str(actor)
                assert event["details"]["new"] == row.review_status
                assert (row.dossier_generation, row.officer_id) == (generation + 1, assignee)
        assert (await owner.post(path + "/lock", json=lock)).status_code == 204
        assert (await unlock(owner, code)).status_code == 204
        assert not (await owner.get(path + "/workflow")).json()["locked"]

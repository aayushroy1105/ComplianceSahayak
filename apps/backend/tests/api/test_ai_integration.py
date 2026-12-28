import builtins
import os
import uuid
import pytest
from fastapi import HTTPException
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from unittest.mock import patch, AsyncMock
from uuid import UUID

from app.core.config import settings
from app.core.security import get_password_hash
from conftest import issue_fixture_session, session_headers
from app.models.user import User
from app.models.officer import Officer
from app.models.inspection import Inspection
from app.models.inspection_image import InspectionImage
from app.models.audit_log import AuditLog
from app.models.declaration import Declaration
from app.models.violation import Violation
from app.models.evidence import Evidence
from app.models.corrective_action import CorrectiveAction
from app.clients.ai_client import AIServiceClient
from app.services.analysis_service import process_inspection_analysis
import io
from PIL import Image

def create_dummy_image(format="JPEG", size=(10, 10)) -> bytes:
    img = Image.new('RGB', size, color='red')
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format=format)
    return img_byte_arr.getvalue()

@pytest.fixture
async def mock_ai_client():
    client = AIServiceClient(mock_mode=True)
    with patch("app.api.routes.inspections.ai_client_instance", client) as mocked:
        yield mocked

@pytest.fixture
async def sample_inspection_with_image(client: AsyncClient, setup_test_users, db: AsyncSession):
    token = setup_test_users["officer_token"]
    res = await client.post(f"{settings.API_V1_STR}/inspections", headers=session_headers(token), json={"latitude": 10.0, "longitude": 10.0})
    inspection_id = res.json()["id"]
    
    # Upload image
    image_bytes = create_dummy_image()
    files = {'image': ('test.jpg', image_bytes, 'image/jpeg')}
    data = {'image_type': 'FRONT'}
    img_res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/images",
        headers=session_headers(token),
        data=data,
        files=files
    )
    assert img_res.status_code == 201
    return inspection_id

@pytest.mark.asyncio
async def test_extraction_ignores_premature_compliant_verdict(client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client):
    token = setup_test_users["officer_token"]
    
    # Customize mock response
    mock_response = mock_ai_client._generate_mock_response("test")
    mock_response.compliance.status = "COMPLIANT"
    mock_response.violations = []
    mock_response.corrective_actions = []
    
    with patch.object(mock_ai_client, 'analyze', new_callable=AsyncMock, return_value=mock_response):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res.status_code == 200
        data = res.json()
        assert data["compliance_status"] is None
        assert data["processing_status"] == "COMPLETED"

@pytest.mark.asyncio
async def test_extraction_persists_ocr_and_ignores_premature_findings(client: AsyncClient, setup_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client):
    token = setup_test_users["officer_token"]
    
    # Default mock is NON_COMPLIANT
    mock_response = mock_ai_client._generate_mock_response("test")
    with patch.object(mock_ai_client, 'analyze', new_callable=AsyncMock, return_value=mock_response):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res.status_code == 200
        
        # Check database persistence
        v_res = await db.execute(select(Violation).where(Violation.inspection_id == sample_inspection_with_image))
        violations = v_res.scalars().all()
        assert violations == []
        
        c_res = await db.execute(select(CorrectiveAction).where(CorrectiveAction.inspection_id == sample_inspection_with_image))
        corrective_actions = c_res.scalars().all()
        assert corrective_actions == []
        
        d_res = await db.execute(select(Declaration).where(Declaration.inspection_id == sample_inspection_with_image))
        declarations = d_res.scalars().all()
        assert len(declarations) > 0
        
        e_res = await db.execute(select(Evidence).where(Evidence.inspection_id == sample_inspection_with_image))
        evidence = e_res.scalars().all()
        assert len(evidence) > 0

@pytest.mark.asyncio
async def test_extraction_keeps_earlier_findings_and_their_evidence(
    client: AsyncClient, setup_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    from app.models.legal_reference import LegalReference

    ident = uuid.UUID(sample_inspection_with_image)
    violation = Violation(inspection_id=ident, violation_code="OLD", rule_id="LM-1", description="Earlier finding")
    db.add(violation)
    await db.flush()
    db.add_all([
        CorrectiveAction(inspection_id=ident, violation_id=violation.id, violation_reference="OLD", action_text="Fix",
                         status="GENERATED"),
        LegalReference(inspection_id=ident, violation_id=violation.id, rule_id="LM-1"),
        Evidence(inspection_id=ident, violation_id=violation.id, evidence_id_ai="OLD", evidence_type="OCR_TEXT"),
    ])
    await db.commit()
    for _ in range(2):
        response = await client.post(f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/extract",
                                     headers=session_headers(setup_test_users["officer_token"]))
        assert response.status_code == 200
    for model in (Violation, CorrectiveAction, LegalReference):
        assert len((await db.scalars(select(model).where(model.inspection_id == ident))).all()) == 1
    kept = (await db.scalars(select(Evidence).where(Evidence.inspection_id == ident,
                                                    Evidence.violation_id == violation.id))).all()
    assert len(kept) == 1


@pytest.mark.asyncio
async def test_analyze_ai_error(client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client, db: AsyncSession):
    token = setup_test_users["officer_token"]
    
    with patch.object(mock_ai_client, 'analyze', new_callable=AsyncMock, side_effect=Exception("Simulated AI Failure")):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res.status_code == 502
        
        # DB status should be FAILED
        insp_res = await db.execute(select(Inspection).where(Inspection.id == sample_inspection_with_image))
        insp = insp_res.scalars().first()
        assert insp.processing_status == "FAILED"

@pytest.mark.asyncio
async def test_extraction_does_not_depend_on_llm(client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client, db: AsyncSession):
    token = setup_test_users["officer_token"]
    
    # Mock LLM failure scenario
    mock_response = mock_ai_client._generate_mock_response("test")
    mock_response.compliance.status = "NON_COMPLIANT"
    mock_response.corrective_actions = []
    mock_response.review_required = True
    mock_response.model_info.llm_version = "ERROR_TIMEOUT"
    
    with patch.object(mock_ai_client, 'analyze', new_callable=AsyncMock, return_value=mock_response):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res.status_code == 200
        
        insp_res = await db.execute(select(Inspection).where(Inspection.id == sample_inspection_with_image))
        insp = insp_res.scalars().first()
        
        assert insp.compliance_status is None
        assert insp.review_status == "PENDING"
        assert insp.llm_version == "ERROR_TIMEOUT"

@pytest.mark.asyncio
async def test_analyze_idempotency_cleans_up(client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client, db: AsyncSession):
    token = setup_test_users["officer_token"]
    
    mock_response = mock_ai_client._generate_mock_response("test")
    
    with patch.object(mock_ai_client, 'analyze', new_callable=AsyncMock, return_value=mock_response):
        # Run first time
        res1 = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res1.status_code == 200
        
        # Count declarations
        d_res1 = await db.execute(select(Declaration).where(Declaration.inspection_id == sample_inspection_with_image))
        initial_count = len(d_res1.scalars().all())
        assert initial_count > 0
        
        # Run second time
        res2 = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res2.status_code == 200
        
        # Count should remain same (replaced)
        d_res2 = await db.execute(select(Declaration).where(Declaration.inspection_id == sample_inspection_with_image))
        final_count = len(d_res2.scalars().all())
        assert final_count == initial_count

@pytest.mark.asyncio
async def test_analyze_audit_logs(client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client, db: AsyncSession):
    token = setup_test_users["officer_token"]
    
    mock_response = mock_ai_client._generate_mock_response("test")
    with patch.object(mock_ai_client, 'analyze', new_callable=AsyncMock, return_value=mock_response):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token)
        )
        assert res.status_code == 200
        
        a_res = await db.execute(select(AuditLog).where(AuditLog.inspection_id == sample_inspection_with_image, AuditLog.action == "OCR_COMPLETED"))
        audit = a_res.scalars().first()
        assert audit is not None
        assert audit.metadata_col["image_count"] == 1


@pytest.fixture
async def additional_test_users(db: AsyncSession):
    user_b = User(
        id=uuid.uuid4(),
        name="Other Officer",
        email="other_user@example.com",
        password_hash=get_password_hash("test"),
        role="OFFICER",
        is_active=True,
    )
    admin = User(
        id=uuid.uuid4(),
        name="Admin User",
        email="admin_analysis@example.com",
        password_hash=get_password_hash("test"),
        role="ADMIN",
        is_active=True,
    )
    db.add_all([user_b, admin])
    await db.flush()
    db.add(Officer(user_id=user_b.id, badge_number="BADGE-OTHER"))
    await db.commit()
    await db.refresh(user_b, ["officer_profile"])
    return {
        "user_b": user_b,
        "user_b_token": await issue_fixture_session(db, user_b.email),
        "admin": admin,
        "admin_token": await issue_fixture_session(db, admin.email),
    }


@pytest.mark.asyncio
async def test_analyze_owner_by_inspection_code(
    client: AsyncClient, setup_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    token = setup_test_users["officer_token"]
    insp_res = await db.execute(select(Inspection).where(Inspection.id == sample_inspection_with_image))
    inspection = insp_res.scalars().first()

    mock_response = mock_ai_client._generate_mock_response(inspection.inspection_code)
    mock_response.compliance.status = "COMPLIANT"
    mock_response.violations = []
    mock_response.corrective_actions = []

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, return_value=mock_response):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{inspection.inspection_code}/analyze",
            headers=session_headers(token),
        )
        assert res.status_code == 200
        data = res.json()
        assert data["id"] == sample_inspection_with_image
        assert data["processing_status"] == "COMPLETED"
        assert data["compliance_status"] is None


@pytest.mark.asyncio
async def test_analyze_denied_for_other_user_no_side_effects(
    client: AsyncClient, setup_test_users, additional_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    other_token = additional_test_users["user_b_token"]
    insp_res = await db.execute(select(Inspection).where(Inspection.id == sample_inspection_with_image))
    inspection = insp_res.scalars().first()
    img_res = await db.execute(select(InspectionImage).where(InspectionImage.inspection_id == inspection.id))
    image = img_res.scalars().first()
    image_basename = os.path.basename(image.storage_path)

    opened_files = []
    real_open = builtins.open

    def tracking_open(file, *args, **kwargs):
        if image_basename in str(file):
            opened_files.append(str(file))
        return real_open(file, *args, **kwargs)

    with (
        patch.object(mock_ai_client, "health_check", new_callable=AsyncMock) as mock_health,
        patch.object(mock_ai_client, "analyze", new_callable=AsyncMock) as mock_analyze,
        patch("builtins.open", side_effect=tracking_open),
    ):
        for identifier in (sample_inspection_with_image, inspection.inspection_code):
            res = await client.post(
                f"{settings.API_V1_STR}/inspections/{identifier}/analyze",
                headers=session_headers(other_token),
            )
            assert res.status_code == 404

        mock_health.assert_not_awaited()
        mock_analyze.assert_not_awaited()
        assert opened_files == []

    await db.refresh(inspection)
    assert inspection.processing_status == "PENDING"

    audit_res = await db.execute(
        select(AuditLog).where(
            AuditLog.inspection_id == inspection.id,
            AuditLog.action.in_(["OCR_COMPLETED", "OCR_FAILED"]),
        )
    )
    assert audit_res.scalars().all() == []


@pytest.mark.asyncio
async def test_analyze_frontend_supplied_user_id_ignored(
    client: AsyncClient, setup_test_users, additional_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    owner_id = str(setup_test_users["officer"].id)
    other_token = additional_test_users["user_b_token"]

    with (
        patch.object(mock_ai_client, "health_check", new_callable=AsyncMock) as mock_health,
        patch.object(mock_ai_client, "analyze", new_callable=AsyncMock) as mock_analyze,
    ):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze?user_id={owner_id}",
            headers={**session_headers(other_token), "X-User-Id": owner_id},
            json={"user_id": owner_id},
        )
        assert res.status_code == 404
        mock_health.assert_not_awaited()
        mock_analyze.assert_not_awaited()

    insp_res = await db.execute(
        select(Inspection)
        .where(Inspection.id == sample_inspection_with_image)
        .execution_options(populate_existing=True)
    )
    assert insp_res.scalars().first().processing_status == "PENDING"


@pytest.mark.asyncio
async def test_analyze_unauthenticated_rejected(
    client: AsyncClient, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    with (
        patch.object(mock_ai_client, "health_check", new_callable=AsyncMock) as mock_health,
        patch.object(mock_ai_client, "analyze", new_callable=AsyncMock) as mock_analyze,
    ):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze"
        )
        assert res.status_code == 401
        mock_health.assert_not_awaited()
        mock_analyze.assert_not_awaited()

    insp_res = await db.execute(
        select(Inspection)
        .where(Inspection.id == sample_inspection_with_image)
        .execution_options(populate_existing=True)
    )
    assert insp_res.scalars().first().processing_status == "PENDING"


@pytest.mark.asyncio
async def test_process_inspection_analysis_service_enforces_ownership(
    additional_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    other_user = additional_test_users["user_b"]

    with (
        patch.object(mock_ai_client, "health_check", new_callable=AsyncMock) as mock_health,
        patch.object(mock_ai_client, "analyze", new_callable=AsyncMock) as mock_analyze,
    ):
        with pytest.raises(HTTPException) as exc_info:
            await process_inspection_analysis(
                db=db,
                inspection_id=UUID(sample_inspection_with_image),
                current_user=other_user,
                ai_client=mock_ai_client,
            )
        assert exc_info.value.status_code == 404
        mock_health.assert_not_awaited()
        mock_analyze.assert_not_awaited()

    insp_res = await db.execute(
        select(Inspection)
        .where(Inspection.id == sample_inspection_with_image)
        .execution_options(populate_existing=True)
    )
    assert insp_res.scalars().first().processing_status == "PENDING"


@pytest.mark.asyncio
async def test_analyze_allowed_only_for_assigned_officer(
    client: AsyncClient, setup_test_users, additional_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    mock_response = mock_ai_client._generate_mock_response("test")

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, return_value=mock_response):
        res_officer = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(setup_test_users["officer_token"]),
        )
        assert res_officer.status_code == 200
        assert res_officer.json()["processing_status"] == "COMPLETED"

        res_admin = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(additional_test_users["admin_token"]),
        )
        assert res_admin.status_code == 403

    audit_res = await db.execute(
        select(AuditLog).where(
            AuditLog.inspection_id == sample_inspection_with_image,
            AuditLog.action == "OCR_COMPLETED",
        )
    )
    actor_ids = {log.user_id for log in audit_res.scalars().all()}
    assert setup_test_users["officer"].id in actor_ids
    assert additional_test_users["admin"].id not in actor_ids


@pytest.mark.asyncio
async def test_analyze_locked_inspection_blocked(
    client: AsyncClient, setup_test_users, additional_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    insp_res = await db.execute(select(Inspection).where(Inspection.id == sample_inspection_with_image))
    inspection = insp_res.scalars().first()
    inspection.review_status = "LOCKED"
    inspection.processing_status = "COMPLETED"
    await db.commit()

    with (
        patch.object(mock_ai_client, "health_check", new_callable=AsyncMock) as mock_health,
        patch.object(mock_ai_client, "analyze", new_callable=AsyncMock) as mock_analyze,
    ):
        # Unauthorized user is denied with 404 before status checks
        res_other = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(additional_test_users["user_b_token"]),
        )
        assert res_other.status_code == 404

        # The assigned officer hits the lock guard. Admin has no operational access.
        for token in (
            setup_test_users["officer_token"],
            additional_test_users["admin_token"],
        ):
            res = await client.post(
                f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
                headers=session_headers(token),
            )
            if token == setup_test_users["officer_token"]:
                assert res.status_code == 409
                assert "locked" in res.json()["detail"].lower()
            else:
                assert res.status_code == 403

        mock_health.assert_not_awaited()
        mock_analyze.assert_not_awaited()

    await db.refresh(inspection)
    assert inspection.processing_status == "COMPLETED"


@pytest.mark.asyncio
async def test_analyze_already_processing_inspection_blocked(
    client: AsyncClient, setup_test_users, additional_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    insp_res = await db.execute(select(Inspection).where(Inspection.id == sample_inspection_with_image))
    inspection = insp_res.scalars().first()
    inspection.processing_status = "PROCESSING"
    await db.commit()

    with (
        patch.object(mock_ai_client, "health_check", new_callable=AsyncMock) as mock_health,
        patch.object(mock_ai_client, "analyze", new_callable=AsyncMock) as mock_analyze,
    ):
        # Unauthorized user is denied with 404 before status checks
        res_other = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(additional_test_users["user_b_token"]),
        )
        assert res_other.status_code == 404

        # The assigned officer hits the processing guard. Admin has no operational access.
        for token in (setup_test_users["officer_token"], additional_test_users["admin_token"]):
            res = await client.post(
                f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
                headers=session_headers(token),
            )
            if token == setup_test_users["officer_token"]:
                assert res.status_code == 409
                assert "already being processed" in res.json()["detail"].lower()
            else:
                assert res.status_code == 403

        mock_health.assert_not_awaited()
        mock_analyze.assert_not_awaited()

    await db.refresh(inspection)
    assert inspection.processing_status == "PROCESSING"


@pytest.mark.asyncio
async def test_analyze_reanalysis_returns_updated_declarations(
    client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client
):
    token = setup_test_users["officer_token"]

    first_response = mock_ai_client._generate_mock_response("test")
    second_response = mock_ai_client._generate_mock_response("test")
    second_response.compliance.status = "COMPLIANT"
    second_response.violations = []
    second_response.corrective_actions = []
    second_response.declarations = [first_response.declarations[0].model_copy(update={"raw_value": "Rs 99"})]

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, side_effect=[first_response, second_response]):
        res1 = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token),
        )
        assert res1.status_code == 200
        assert res1.json()["compliance_status"] is None
        assert res1.json()["violations"] == []

        res2 = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token),
        )
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["compliance_status"] is None
        assert data2["violations"] == []
        assert [d["raw_value"] for d in data2["declarations"]] == ["Rs 99"]

    path = f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}"
    headers = session_headers(token)
    view = (await client.get(f"{path}/workflow", headers=headers)).json()
    assert view["revision"] == 2
    assert (await client.patch(f"{path}/declarations", headers=headers, json={
        "revision": 2, "field": "MRP", "value": "Rs 105",
    })).status_code == 204
    active = (await client.get(path, headers=headers)).json()
    empty = second_response.model_copy(update={"declarations": [], "evidence": [], "raw_ocr_blocks": [],
                                               "review_reason": "OCR_UNCERTAIN"})
    with patch.object(mock_ai_client, "analyze", return_value=empty):
        assert (await client.post(f"{path}/extract", headers=headers)).status_code == 502
    detail = (await client.get(path, headers=headers)).json()
    assert detail["processing_status"] == "COMPLETED"
    assert [d["raw_value"] for d in detail["declarations"]] == ["Rs 99"]
    assert detail["evidence"] == active["evidence"]
    assert detail["declarations"] == active["declarations"]
    view = (await client.get(f"{path}/workflow", headers=headers)).json()
    assert view["revision"] == 3
    assert any(a["status"] == "FAILED" and a["details"]["reason"] == "OCR_UNCERTAIN" for a in view["attempts"])
    partial = empty.model_copy(update={"extraction_outcome": "PARTIAL", "review_reason": None})
    with patch.object(mock_ai_client, "analyze", return_value=partial):
        assert (await client.post(f"{path}/extract", headers=headers)).status_code == 422
    success = second_response.model_copy(deep=True)
    success.declarations[0].raw_value = "Rs 101"
    with patch.object(mock_ai_client, "analyze", return_value=success):
        assert (await client.post(f"{path}/extract", headers=headers)).status_code == 200
        assert (await client.post(f"{path}/extract", headers=headers)).status_code == 200
    view = (await client.get(f"{path}/workflow", headers=headers)).json()
    assert view["revision"] == 4
    assert view["fields"]["MRP"]["value"] == "Rs 105"
    assert view["fields"]["MRP"]["source"] == "OFFICER"
    assert view["assessments"] == []
    assert any(a["status"] == "PARTIAL" for a in view["attempts"])
    assert any(a["details"].get("reused_revision") == 4 for a in view["attempts"])



@pytest.mark.asyncio
async def test_one_unreadable_photo_keeps_the_others_and_is_named(
    client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client
):
    path = f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}"
    headers = session_headers(setup_test_users["officer_token"])
    image_id = (await client.get(path, headers=headers)).json()["images"][0]["id"]
    response = mock_ai_client._generate_mock_response("test").model_copy(update={
        "extraction_outcome": "PARTIAL", "review_reason": None, "evidence": [],
        "extraction_diagnostics": {"images": [{"image_id": image_id, "reason": "OCR_FAILURE"}]}})
    with patch.object(mock_ai_client, "analyze", return_value=response):
        assert (await client.post(f"{path}/extract", headers=headers)).status_code == 200
    view = (await client.get(f"{path}/workflow", headers=headers)).json()
    assert view["fields"]["MRP"]["value"]
    attempt = view["attempts"][0]
    assert attempt["status"] == "PARTIAL"
    assert [(p["number"], p["reason"]) for p in attempt["details"]["failed_photos"]] == [(1, "OCR_FAILURE")]
    saved = (await client.get(f"{path}/revisions/{view['revision']}", headers=headers)).json()
    assert saved["snapshot"]["ocr"]["failed_photos"] == attempt["details"]["failed_photos"]


@pytest.mark.asyncio
async def test_manufacturer_address_reaches_the_review_view_but_not_the_list_name(
    client: AsyncClient, setup_test_users, sample_inspection_with_image, mock_ai_client
):
    from app.schemas.ai_result import AIDeclaration

    path = f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}"
    headers = session_headers(setup_test_users["officer_token"])
    response = mock_ai_client._generate_mock_response("test").model_copy(update={"evidence": [], "declarations": [
        AIDeclaration(field_name="MANUFACTURER", raw_value="Nimbus Orchard Pvt. Ltd.", confidence=0.9,
                      extraction_status="FOUND", address="Plot 7, Testpur - 560001")]})
    with patch.object(mock_ai_client, "analyze", return_value=response):
        assert (await client.post(f"{path}/extract", headers=headers)).status_code == 200
    view = (await client.get(f"{path}/workflow", headers=headers)).json()
    assert view["fields"]["MANUFACTURER"]["value"] == "Nimbus Orchard Pvt. Ltd., Plot 7, Testpur - 560001"
    detail = (await client.get(path, headers=headers)).json()
    assert [(d["raw_value"], d["address"]) for d in detail["declarations"]] == [
        ("Nimbus Orchard Pvt. Ltd.", "Plot 7, Testpur - 560001")]
    assert (await client.post(f"{path}/report", headers=headers)).status_code in (200, 201)
    report = (await client.get(f"{path}/report/download", headers=headers)).text
    assert "**MANUFACTURER**: Nimbus Orchard Pvt. Ltd., Plot 7, Testpur - 560001" in report
    listed = (await client.get(f"{settings.API_V1_STR}/inspections", headers=headers)).json()["items"]
    assert [row["manufacturer_name"] for row in listed] == ["Nimbus Orchard Pvt. Ltd."]
    assert (await client.patch(f"{path}/declarations", headers=headers, json={
        "revision": view["revision"], "field": "MANUFACTURER",
        "value": "Nimbus Orchard Pvt. Ltd., Plot 9, Testpur - 560001"})).status_code == 204
    listed = (await client.get(f"{settings.API_V1_STR}/inspections", headers=headers)).json()["items"]
    assert [row["manufacturer_name"] for row in listed] == ["Nimbus Orchard Pvt. Ltd."]


@pytest.mark.asyncio
async def test_multi_image_provenance_propagation_and_serialization(
    client: AsyncClient, setup_test_users, db: AsyncSession, mock_ai_client
):
    from app.models.ocr_result import OCRResult
    from app.schemas.ai_result import AIDeclaration, AIEvidence

    token = setup_test_users["officer_token"]
    create_res = await client.post(
        f"{settings.API_V1_STR}/inspections",
        headers=session_headers(token),
        json={"latitude": 12.0, "longitude": 77.0, "location_text": "Retail Store"},
    )
    assert create_res.status_code == 201
    inspection_id = create_res.json()["id"]

    img1_res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/images",
        headers=session_headers(token),
        data={"image_type": "FRONT"},
        files={"image": ("front.jpg", create_dummy_image(), "image/jpeg")},
    )
    assert img1_res.status_code == 201
    img1_id = img1_res.json()["id"]

    img2_res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/images",
        headers=session_headers(token),
        data={"image_type": "BACK"},
        files={"image": ("back.jpg", create_dummy_image(size=(11, 10)), "image/jpeg")},
    )
    assert img2_res.status_code == 201
    img2_id = img2_res.json()["id"]

    mock_response = mock_ai_client._generate_mock_response("SCAN-MULTI-BE")
    mock_response.declarations = [
        AIDeclaration(
            field_name="MRP",
            raw_value="Rs. 120",
            normalized_value=120.0,
            normalized_unit="INR",
            confidence=0.98,
            source_image_id=img1_id,
            bounding_box=[10.0, 20.0, 120.0, 50.0],
            extraction_status="FOUND",
        ),
        AIDeclaration(
            field_name="MANUFACTURER",
            raw_value="Acme Foods India",
            normalized_value="Acme Foods India",
            normalized_unit=None,
            confidence=0.95,
            source_image_id=img2_id,
            bounding_box=[40.0, 80.0, 320.0, 140.0],
            extraction_status="FOUND",
        ),
    ]
    mock_response.evidence = [
        AIEvidence(
            evidence_id="EV-BACK-MFG",
            image_id=img2_id,
            evidence_type="DECLARATION_EVIDENCE",
            ocr_text="Acme Foods India",
            bounding_box=[40.0, 80.0, 320.0, 140.0],
            declaration_reference="MANUFACTURER",
            rule_id="LM-005",
            description="Manufacturer block on second image",
        ),
        AIEvidence(
            evidence_id="EV-INFERRED-MFG",
            image_id=None,
            evidence_type="DECLARATION_EVIDENCE",
            ocr_text="Acme Foods India",
            bounding_box=None,
            declaration_reference="MANUFACTURER",
            rule_id="LM-005",
            description="Evidence resolved via declaration source_image_id",
        ),
        AIEvidence(
            evidence_id="EV-MISSING-EXP",
            image_id=None,
            evidence_type="MISSING_FIELD",
            ocr_text=None,
            bounding_box=None,
            declaration_reference="EXPIRY_DATE",
            rule_id="LM-005",
            description="Expiry missing across images",
        ),
    ]
    mock_response.raw_ocr_blocks = [
        {"text": "MRP Rs. 120", "bbox": [10, 20, 120, 50], "confidence": 0.98, "source_image_id": img1_id},
        {"text": "Acme Foods India", "bbox": [40, 80, 320, 140], "confidence": 0.95, "source_image_id": img2_id},
    ]

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, return_value=mock_response) as mock_analyze:
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{inspection_id}/analyze",
            headers=session_headers(token),
        )
        assert res.status_code == 200
        mock_analyze.assert_awaited_once()
        sent_metadata = mock_analyze.call_args.kwargs["metadata"]
        assert set(sent_metadata["image_ids"]) == {img1_id, img2_id}
        assert len(sent_metadata["image_ids"]) == 2

    # Verify DB persistence preserves actual image provenance without hardcoding images[0].id
    d_res = await db.execute(select(Declaration).where(Declaration.inspection_id == inspection_id))
    decls_db = {d.field_name: d for d in d_res.scalars().all()}
    assert str(decls_db["MRP"].source_image_id) == img1_id
    assert str(decls_db["MANUFACTURER"].source_image_id) == img2_id

    e_res = await db.execute(select(Evidence).where(Evidence.inspection_id == inspection_id))
    ev_db = {e.evidence_id_ai: e for e in e_res.scalars().all()}
    assert str(ev_db["EV-BACK-MFG"].image_id) == img2_id
    assert str(ev_db["EV-INFERRED-MFG"].image_id) == img2_id
    assert ev_db["EV-INFERRED-MFG"].bounding_box == [40.0, 80.0, 320.0, 140.0]
    assert ev_db["EV-MISSING-EXP"].image_id is None

    ocr_res = await db.execute(select(OCRResult).where(OCRResult.inspection_id == inspection_id))
    ocr_by_img = {str(o.image_id): o.full_text for o in ocr_res.scalars().all()}
    assert set(ocr_by_img.keys()) == {img1_id, img2_id}
    assert "MRP Rs. 120" in ocr_by_img[img1_id]
    assert "Acme Foods India" in ocr_by_img[img2_id]

    # Verify GET inspection detail response serializes source_image_id and image_id
    detail_res = await client.get(
        f"{settings.API_V1_STR}/inspections/{inspection_id}",
        headers=session_headers(token),
    )
    assert detail_res.status_code == 200
    detail = detail_res.json()
    decls_api = {d["field_name"]: d for d in detail["declarations"]}
    assert decls_api["MRP"]["source_image_id"] == img1_id
    assert decls_api["MANUFACTURER"]["source_image_id"] == img2_id

    ev_api = {e["evidence_id_ai"]: e for e in detail["evidence"]}
    assert ev_api["EV-BACK-MFG"]["image_id"] == img2_id
    assert ev_api["EV-INFERRED-MFG"]["image_id"] == img2_id
    assert ev_api["EV-MISSING-EXP"]["image_id"] is None


@pytest.mark.asyncio
async def test_ai_client_analyze_transmits_image_ids():
    import json
    import httpx
    from unittest.mock import MagicMock

    client = AIServiceClient(base_url="http://ai.local", mock_mode=False)
    sample_resp = client._generate_mock_response("SCAN-CLIENT").model_dump()
    captured = {}

    async def fake_post(self, url, files=None, data=None, **kwargs):
        captured["url"] = url
        captured["data"] = data
        captured["files_count"] = len(files or [])
        resp = MagicMock(spec=httpx.Response)
        resp.status_code = 200
        resp.json.return_value = sample_resp
        return resp

    with patch("httpx.AsyncClient.post", new=fake_post):
        result = await client.analyze(
            images_data=[
                ("front.jpg", b"abc", "image/jpeg"),
                ("back.jpg", b"def", "image/jpeg"),
            ],
            scan_id="SCAN-CLIENT",
            metadata={"image_ids": ["uuid-1", "uuid-2"], "location": "Mumbai"},
        )

    assert result.scan_id == "SCAN-CLIENT"
    assert captured["files_count"] == 2
    assert captured["data"]["scan_id"] == "SCAN-CLIENT"
    assert captured["data"]["image_ids"] == ["uuid-1", "uuid-2"]
    assert json.loads(captured["data"]["metadata"]) == {
        "image_ids": ["uuid-1", "uuid-2"],
        "location": "Mumbai",
    }


@pytest.mark.asyncio
async def test_multi_image_ocr_result_and_evidence_consistency_fail_closed(
    client: AsyncClient, setup_test_users, db: AsyncSession, mock_ai_client
):
    from app.models.ocr_result import OCRResult
    from app.schemas.ai_result import AIDeclaration, AIEvidence

    token = setup_test_users["officer_token"]
    create_res = await client.post(
        f"{settings.API_V1_STR}/inspections",
        headers=session_headers(token),
        json={"latitude": 12.0, "longitude": 77.0},
    )
    assert create_res.status_code == 201
    inspection_id = create_res.json()["id"]

    img1_res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/images",
        headers=session_headers(token),
        data={"image_type": "FRONT"},
        files={"image": ("front.jpg", create_dummy_image(), "image/jpeg")},
    )
    assert img1_res.status_code == 201
    img1_id = img1_res.json()["id"]

    img2_res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/images",
        headers=session_headers(token),
        data={"image_type": "BACK"},
        files={"image": ("back.jpg", create_dummy_image(size=(11, 10)), "image/jpeg")},
    )
    assert img2_res.status_code == 201
    img2_id = img2_res.json()["id"]

    # Case 1: raw_ocr_blocks has invalid/missing/foreign source_image_ids alongside img2_id;
    # plus Evidence with invalid explicit image_id and valid cross-image image_id.
    resp1 = mock_ai_client._generate_mock_response("SCAN-FAIL-CLOSED-1")
    resp1.declarations = [
        AIDeclaration(
            field_name="MANUFACTURER",
            raw_value="Acme Foods",
            normalized_value="Acme Foods",
            confidence=0.95,
            source_image_id=img2_id,
            bounding_box=[40.0, 80.0, 320.0, 140.0],
            extraction_status="FOUND",
        ),
    ]
    resp1.evidence = [
        AIEvidence(
            evidence_id="EV-INVALID-EXPLICIT",
            image_id="not-a-valid-uuid",
            evidence_type="TEXT_EVIDENCE",
            ocr_text="Invalid id evidence",
            bounding_box=None,
            declaration_reference="MANUFACTURER",
            rule_id="LM-005",
            description="Must stay unattributed instead of switching to decl image",
        ),
        AIEvidence(
            evidence_id="EV-DIFF-IMAGE",
            image_id=img1_id,
            evidence_type="TEXT_EVIDENCE",
            ocr_text="Front evidence without bbox",
            bounding_box=None,
            declaration_reference="MANUFACTURER",
            rule_id="LM-005",
            description="Must keep img1_id and NOT copy img2 declaration bbox",
        ),
    ]
    resp1.raw_ocr_blocks = [
        {"text": "Missing img id", "bbox": [1, 1, 10, 10], "confidence": 0.9},
        {"text": "Malformed img id", "bbox": [1, 1, 10, 10], "confidence": 0.9, "source_image_id": "bad-id"},
        {
            "text": "Foreign img id",
            "bbox": [1, 1, 10, 10],
            "confidence": 0.9,
            "source_image_id": "99999999-9999-9999-9999-999999999999",
        },
        {"text": "Verified img2 block", "bbox": [40, 80, 320, 140], "confidence": 0.96, "source_image_id": img2_id},
    ]

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, return_value=resp1):
        res1 = await client.post(
            f"{settings.API_V1_STR}/inspections/{inspection_id}/analyze",
            headers=session_headers(token),
        )
        assert res1.status_code == 200

    ocr_res1 = await db.execute(select(OCRResult).where(OCRResult.inspection_id == inspection_id))
    ocr_rows1 = ocr_res1.scalars().all()
    assert len(ocr_rows1) == 1
    assert str(ocr_rows1[0].image_id) == img2_id
    assert "Verified img2 block" in ocr_rows1[0].full_text
    for forbidden in ("Missing img id", "Malformed img id", "Foreign img id"):
        assert forbidden not in ocr_rows1[0].full_text

    ev_res1 = await db.execute(select(Evidence).where(Evidence.inspection_id == inspection_id))
    ev_by_ai1 = {e.evidence_id_ai: e for e in ev_res1.scalars().all()}
    assert ev_by_ai1["EV-INVALID-EXPLICIT"].image_id is None
    assert ev_by_ai1["EV-INVALID-EXPLICIT"].bounding_box is None
    assert str(ev_by_ai1["EV-DIFF-IMAGE"].image_id) == img1_id
    assert ev_by_ai1["EV-DIFF-IMAGE"].bounding_box is None

    # Case 2: raw_ocr_blocks absent -> evidence OCR text grouped by verified image_ids only
    resp2 = mock_ai_client._generate_mock_response("SCAN-FAIL-CLOSED-2")
    # Retain a useful declaration so the extraction is eligible for publication.
    # This case isolates the legacy OCR text fallback when raw blocks are absent.
    resp2.declarations = [AIDeclaration(field_name="MRP", raw_value="Rs 25", normalized_value=25,
                                        confidence=0.95, extraction_status="FOUND", source_image_id=img1_id)]
    resp2.raw_ocr_blocks = []
    resp2.evidence = [
        AIEvidence(
            evidence_id="EV-T1",
            image_id=img1_id,
            evidence_type="TEXT_EVIDENCE",
            ocr_text="Front panel text",
            rule_id="LM-005",
        ),
        AIEvidence(
            evidence_id="EV-T2",
            image_id=img2_id,
            evidence_type="TEXT_EVIDENCE",
            ocr_text="Back panel text",
            rule_id="LM-005",
        ),
        AIEvidence(
            evidence_id="EV-T-NONE",
            image_id=None,
            evidence_type="TEXT_EVIDENCE",
            ocr_text="Unattributed text",
            rule_id="LM-005",
        ),
    ]

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, return_value=resp2):
        res2 = await client.post(
            f"{settings.API_V1_STR}/inspections/{inspection_id}/analyze",
            headers=session_headers(token),
        )
        assert res2.status_code == 200

    ocr_res2 = await db.execute(
        select(OCRResult)
        .where(OCRResult.inspection_id == inspection_id)
        .execution_options(populate_existing=True)
    )
    ocr_by_img2 = {str(o.image_id): o.full_text for o in ocr_res2.scalars().all()}
    assert ocr_by_img2 == {
        img1_id: "Front panel text",
        img2_id: "Back panel text",
    }


@pytest.mark.asyncio
async def test_single_image_ocr_result_backward_compatibility(
    client: AsyncClient, setup_test_users, sample_inspection_with_image, db: AsyncSession, mock_ai_client
):
    from app.models.ocr_result import OCRResult

    token = setup_test_users["officer_token"]
    img_res = await db.execute(select(InspectionImage).where(InspectionImage.inspection_id == sample_inspection_with_image))
    sole_img = img_res.scalars().first()

    mock_response = mock_ai_client._generate_mock_response("SCAN-SINGLE-LEGACY")
    mock_response.raw_ocr_blocks = [
        {"text": "Legacy single-image block", "bbox": [10, 10, 100, 30], "confidence": 0.95}
    ]

    with patch.object(mock_ai_client, "analyze", new_callable=AsyncMock, return_value=mock_response):
        res = await client.post(
            f"{settings.API_V1_STR}/inspections/{sample_inspection_with_image}/analyze",
            headers=session_headers(token),
        )
        assert res.status_code == 200

    ocr_res = await db.execute(select(OCRResult).where(OCRResult.inspection_id == sample_inspection_with_image))
    rows = ocr_res.scalars().all()
    assert len(rows) == 1
    assert rows[0].image_id == sole_img.id
    assert "Legacy single-image block" in rows[0].full_text

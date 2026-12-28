import pytest
from conftest import session_headers
from httpx import AsyncClient
from app.core.config import settings
from sqlalchemy.ext.asyncio import AsyncSession

@pytest.mark.asyncio
async def test_issue_notice(client: AsyncClient, setup_test_users, db: AsyncSession):
    officer_token = setup_test_users["officer_token"]
    user_token = setup_test_users["user_token"]
    
    from app.models.inspection import Inspection
    import uuid
    inspection_id = str(uuid.uuid4())
    user_id = setup_test_users["user"].id
    inspection = Inspection(
        id=inspection_id, user_id=user_id, officer_id=setup_test_users["officer_profile"].id,
        inspection_code="TEST-123",
    )
    db.add(inspection)
    await db.commit()

    
    # User shouldn't be able to issue notice
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/notice",
        json={"remarks": "Test notice"},
        headers=session_headers(user_token)
    )
    assert res.status_code == 403

    path = f"{settings.API_V1_STR}/inspections/{inspection_id}"
    headers = session_headers(officer_token)

    async def notice():
        return await client.post(f"{path}/notice", json={"remarks": "Test notice"}, headers=headers)

    async def view():
        return (await client.get(f"{path}/workflow", headers=headers)).json()

    async def decide(outcome):
        state = await view()
        assert (await client.post(f"{path}/decisions", headers=headers, json={
            "revision": state["revision"], "assessment_id": state["current_assessment_id"],
            "outcome": outcome, "reason": "EVIDENCE"})).status_code == 204

    # No assessment, then no decision, then a decision that is not non-compliance: no notice.
    assert (await notice()).status_code == 409
    assert (await client.post(f"{path}/assess", headers=headers, json={"revision": 0})).status_code == 204
    assert (await notice()).status_code == 409
    await decide("INCONCLUSIVE")
    assert (await notice()).status_code == 409
    await decide("NON_COMPLIANT")

    # Officer issues notice
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/notice",
        json={"remarks": "Test notice"},
        headers=session_headers(officer_token)
    )
    assert res.status_code == 200
    data = res.json()
    assert data["remarks"] == "Test notice"
    assert data["status"] == "ISSUED"
    
    # Retrieve notices
    res = await client.get(
        f"{settings.API_V1_STR}/inspections/{inspection_id}/notices",
        headers=session_headers(officer_token)
    )
    assert res.status_code == 200
    notices = res.json()
    assert len(notices) == 1
    assert notices[0]["remarks"] == "Test notice"

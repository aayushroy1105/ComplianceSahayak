import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from app.core.config import settings
from app.models.user import User
from app.models.inspection import Inspection
from app.models.inspection_image import InspectionImage
from app.models.audit_log import AuditLog
import io
import os
from PIL import Image
from unittest.mock import patch

def create_dummy_image(format="JPEG", size=(10, 10)) -> bytes:
    img = Image.new('RGB', size, color='red')
    img_byte_arr = io.BytesIO()
    img.save(img_byte_arr, format=format)
    return img_byte_arr.getvalue()

@pytest.fixture
async def sample_inspection(client: AsyncClient, setup_test_users):
    # Setup test users is assumed to be imported or available via conftest
    token = setup_test_users["officer_token"]
    res = await client.post(f"{settings.API_V1_STR}/inspections", cookies={"officer_session": token}, json={"latitude": 10.0, "longitude": 10.0})
    return res.json()["id"]

@pytest.mark.asyncio
async def test_upload_image_authenticated(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image()
    files = {'image': ('test.jpg', image_bytes, 'image/jpeg')}
    data = {'image_type': 'FRONT'}
    
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        data=data,
        files=files
    )
    assert res.status_code == 201
    res_data = res.json()
    assert "id" in res_data
    assert res_data["image_type"] == "FRONT"
    assert res_data["mime_type"] == "image/jpeg"

@pytest.mark.asyncio
async def test_unauthenticated_upload(client: AsyncClient, sample_inspection):
    image_bytes = create_dummy_image()
    files = {'image': ('test.jpg', image_bytes, 'image/jpeg')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        files=files
    )
    assert res.status_code == 401

@pytest.mark.asyncio
async def test_unauthorized_inspection_upload(client: AsyncClient, setup_test_users, sample_inspection):
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": setup_test_users["user_token"]},
        files={"image": ("photo.jpg", create_dummy_image(), "image/jpeg")},
    )
    assert res.status_code == 403

@pytest.mark.asyncio
async def test_valid_png_upload(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image(format="PNG")
    files = {'image': ('test.png', image_bytes, 'image/png')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 201

@pytest.mark.asyncio
async def test_unsupported_format(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image(format="TIFF")
    files = {'image': ('test.tiff', image_bytes, 'image/tiff')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 400
    assert "Unsupported MIME type" in res.json()["detail"]

@pytest.mark.asyncio
async def test_invalid_mime(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    image_bytes = b"not an image"
    files = {'image': ('test.jpg', image_bytes, 'application/json')} # Lies about mime
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 400
    assert "Unsupported MIME type" in res.json()["detail"]

@pytest.mark.asyncio
async def test_upload_rejects_mismatched_decoded_format(client, setup_test_users, sample_inspection):
    response = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": setup_test_users["officer_token"]},
        files={"image": ("photo.jpg", create_dummy_image(format="TIFF"), "image/jpeg")},
    )
    assert response.status_code == 400
    assert "does not match" in response.json()["detail"]

@pytest.mark.asyncio
async def test_oversized_image(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    # Bypass actual generation, just mock the settings limit
    settings.MAX_IMAGE_SIZE_MB = 0 # 0 MB max
    image_bytes = create_dummy_image()
    files = {'image': ('test.jpg', image_bytes, 'image/jpeg')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 400
    assert "size exceeds maximum" in res.json()["detail"].lower()
    settings.MAX_IMAGE_SIZE_MB = 5 # restore

@pytest.mark.asyncio
async def test_empty_file(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    files = {'image': ('test.jpg', b'', 'image/jpeg')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 400
    assert "empty" in res.json()["detail"].lower()

@pytest.mark.asyncio
async def test_corrupt_image(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    files = {'image': ('test.jpg', b'corrupt data', 'image/jpeg')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 400
    assert "corrupted" in res.json()["detail"].lower()

@pytest.mark.asyncio
async def test_path_traversal_attempt(client: AsyncClient, setup_test_users, sample_inspection, db: AsyncSession):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image()
    files = {'image': ('../../../test.jpg', image_bytes, 'image/jpeg')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 201
    # Check DB to ensure path doesn't contain ../
    result = await db.execute(select(InspectionImage).where(InspectionImage.id == res.json()["id"]))
    img_record = result.scalars().first()
    assert "../" not in img_record.storage_path

@pytest.mark.asyncio
async def test_database_record_creation_and_audit(client: AsyncClient, setup_test_users, sample_inspection, db: AsyncSession):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image()
    files = {'image': ('test.jpg', image_bytes, 'image/jpeg')}
    res = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        files=files
    )
    assert res.status_code == 201
    img_id = res.json()["id"]
    
    # DB Record
    result = await db.execute(select(InspectionImage).where(InspectionImage.id == img_id))
    img_record = result.scalars().first()
    assert img_record is not None
    assert str(img_record.inspection_id) == sample_inspection
    
    # Audit log
    audit_res = await db.execute(select(AuditLog).where(AuditLog.inspection_id == sample_inspection, AuditLog.action == "IMAGE_UPLOADED"))
    audit = audit_res.scalars().first()
    assert audit is not None
    assert audit.metadata_col["image_id"] == img_id

@pytest.mark.asyncio
async def test_multiple_images(client: AsyncClient, setup_test_users, sample_inspection):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image()
    
    res1 = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        data={"image_type": "FRONT"},
        files={'image': ('test1.jpg', image_bytes, 'image/jpeg')}
    )
    assert res1.status_code == 201
    
    res2 = await client.post(
        f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
        cookies={"officer_session": token},
        data={"image_type": "BACK"},
        files={'image': ('test2.jpg', create_dummy_image(size=(11, 10)), 'image/jpeg')}
    )
    assert res2.status_code == 201
    assert res1.json()["id"] != res2.json()["id"]

@pytest.mark.asyncio
async def test_database_failure_after_storage(client: AsyncClient, setup_test_users, sample_inspection, db: AsyncSession):
    token = setup_test_users["officer_token"]
    image_bytes = create_dummy_image()
    files = {'image': ('test.jpg', image_bytes, 'image/jpeg')}
    
    # Mock db.commit to fail
    with patch("sqlalchemy.ext.asyncio.AsyncSession.commit") as mock_commit:
        mock_commit.side_effect = Exception("DB failed")
        
        # We also need to mock or observe if the file gets deleted.
        # By default our error handler catches and deletes.
        # But this is an API test, we'll get a 500 error, and we should check if file exists.
        
        # We can mock the service instead to be cleaner, or just observe the 500.
        with pytest.raises(Exception, match="DB failed"):
            await client.post(
                f"{settings.API_V1_STR}/inspections/{sample_inspection}/images",
                cookies={"officer_session": token},
                files=files
            )

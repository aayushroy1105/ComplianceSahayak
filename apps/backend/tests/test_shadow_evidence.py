from datetime import datetime, timezone
from hashlib import sha256
from types import SimpleNamespace
from uuid import uuid4

from app.services.shadow_evidence import inspect_dossier_evidence


def test_photo_ocr_and_officer_provenance(tmp_path):
    content = b"synthetic provenance fixture"
    digest = sha256(content).hexdigest()
    path = tmp_path / "source"
    path.write_bytes(content)
    photo = SimpleNamespace(
        id=uuid4(), storage_path=str(path), checksum=digest, image_type="LABEL",
        uploaded_at=datetime(2025, 1, 1, tzinfo=timezone.utc), uploaded_by=uuid4(), file_size=len(content),
    )
    dossier = SimpleNamespace(id=uuid4(), product_id=None, evidence_revision=2, active_images=[photo])
    revision = SimpleNamespace(id=uuid4(), actor_id=uuid4(), number=3, created_at=photo.uploaded_at,
                               data={"overrides": {"PRODUCT_NAME": "Officer value"}, "ocr": {
                                   "evidence_revision": 2, "image_ids": [str(photo.id)], "declarations": [
                                       {"field_name": "PRODUCT_NAME", "raw_value": "OCR value",
                                        "extraction_status": "FOUND", "source_image_id": str(photo.id)},
                                       {"field_name": "NET_QUANTITY", "extraction_status": "MISSING"},
                                   ]}})
    report = inspect_dossier_evidence(dossier, revision, "P6-DUTY-003", max_bytes=500)
    assert report["sources"][0]["source_sha256"] == digest
    assert report["ocr"][0]["source_sha256"] == digest
    assert report["comparisons"][0]["state"] == "CONTRADICTORY_OBSERVATION"
    assert report["officer"][0]["source_sha256"] is None
    assert "absence" not in str(report["ocr"])
    assert report["binding"]["package_id"] == dossier.id
    path.write_bytes(b"modified")
    assert inspect_dossier_evidence(dossier, revision, "P6-DUTY-003", max_bytes=500)["ocr"] == []
    path.write_bytes(content)
    dossier.evidence_revision = 3
    assert inspect_dossier_evidence(dossier, revision, "P6-DUTY-003", max_bytes=500)["ocr"] == []
    assert inspect_dossier_evidence(dossier, revision, "P6-DUTY-006", max_bytes=500)["ocr"] == []


def test_shadow_body_limit_and_pool_timeout():
    import asyncio

    import httpx
    from fastapi import FastAPI
    from sqlalchemy.exc import TimeoutError as PoolTimeout
    from app.api.routes import shadow_transport

    async def exercise():
        app = FastAPI()
        app.router.route_class = shadow_transport.ShadowRoute

        @app.post("/check")
        async def check(body: dict):
            if "pool" in body:
                raise PoolTimeout()
            return body

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post("/check", json={"key": "ok"})).json() == {"key": "ok"}
            assert (await client.post("/check", content="x" * 5000)).status_code == 413
            assert (await client.post("/check", json={"pool": True})).json()["detail"] == "SHADOW_DATABASE_BUSY"
            assert (await client.post("/check", content="{", headers={"Content-Type": "application/json"})).status_code == 422

    asyncio.run(exercise())

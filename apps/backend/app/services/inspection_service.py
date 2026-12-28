from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import HTTPException
from uuid import UUID
from datetime import datetime, timezone
from typing import Optional
from app.services.workflow import current_revision
from app.models.inspection import Inspection
from app.models.user import User
from app.schemas.inspection import InspectionCreateRequest
from app.repositories.inspection_repository import create_inspection as repo_create_inspection, list_inspections as repo_list_inspections, get_inspection as repo_get_inspection
from app.repositories.audit_repository import create_audit_log
from app.models.inspection_image import InspectionImage
from app.services.storage_service import storage_service
from app.services.image_service import validate_image_file
import hashlib

async def create_inspection(db: AsyncSession, current_user: User, data: InspectionCreateRequest) -> Inspection:
    # Validate location
    if data.latitude is not None and not (-90 <= data.latitude <= 90):
        raise HTTPException(status_code=422, detail="Latitude must be between -90 and 90")
    if data.longitude is not None and not (-180 <= data.longitude <= 180):
        raise HTTPException(status_code=422, detail="Longitude must be between -180 and 180")

    if current_user.role == "OFFICER" and not current_user.officer_profile:
        raise HTTPException(403, "Officer profile required")
    # Construct the base Inspection entity
    inspection = Inspection(
        user_id=current_user.id,
        officer_id=current_user.officer_profile.id if current_user.role in ["OFFICER", "ADMIN"] and getattr(current_user, 'officer_profile', None) else None,
        product_id=data.product_id,
        manufacturer_id=data.manufacturer_id,
        processing_status="PENDING",
        review_status="NOT_REQUIRED",
        latitude=data.latitude,
        longitude=data.longitude,
        location_text=data.location_text,
        officer_notes=data.officer_notes,
        inspection_date=data.inspection_date or datetime.now(timezone.utc)
    )

    created_inspection = await repo_create_inspection(db, inspection)
    
    # Create audit log within the same transaction (which happens in the route via db.commit)
    await create_audit_log(
        db=db,
        user_id=current_user.id,
        action="INSPECTION_CREATED",
        inspection_id=created_inspection.id,
        details={"inspection_code": created_inspection.inspection_code, "latitude": data.latitude, "longitude": data.longitude}
    )

    if created_inspection.officer_id:
        await create_audit_log(db, current_user.id, "ASSIGNED", created_inspection.id,
                               {"officer_id": str(created_inspection.officer_id)})
    return created_inspection

def authorize_inspection_access(current_user: User, inspection: Inspection) -> None:
    """Enforce role-based access policy for an inspection."""
    if current_user and current_user.role == "ADMIN":
        return
    if current_user and current_user.role == "OFFICER" and current_user.officer_profile and inspection.officer_id == current_user.officer_profile.id:
        return
    raise HTTPException(status_code=404, detail="Inspection not found")


async def writable_inspection(db, actor, identifier):
    """Serialize every dossier mutation and recheck authority after acquiring the lock."""
    if actor.role != "OFFICER" or not actor.officer_profile:
        raise HTTPException(403, "Assigned officer required")
    inspection = await get_inspection(db, actor, identifier, for_update=True)
    if inspection.review_status == "LOCKED":
        raise HTTPException(409, "Dossier is locked")
    return inspection


async def get_inspection(
    db: AsyncSession, current_user: User, inspection_id: UUID | str, *, for_update: bool = False,
) -> Inspection:
    officer_id = None
    if current_user.role != "ADMIN":
        if current_user.role != "OFFICER" or current_user.officer_profile is None:
            raise HTTPException(404, "Inspection not found")
        officer_id = current_user.officer_profile.id
    try:
        identifier = UUID(str(inspection_id))
    except ValueError:
        identifier = str(inspection_id)

    inspection = await repo_get_inspection(db, identifier, for_update=for_update, officer_id=officer_id)
    if inspection is None:
        raise HTTPException(404, "Inspection not found")
    authorize_inspection_access(current_user, inspection)
    await _attach_addresses(db, inspection)
    return inspection


async def _attach_addresses(db: AsyncSession, inspection: Inspection) -> None:
    """The postal address lives with the declaration revision, not in the declaration row."""
    revision = await current_revision(db, inspection)
    addresses = {entry["field_name"]: entry.get("address")
                 for entry in (revision.data.get("ocr", {}).get("declarations", []) if revision else [])}
    for declaration in inspection.declarations:
        declaration.address = addresses.get(declaration.field_name)


async def list_inspections(
    db: AsyncSession,
    current_user: User,
    page: int = 1,
    page_size: int = 20,
    compliance_status: Optional[str] = None,
    assessment_state: Optional[str] = None,
    processing_status: Optional[str] = None,
    q: Optional[str] = None,
    start_date=None,
    end_date=None
):
    is_admin = current_user.role == "ADMIN"
    officer_id = current_user.officer_profile.id if current_user.role in ["OFFICER", "ADMIN"] and getattr(current_user, 'officer_profile', None) else None
    
    return await repo_list_inspections(
        db=db,
        officer_id=officer_id,
        is_admin=is_admin,
        page=page,
        page_size=page_size,
        compliance_status=compliance_status,
        assessment_state=assessment_state,
        processing_status=processing_status,
        q=q,
        start_date=start_date,
        end_date=end_date
    )

async def upload_inspection_image(
    db: AsyncSession,
    current_user: User,
    inspection_id: str,
    file_content: bytes,
    original_filename: str,
    content_type: str,
    image_type: str = "OTHER",
    *,
    replaced_id: UUID | None = None,
    reason: str | None = None,
) -> InspectionImage:
    inspection = await writable_inspection(db, current_user, inspection_id)
    replaced = active_image(inspection, replaced_id) if replaced_id is not None else None
    if replaced is not None:
        reason = require_evidence_reason(reason)
        image_type = replaced.image_type

    if image_type not in {"FRONT", "BACK", "SIDE", "LABEL", "MRP", "BARCODE", "QR", "EVIDENCE", "OTHER"}:
        raise HTTPException(422, "Unsupported image type")
    metadata = validate_image_file(file_content, original_filename, content_type)
    checksum = hashlib.sha256(file_content).hexdigest()
    if any(image.checksum == checksum for image in inspection.active_images):
        raise HTTPException(409, "This image is already active on the dossier")

    storage_path = await storage_service.save_file(file_content, original_filename)
    try:
        previous = advance_evidence_revision(inspection)
        new_image = InspectionImage(
            inspection_id=inspection.id, storage_path=storage_path, image_type=image_type,
            original_filename=original_filename, mime_type=content_type, file_size=metadata["file_size"],
            checksum=checksum, uploaded_by=current_user.id, added_revision=inspection.evidence_revision,
        )
        db.add(new_image)
        if replaced is not None:
            replaced.archived_revision = inspection.evidence_revision
        await db.flush()
        await create_audit_log(db, current_user.id, "IMAGE_REPLACED" if replaced else "IMAGE_UPLOADED", inspection.id, {
            "image_id": str(new_image.id),
            "previous_image_id": str(replaced.id) if replaced else None,
            "previous_evidence_revision": previous,
            "evidence_revision": inspection.evidence_revision,
            "image_type": image_type,
            "file_size": metadata["file_size"],
            "mime_type": content_type,
            "reason": reason,
        })
    except Exception:
        await db.rollback()
        await storage_service.delete_file(storage_path)
        raise
    # A lost COMMIT response may still mean the transaction reached PostgreSQL.
    # Keep the file in that case so any committed evidence remains retrievable.
    await db.commit()
    return new_image


def active_image(inspection, image_id):
    image = next((item for item in inspection.images if item.id == image_id), None)
    if image is None:
        raise HTTPException(404, "Image record not found")
    if image.archived_revision is not None:
        raise HTTPException(409, "Image is already archived")
    return image


def require_evidence_reason(reason):
    cleaned = (reason or "").strip()
    if not cleaned or len(cleaned) > 5000:
        raise HTTPException(422, "Provide an evidence change reason of at most 5000 characters")
    return cleaned


def advance_evidence_revision(inspection):
    from app.services.workflow import invalidate_assessment
    previous = inspection.evidence_revision
    inspection.evidence_revision += 1
    invalidate_assessment(inspection)
    return previous


async def archive_inspection_image(db, current_user, inspection_id, image_id, reason):
    inspection = await writable_inspection(db, current_user, inspection_id)
    image = active_image(inspection, image_id)
    reason = require_evidence_reason(reason)
    previous = advance_evidence_revision(inspection)
    image.archived_revision = inspection.evidence_revision
    await create_audit_log(db, current_user.id, "IMAGE_ARCHIVED", inspection.id, {
        "previous_image_id": str(image.id),
        "previous_evidence_revision": previous,
        "evidence_revision": inspection.evidence_revision,
        "reason": reason,
    })
    await db.commit()

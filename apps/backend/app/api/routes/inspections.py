from fastapi import APIRouter, Depends, Query, status, UploadFile, File, Form, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
from pydantic import BaseModel, Field
from uuid import UUID
import math
from app.api.dependencies import get_db, require_user, require_officer
from app.models.user import User
from app.models.notice import EnforcementNotice
from app.repositories.audit_repository import create_audit_log
from app.schemas.inspection import (
    InspectionCreateRequest, 
    InspectionCreateResponse, 
    InspectionListResponse, 
    InspectionDetailResponse,
    InspectionListItem,
    Pagination,
    ViolationResponse,
    EvidenceResponse,
    LocationMarkersResponse,
    ReviewStatusUpdate,
)
from app.schemas.notice import NoticeCreate, NoticeResponse
from app.schemas.report import ReportResponse
from app.schemas.inspection_image import InspectionImageResponse
from app.services.inspection_service import (
    create_inspection as service_create_inspection,
    get_inspection as service_get_inspection,
    list_inspections as service_list_inspections,
    archive_inspection_image, upload_inspection_image, writable_inspection
)
from app.services.report_service import (
    generate_markdown_report, generate_report_for_inspection,
    get_latest_report_for_inspection, workflow_summary,
)
from app.repositories.inspection_repository import decision_summaries, workflow_counts
from app.services.workflow import lock_dossier
from app.services.inspection_projection import declaration_summaries
from app.services.dossier_deletion import can_delete_dossier, delete_dossier
from app.services.analysis_service import process_inspection_analysis
from app.clients.ai_client import AIServiceClient

ai_client_instance = AIServiceClient()

router = APIRouter()

@router.post("", response_model=InspectionCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_inspection_endpoint(
    data: InspectionCreateRequest,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Create a new inspection.
    """
    inspection = await service_create_inspection(db, current_user, data)
    await db.commit()
    await db.refresh(inspection)
    return inspection

@router.get("", response_model=InspectionListResponse)
async def list_inspections_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    compliance_status: Optional[str] = None,
    assessment_state: Optional[str] = None,
    processing_status: Optional[str] = None,
    q: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List inspections with pagination and filtering.
    """
    from datetime import datetime
    
    start_dt = None
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date.replace("Z", "+00:00"))
        except ValueError:
            pass
            
    end_dt = None
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date.replace("Z", "+00:00"))
        except ValueError:
            pass

    items, total_items = await service_list_inspections(
        db=db,
        current_user=current_user,
        page=page,
        page_size=page_size,
        compliance_status=compliance_status,
        assessment_state=assessment_state,
        processing_status=processing_status,
        q=q,
        start_date=start_dt,
        end_date=end_dt
    )
    
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 1
    
    pagination = Pagination(
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages
    )
    
    decisions = await decision_summaries(db, items, current_user)
    declarations = await declaration_summaries(db, items)
    return InspectionListResponse(
        items=[InspectionListItem.model_validate(item).model_copy(
            update={**decisions.get(item.id, {}), **declarations[item.id],
                    "can_delete": can_delete_dossier(current_user, item)}) for item in items],
        pagination=pagination
    )

class WorkflowCounts(BaseModel):
    total: int
    states: dict[str, int]
    assessments: dict[str, int]
    decisions: dict[str, int]
    dossiers_with_history: int


@router.get("/summary", response_model=WorkflowCounts)
async def get_workflow_counts(current_user: User = Depends(require_user), db: AsyncSession = Depends(get_db)):
    return await workflow_counts(db, current_user)


@router.get("/locations", response_model=LocationMarkersResponse)
async def get_inspection_locations_endpoint(
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1, le=1000),
    compliance_status: Optional[str] = None,
    assessment_state: Optional[str] = None,
    manufacturer_name: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get geo-tagged inspection locations for map markers.
    """
    from datetime import datetime
    
    start_dt = None
    if start_date:
        try:
            start_dt = datetime.fromisoformat(start_date)
        except ValueError:
            pass
            
    end_dt = None
    if end_date:
        try:
            end_dt = datetime.fromisoformat(end_date)
        except ValueError:
            pass
            
    is_admin = current_user.role == "ADMIN"
    officer_id = current_user.officer_profile.id if current_user.role in ["OFFICER", "ADMIN"] and getattr(current_user, 'officer_profile', None) else None
    
    from app.repositories.inspection_repository import list_inspection_locations
    items, total_items = await list_inspection_locations(
        db=db,
        officer_id=officer_id,
        is_admin=is_admin,
        page=page,
        page_size=page_size,
        compliance_status=compliance_status,
        assessment_state=assessment_state,
        manufacturer_name=manufacturer_name,
        start_date=start_dt,
        end_date=end_dt
    )
    
    total_pages = math.ceil(total_items / page_size) if total_items > 0 else 1
    
    pagination = Pagination(
        page=page,
        page_size=page_size,
        total_items=total_items,
        total_pages=total_pages
    )
    
    from app.schemas.inspection import LocationMarker
    decisions = await decision_summaries(db, items, current_user)
    declarations = await declaration_summaries(db, items)
    markers = []
    for item in items:
        summary = declarations[item.id]
        markers.append(LocationMarker(
            inspection_id=item.id,
            latitude=item.latitude,
            longitude=item.longitude,
            inspection_date=item.inspection_date,
            manufacturer=summary["manufacturer_name"],
            manufacturer_source=summary["manufacturer_source"],
            inspection_code=item.inspection_code,
            product_name_ai=summary["product_name_ai"],
            product_category_ai=summary["product_category_ai"],
            compliance_status=item.compliance_status,
            assessment_state=item.assessment_state,
            processing_status=item.processing_status,
            **decisions.get(item.id, {}),
        ))
        
    return LocationMarkersResponse(
        items=markers,
        pagination=pagination
    )

@router.delete("/{inspection_id}", status_code=204)
async def delete_inspection_endpoint(
    inspection_id: UUID,
    current_user: User = Depends(require_officer),
    db: AsyncSession = Depends(get_db),
):
    await delete_dossier(db, current_user, inspection_id)


@router.get("/{inspection_id}", response_model=InspectionDetailResponse)
async def get_inspection_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get inspection details.
    """
    inspection = await service_get_inspection(db, current_user, inspection_id)
    summary = (await declaration_summaries(db, [inspection]))[inspection.id]
    return InspectionDetailResponse.model_validate(inspection).model_copy(update=summary)

async def read_image_upload(image: UploadFile) -> bytes:
    from app.core.config import settings
    return await image.read(settings.MAX_IMAGE_SIZE_MB * 1024 * 1024 + 1)


@router.post("/{inspection_id}/images", response_model=InspectionImageResponse, status_code=status.HTTP_201_CREATED)
async def upload_inspection_image_endpoint(
    inspection_id: str,
    image: UploadFile = File(...),
    image_type: str = Form("OTHER"),
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Upload an image for an inspection.
    """
    file_content = await read_image_upload(image)
    inspection_image = await upload_inspection_image(
        db=db,
        current_user=current_user,
        inspection_id=inspection_id,
        file_content=file_content,
        original_filename=image.filename,
        content_type=image.content_type,
        image_type=image_type
    )
    return inspection_image

@router.post("/{inspection_id}/extract", response_model=InspectionDetailResponse)
@router.post("/{inspection_id}/analyze", deprecated=True, response_model=InspectionDetailResponse)
async def analyze_inspection_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Extract and persist declarations and OCR evidence for an inspection.
    """
    return await process_inspection_analysis(
        db=db,
        inspection_id=inspection_id,
        current_user=current_user,
        ai_client=ai_client_instance
    )
@router.get("/{inspection_id}/violations", response_model=list[ViolationResponse])
async def get_inspection_violations_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get violations for an inspection.
    """
    inspection = await service_get_inspection(db, current_user, inspection_id)
    return inspection.violations

@router.get("/{inspection_id}/evidence", response_model=list[EvidenceResponse])
async def get_inspection_evidence_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get evidence chain for an inspection.
    """
    inspection = await service_get_inspection(db, current_user, inspection_id)
    return inspection.active_evidence

@router.post("/{inspection_id}/report", response_model=ReportResponse, status_code=status.HTTP_201_CREATED)
async def generate_inspection_report_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Generate a Markdown report for the given inspection from persisted data.
    """
    report = await generate_report_for_inspection(db, current_user, inspection_id)
    return report

@router.get("/{inspection_id}/report", response_model=ReportResponse)
async def get_inspection_report_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Get the latest generated report metadata for the given inspection.
    """
    report = await get_latest_report_for_inspection(db, current_user, inspection_id)
    return report

@router.patch("/{inspection_id}/review-status", response_model=InspectionDetailResponse, deprecated=True)
async def update_review_status_endpoint(
    inspection_id: str,
    status_update: ReviewStatusUpdate,
    current_user: User = Depends(require_officer),
    db: AsyncSession = Depends(get_db),
):
    if status_update.status not in ("NOT_REQUIRED", "PENDING", "REVIEWED", "LOCKED", "REJECTED"):
        raise HTTPException(400, "Invalid review status")
    if status_update.status == "LOCKED":
        await lock_dossier(db, inspection_id, current_user, status_update)
    else:
        inspection = await writable_inspection(db, current_user, inspection_id)
        previous = inspection.review_status
        if previous != status_update.status:
            inspection.review_status = status_update.status
            await create_audit_log(db, current_user.id, "REVIEW_STATUS_CHANGED", inspection.id,
                                   {"previous": previous, "new": status_update.status})
    await db.commit()
    return await service_get_inspection(db, current_user, inspection_id)


class EvidenceChange(BaseModel):
    reason: str = Field(min_length=1, max_length=5000)


@router.post("/{inspection_id}/images/{image_id}/archive", status_code=204)
async def archive_image_endpoint(
    inspection_id: str, image_id: UUID, body: EvidenceChange,
    current_user: User = Depends(require_officer), db: AsyncSession = Depends(get_db),
):
    await archive_inspection_image(db, current_user, inspection_id, image_id, body.reason)


@router.post("/{inspection_id}/images/{image_id}/replace", response_model=InspectionImageResponse, status_code=201)
async def replace_image_endpoint(
    inspection_id: str, image_id: UUID, image: UploadFile = File(...),
    reason: str = Form(..., min_length=1, max_length=5000),
    current_user: User = Depends(require_officer), db: AsyncSession = Depends(get_db),
):
    return await upload_inspection_image(
        db, current_user, inspection_id, await read_image_upload(image), image.filename, image.content_type,
        replaced_id=image_id, reason=reason,
    )


@router.get("/{inspection_id}/images/{image_id}/file")
async def get_inspection_image_file_endpoint(
    inspection_id: str,
    image_id: UUID,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    Serve raw packaging image file.
    """
    import os
    from fastapi import HTTPException
    from fastapi.responses import FileResponse
    from app.models.inspection_image import InspectionImage
    from sqlalchemy import select
    from app.core.config import settings

    inspection = await service_get_inspection(db, current_user, inspection_id)

    result = await db.execute(
        select(InspectionImage).where(
            InspectionImage.id == image_id,
            InspectionImage.inspection_id == inspection.id
        )
    )
    image = result.scalars().first()
    if not image:
        raise HTTPException(status_code=404, detail="Image record not found")

    file_path = image.storage_path
    if not os.path.isabs(file_path):
        candidates = [
            os.path.join(settings.ABSOLUTE_UPLOAD_DIR, os.path.basename(file_path)),
            file_path
        ]
        for c in candidates:
            if os.path.exists(c):
                file_path = c
                break

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Image file not found on disk")

    return FileResponse(file_path, media_type=image.mime_type or "image/jpeg")

@router.get("/{inspection_id}/report/download")
async def download_inspection_report_endpoint(
    inspection_id: str,
    version: int | None = Query(None, ge=1),
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db),
):
    """Download the current dossier or a stored report version."""
    import os
    from fastapi.responses import FileResponse, Response
    from app.models.report import Report
    from sqlalchemy import select
    from app.core.config import settings

    inspection = await service_get_inspection(db, current_user, inspection_id)
    if version is None:
        content = await generate_markdown_report(db, inspection) + await workflow_summary(db, inspection)
        return Response(content, media_type="text/markdown", headers={"Content-Disposition": 'attachment; filename="inspection.md"'})

    report = await db.scalar(select(Report).where(Report.inspection_id == inspection.id, Report.version == version))
    if not report:
        raise HTTPException(404, "Report version not found")

    file_path = report.report_path
    if not os.path.isabs(file_path):
        candidates = [
            os.path.join(settings.ABSOLUTE_UPLOAD_DIR, os.path.basename(file_path)),
            file_path
        ]
        for c in candidates:
            if os.path.exists(c):
                file_path = c
                break

    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="Report file not found on disk")

    filename = os.path.basename(file_path)
    return FileResponse(
        file_path,
        media_type="text/markdown",
        filename=filename
    )

@router.post("/{inspection_id}/notice", response_model=NoticeResponse)
async def create_notice_endpoint(
    inspection_id: str,
    data: NoticeCreate,
    current_user: User = Depends(require_officer),
    db: AsyncSession = Depends(get_db)
):
    """
    Issue a new enforcement notice for an inspection.
    """
    from fastapi import HTTPException
    
    # Verify authority and serialize with lock/reassignment
    inspection = await writable_inspection(db, current_user, inspection_id)
    if not inspection:
        raise HTTPException(status_code=404, detail="Inspection not found")
        
    # Fetch officer profile
    from app.models.officer import Officer
    from sqlalchemy import select
    query_officer = select(Officer).where(Officer.user_id == current_user.id)
    result_officer = await db.execute(query_officer)
    officer_profile = result_officer.scalars().first()
    if not officer_profile:
        raise HTTPException(status_code=403, detail="Officer profile not found")

    notice = EnforcementNotice(
        inspection_id=inspection.id,
        officer_id=officer_profile.id,
        status="ISSUED",
        remarks=data.remarks
    )
    db.add(notice)
    await db.flush()
    await create_audit_log(db, current_user.id, "NOTICE_ISSUED", inspection.id, {"notice_id": str(notice.id)})
    await db.commit()
    await db.refresh(notice)
    return notice

@router.get("/{inspection_id}/notices", response_model=list[NoticeResponse])
async def list_notices_endpoint(
    inspection_id: str,
    current_user: User = Depends(require_user),
    db: AsyncSession = Depends(get_db)
):
    """
    List notices for an inspection.
    """
    from sqlalchemy import select
    
    inspection = await service_get_inspection(db, current_user, inspection_id)
    
    query = select(EnforcementNotice).where(EnforcementNotice.inspection_id == inspection.id)
    result = await db.execute(query)
    notices = result.scalars().all()
    return list(notices)

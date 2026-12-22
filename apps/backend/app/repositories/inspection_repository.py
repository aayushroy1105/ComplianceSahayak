from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import case, func, exc
from sqlalchemy.orm import selectinload
from typing import Optional, Tuple, Sequence
from uuid import UUID
import random
import string
from datetime import datetime, timezone
import logging
from app.models.inspection import Inspection
from app.models.workflow import Assessment, DeclarationRevision, LegalRuleset, OfficerDecision

logger = logging.getLogger(__name__)

def generate_inspection_code() -> str:
    # Generates a code like INS-20260906-A3B4C5
    date_str = datetime.now(timezone.utc).strftime("%Y%m%d")
    random_str = ''.join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"INS-{date_str}-{random_str}"

async def create_inspection(db: AsyncSession, inspection: Inspection) -> Inspection:
    max_retries = 3
    for attempt in range(max_retries):
        if not inspection.inspection_code:
            inspection.inspection_code = generate_inspection_code()
        
        db.add(inspection)
        try:
            await db.flush()
            return inspection
        except exc.IntegrityError as e:
            await db.rollback()
            if "inspections_inspection_code_key" in str(e):
                logger.warning(f"Inspection code collision on {inspection.inspection_code}, retrying...")
                inspection.inspection_code = None # Reset for next iteration
                continue
            else:
                raise e
    raise Exception("Failed to generate a unique inspection code after max retries")

async def get_inspection(
    db: AsyncSession, identifier: UUID | str, *, for_update: bool = False,
    officer_id: UUID | None = None,
) -> Inspection | None:
    key = Inspection.id if isinstance(identifier, UUID) else Inspection.inspection_code
    query = select(Inspection).where(key == identifier).options(
        selectinload(Inspection.images),
        selectinload(Inspection.declarations),
        selectinload(Inspection.violations).selectinload(Inspection.violations.property.mapper.class_.corrective_actions),
        selectinload(Inspection.evidence),
        selectinload(Inspection.product),
        selectinload(Inspection.manufacturer),
    )
    if officer_id is not None:
        query = query.where(Inspection.officer_id == officer_id)
    if for_update:
        query = query.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(query)


def current_decision_outcome():
    # Assessment state is the maintained list projection. The dossier and lock
    # resolve the complete evidence manifest before treating it as current.
    latest_revision = (
        select(DeclarationRevision.id).where(DeclarationRevision.inspection_id == Inspection.id)
        .order_by(DeclarationRevision.number.desc()).limit(1).correlate(Inspection).scalar_subquery()
    )
    return (
        select(OfficerDecision.outcome).join(Assessment, OfficerDecision.assessment_id == Assessment.id)
        .where(OfficerDecision.inspection_id == Inspection.id, OfficerDecision.officer_id == Inspection.officer_id,
               Inspection.assessment_state == "CURRENT", Assessment.revision_id == latest_revision,
               Assessment.evidence_revision == Inspection.evidence_revision,
               Assessment.legal_version == select(LegalRuleset.version).where(LegalRuleset.id == 1).scalar_subquery())
        .order_by(OfficerDecision.sequence.desc()).limit(1).correlate(Inspection).scalar_subquery()
    )


def decision_count():
    return (select(func.count(OfficerDecision.id)).where(OfficerDecision.inspection_id == Inspection.id)
            .correlate(Inspection).scalar_subquery())


async def workflow_counts(db, actor):
    rows = select(
        Inspection.assessment_state.label("state"),
        Inspection.compliance_status.label("assessment"),
        current_decision_outcome().label("decision"),
        decision_count().label("decision_count"),
    )
    if actor.role != "ADMIN":
        rows = rows.where(Inspection.officer_id == actor.officer_profile.id) if actor.officer_profile else rows.where(False)
    dossiers = rows.subquery()
    result = await db.execute(select(
        dossiers.c.state, dossiers.c.assessment, dossiers.c.decision,
        func.count().label("total"),
        func.count().filter(dossiers.c.decision_count > case((dossiers.c.decision.is_not(None), 1), else_=0)).label("historical"),
    ).group_by(dossiers.c.state, dossiers.c.assessment, dossiers.c.decision))
    counts = {"total": 0, "states": {}, "assessments": {}, "decisions": {}, "dossiers_with_history": 0}
    for state, assessment, decision, total, historical in result:
        counts["total"] += total
        counts["dossiers_with_history"] += historical
        for group, key in (("states", state), ("decisions", decision),
                           ("assessments", assessment if state == "CURRENT" else None)):
            if key:
                counts[group][key] = counts[group].get(key, 0) + total
    return counts


async def decision_summaries(db, inspections, actor):
    if not inspections:
        return {}
    query = select(Inspection.id, current_decision_outcome(), decision_count()).where(
        Inspection.id.in_([inspection.id for inspection in inspections]))
    if actor.role != "ADMIN":
        query = query.where(Inspection.officer_id == actor.officer_profile.id)
    rows = await db.execute(query)
    return {identifier: {"current_officer_decision": outcome, "historical_officer_decisions": count - int(outcome is not None)}
            for identifier, outcome, count in rows}


async def list_inspections(
    db: AsyncSession,
    officer_id: Optional[UUID] = None,
    is_admin: bool = False,
    page: int = 1,
    page_size: int = 20,
    compliance_status: Optional[str] = None,
    assessment_state: Optional[str] = None,
    processing_status: Optional[str] = None,
    q: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
) -> Tuple[Sequence[Inspection], int]:
    
    from sqlalchemy.orm import selectinload
    query = select(Inspection).options(
        selectinload(Inspection.manufacturer),
        selectinload(Inspection.violations)
    )
    
    if not is_admin and officer_id is None:
        query = query.where(False)
    elif not is_admin:
        query = query.where(Inspection.officer_id == officer_id)

    if assessment_state:
        query = query.where(Inspection.assessment_state == assessment_state)
    if compliance_status:
        query = query.where(Inspection.compliance_status == compliance_status)
    if processing_status:
        query = query.where(Inspection.processing_status == processing_status)
    if q:
        # Search by inspection_code (case-insensitive)
        query = query.where(Inspection.inspection_code.ilike(f"%{q}%"))
    if start_date:
        query = query.where(Inspection.created_at >= start_date)
    if end_date:
        query = query.where(Inspection.created_at <= end_date)
    # Get total count
    count_query = select(func.count()).select_from(query.subquery())
    total_items_result = await db.execute(count_query)
    total_items = total_items_result.scalar() or 0
    
    # Pagination
    offset = (page - 1) * page_size
    query = query.order_by(Inspection.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    return items, total_items

async def list_inspection_locations(
    db: AsyncSession,
    officer_id: Optional[UUID] = None,
    is_admin: bool = False,
    page: int = 1,
    page_size: int = 100,
    compliance_status: Optional[str] = None,
    assessment_state: Optional[str] = None,
    manufacturer_name: Optional[str] = None,
    start_date: Optional[datetime] = None,
    end_date: Optional[datetime] = None
) -> Tuple[Sequence[Inspection], int]:
    
    from sqlalchemy.orm import selectinload
    query = select(Inspection).where(Inspection.latitude.between(-90, 90), Inspection.longitude.between(-180, 180)).options(
        selectinload(Inspection.manufacturer),
        selectinload(Inspection.violations)
    )
    
    if not is_admin and officer_id is None:
        query = query.where(False)
    elif not is_admin:
        query = query.where(Inspection.officer_id == officer_id)

    if assessment_state:
        query = query.where(Inspection.assessment_state == assessment_state)
    if compliance_status:
        query = query.where(Inspection.compliance_status == compliance_status)
    
    if manufacturer_name:
        from app.models.manufacturer import Manufacturer
        query = query.join(Manufacturer, Inspection.manufacturer_id == Manufacturer.id).where(
            Manufacturer.name.ilike(f"%{manufacturer_name}%")
        )
        
    if start_date:
        query = query.where(Inspection.inspection_date >= start_date)
    if end_date:
        query = query.where(Inspection.inspection_date <= end_date)
        
    query = query.options(selectinload(Inspection.manufacturer))
        
    count_query = select(func.count()).select_from(query.subquery())
    total_items = (await db.execute(count_query)).scalar() or 0
    
    offset = (page - 1) * page_size
    query = query.order_by(Inspection.created_at.desc()).offset(offset).limit(page_size)
    
    result = await db.execute(query)
    items = result.scalars().all()
    
    return items, total_items

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import and_, case, func
from typing import List, Dict, Any
from uuid import UUID

from app.models.manufacturer import Manufacturer
from app.models.inspection import Inspection
from app.models.violation import Violation
from app.repositories.inspection_repository import current_decision_outcome, decision_count

async def get_repeat_offender_analytics(db: AsyncSession, officer_id: UUID | None = None) -> List[Dict[str, Any]]:
    current_decision = current_decision_outcome()
    # 1. Base stats per manufacturer
    # We outer join to include manufacturers with 0 inspections, or inner join if we only want offenders.
    # The requirement is "repeat-offenders", so let's only include those with inspections.
    stats_query = (
        select(
            Manufacturer.id.label('manufacturer_id'),
            Manufacturer.name.label('manufacturer_name'),
            func.count(func.distinct(Inspection.id)).label('total_inspections'),
            func.count(func.distinct(Violation.id)).label('total_violations'),
            func.count(func.distinct(Violation.id)).filter(Violation.status == "CONFIRMED").label("confirmed_violations"),
            func.count(func.distinct(Inspection.id)).filter(Inspection.assessment_state == "CURRENT").label("assessed"),
            func.count(func.distinct(Inspection.id)).filter(and_(
                Inspection.assessment_state == "CURRENT", Inspection.compliance_status == "INCONCLUSIVE"
            )).label("inconclusive"),
            func.count(func.distinct(Inspection.id)).filter(Inspection.assessment_state == "PENDING").label("pending"),
            func.count(func.distinct(Inspection.id)).filter(Inspection.assessment_state == "STALE").label("stale"),
            func.count(func.distinct(Inspection.id)).filter(Inspection.assessment_state == "LEGACY").label("legacy"),
            func.count(func.distinct(Inspection.id)).filter(current_decision.is_not(None)).label("current_decisions"),
            func.count(func.distinct(Inspection.id)).filter(
                decision_count() > case((current_decision.is_not(None), 1), else_=0)
            ).label("historical_decisions"),
            func.max(Inspection.inspection_date).label('latest_inspection')
        )
        .select_from(Manufacturer)
        .join(Inspection, Inspection.manufacturer_id == Manufacturer.id)
        .outerjoin(Violation, Violation.inspection_id == Inspection.id)
        .group_by(Manufacturer.id)
    )
    
    if officer_id is not None:
        stats_query = stats_query.where(Inspection.officer_id == officer_id)
    stats_result = await db.execute(stats_query)
    manufacturers_stats = {
        row.manufacturer_id: {
            "manufacturer_id": row.manufacturer_id,
            "manufacturer_name": row.manufacturer_name,
            "total_inspections": row.total_inspections,
            "total_violations": row.total_violations,
            "confirmed_violations": row.confirmed_violations,
            "assessed_inspections": row.assessed,
            "unassessed_inspections": row.total_inspections - row.assessed,
            "inconclusive_inspections": row.inconclusive,
            "pending_inspections": row.pending,
            "stale_inspections": row.stale,
            "legacy_inspections": row.legacy,
            "inspections_with_current_decision": row.current_decisions,
            "inspections_with_historical_decisions": row.historical_decisions,
            "assessment_coverage": row.assessed / row.total_inspections,
            "latest_inspection": row.latest_inspection,
            "repeat_violation_count": 0,
            "top_violation_codes": []
        }
        for row in stats_result.all()
    }
    
    # 2. Violation frequencies per manufacturer
    freq_query = (
        select(
            Inspection.manufacturer_id,
            Violation.violation_code,
            func.count(func.distinct(Inspection.id)).label('inspection_count')
        )
        .select_from(Violation)
        .join(Inspection, Inspection.id == Violation.inspection_id)
        .where(Inspection.manufacturer_id.isnot(None))
        .group_by(Inspection.manufacturer_id, Violation.violation_code)
    )
    
    if officer_id is not None:
        freq_query = freq_query.where(Inspection.officer_id == officer_id)
    freq_result = await db.execute(freq_query)
    
    # Process frequencies
    from collections import defaultdict
    freqs = defaultdict(list)
    
    for row in freq_result.all():
        m_id = row.manufacturer_id
        code = row.violation_code
        count = row.inspection_count
        
        freqs[m_id].append({"code": code, "count": count})
        
        if count > 1:
            # It's a repeat violation
            if m_id in manufacturers_stats:
                manufacturers_stats[m_id]["repeat_violation_count"] += 1
                
    # Assign top violations and compliance summary
    analytics_list = []
    for m_id, stats in manufacturers_stats.items():
        m_freqs = freqs.get(m_id, [])
        # Sort by count desc
        m_freqs.sort(key=lambda x: x["count"], reverse=True)
        stats["top_violation_codes"] = [f["code"] for f in m_freqs[:3]]  # top 3
        
        analytics_list.append(stats)
        
    # Sort analytics list by repeat violations desc, total violations desc
    analytics_list.sort(key=lambda x: (x["repeat_violation_count"], x["total_violations"]), reverse=True)
    
    return analytics_list

from pydantic import BaseModel, ConfigDict
from uuid import UUID
from datetime import datetime
from typing import List, Optional

class ViolationFrequency(BaseModel):
    violation_code: str
    count: int

class ManufacturerAnalytics(BaseModel):
    manufacturer_id: UUID
    manufacturer_name: str
    total_inspections: int
    total_violations: int
    repeat_violation_count: int
    top_violation_codes: List[str]
    latest_inspection: Optional[datetime]
    confirmed_violations: int
    assessed_inspections: int
    unassessed_inspections: int
    inconclusive_inspections: int
    pending_inspections: int
    stale_inspections: int
    legacy_inspections: int
    inspections_with_current_decision: int
    inspections_with_historical_decisions: int
    assessment_coverage: float  # Fraction with a current assessment.
    
    model_config = ConfigDict(from_attributes=True)

class AnalyticsRepeatOffendersResponse(BaseModel):
    offenders: List[ManufacturerAnalytics]

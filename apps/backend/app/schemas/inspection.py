from pydantic import BaseModel, ConfigDict, Field
from datetime import datetime
from uuid import UUID
from typing import Optional, List, Dict, Any, Union

class InspectionImageResponse(BaseModel):
    id: UUID
    image_type: str
    original_filename: Optional[str]
    mime_type: str
    file_size: int
    uploaded_at: datetime
    added_revision: int | None = None
    archived_revision: int | None = None
    uploaded_by: UUID | None = None

    model_config = ConfigDict(from_attributes=True)

class InspectionCreateRequest(BaseModel):
    latitude: Optional[float] = Field(None, ge=-90, le=90)
    longitude: Optional[float] = Field(None, ge=-180, le=180)
    location_text: Optional[str] = None
    inspection_date: Optional[datetime] = None
    officer_notes: Optional[str] = None
    product_id: Optional[UUID] = None
    manufacturer_id: Optional[UUID] = None

class InspectionCreateResponse(BaseModel):
    id: UUID
    inspection_code: str
    processing_status: str
    compliance_status: Optional[str]
    assessment_state: str = "PENDING"
    review_status: str
    image: Optional[InspectionImageResponse] = None
    latitude: Optional[float]
    longitude: Optional[float]
    location_text: Optional[str]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class DecisionSummary(BaseModel):
    current_officer_decision: Optional[str] = None
    historical_officer_decisions: int = 0

class InspectionListItem(DecisionSummary):
    id: UUID
    can_delete: bool = False
    inspection_code: str
    processing_status: str
    compliance_status: Optional[str]
    assessment_state: str = "PENDING"
    review_status: str
    product_name_ai: Optional[str] = None
    product_category_ai: Optional[str] = None
    signals: Optional[List[str]] = None
    classification_method: Optional[str] = None
    manufacturer_name: Optional[str] = None
    manufacturer_source: Optional[str] = None
    violation_count: int = 0
    latitude: Optional[float]
    longitude: Optional[float]
    location_text: Optional[str]
    inspection_date: Optional[datetime]
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class Pagination(BaseModel):
    page: int
    page_size: int
    total_items: int
    total_pages: int

class InspectionListResponse(BaseModel):
    items: List[InspectionListItem]
    pagination: Pagination

class LocationMarker(DecisionSummary):
    inspection_id: UUID
    latitude: float
    longitude: float
    inspection_date: Optional[datetime]
    manufacturer: Optional[str]
    manufacturer_source: Optional[str] = None
    inspection_code: Optional[str] = None
    product_name_ai: Optional[str] = None
    product_category_ai: Optional[str] = None
    compliance_status: Optional[str]
    assessment_state: str = "PENDING"
    processing_status: str

    model_config = ConfigDict(from_attributes=True)

class LocationMarkersResponse(BaseModel):
    items: List[LocationMarker]
    pagination: Pagination

class DeclarationResponse(BaseModel):
    id: UUID
    field_name: str
    raw_value: Optional[str]
    normalized_value: Union[str, float, int, None]
    normalized_unit: Optional[str] = None
    confidence: float
    extraction_status: str
    bounding_box: Optional[List[float]] = None
    source_image_id: Optional[UUID] = None
    
    model_config = ConfigDict(from_attributes=True)

class CorrectiveActionResponse(BaseModel):
    id: UUID
    violation_reference: str
    action_text: str
    status: str
    
    model_config = ConfigDict(from_attributes=True)

class ViolationResponse(BaseModel):
    id: UUID
    violation_code: str
    rule_id: str
    rule_version: Optional[str] = None
    severity: Optional[str]
    description: str
    confidence: Optional[float]
    evidence_references: List[str]
    status: str
    corrective_actions: List[CorrectiveActionResponse] = []
    
    model_config = ConfigDict(from_attributes=True)

class EvidenceResponse(BaseModel):
    id: UUID
    evidence_id_ai: str
    evidence_type: str
    ocr_text: Optional[str]
    bounding_box: Optional[List[float]] = None
    image_id: Optional[UUID] = None
    declaration_reference: Optional[str]
    rule_id: Optional[str]
    description: Optional[str]
    
    model_config = ConfigDict(from_attributes=True)

    # Additional schemas for detailed GET response (omitted some parts for brevity in this mock)
class InspectionDetailResponse(BaseModel):
    id: UUID
    officer_id: UUID | None = None
    inspection_code: str
    processing_status: str
    compliance_status: Optional[str]
    assessment_state: str = "PENDING"
    review_status: str
    review_required: Optional[bool]
    review_reason: Optional[str]
    
    latitude: Optional[float]
    longitude: Optional[float]
    location_text: Optional[str]
    inspection_date: Optional[datetime]
    created_at: datetime
    updated_at: datetime
    
    product_name_ai: Optional[str] = None
    manufacturer_name: Optional[str] = None
    manufacturer_source: Optional[str] = None
    product_category_ai: Optional[str] = None
    signals: Optional[List[str]] = None
    classification_method: Optional[str] = None
    
    images: List[InspectionImageResponse] = Field(default_factory=list, validation_alias="active_images")
    archived_images: List[InspectionImageResponse] = Field(default_factory=list)
    declarations: List[DeclarationResponse] = Field(default_factory=list, validation_alias="active_declarations")
    violations: List[ViolationResponse] = []
    evidence: List[EvidenceResponse] = Field(default_factory=list, validation_alias="active_evidence")

    model_config = ConfigDict(from_attributes=True)


class LockRequest(BaseModel):
    assessment_id: UUID | None = None
    decision_id: UUID | None = None
    acknowledge_inconclusive: bool = False


class ReviewStatusUpdate(LockRequest):
    status: str

from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional

class TextBlock(BaseModel):
    text: str
    confidence: float
    bbox: List[int]  # [x, y, x2, y2] in decoded-image boundary coords
    ocr_pass: Optional[str] = None

class ExtractResponse(BaseModel):
    success: bool
    image_id: str
    text_blocks: List[TextBlock]
    ocr_model_version: str
    processing_time_ms: int
    mock: bool = False
    error_message: Optional[str] = None
    quality_warnings: List[str] = Field(default_factory=list)
    ocr_metrics: Optional[Dict[str, Any]] = None

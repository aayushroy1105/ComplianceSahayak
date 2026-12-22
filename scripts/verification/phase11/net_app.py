import os
from sqlalchemy.ext.asyncio import create_async_engine
from app.core.config import settings
from app.db import session
from app.backend_api import app
from app.api.routes import inspections

session.AsyncSessionLocal.configure(bind=create_async_engine(
    settings.SQLALCHEMY_DATABASE_URI, pool_size=int(os.getenv("PILOT_POOL_SIZE", "1")), max_overflow=0, pool_timeout=0.3,
))

async def synthetic_analysis(*, images_data, scan_id, metadata):
    response = inspections.ai_client_instance._generate_mock_response(scan_id)
    source = metadata["image_ids"][0]
    declaration = response.declarations[0].model_copy(update={"field_name": "PRODUCT_NAME"})
    response.declarations = [declaration]
    declaration.raw_value = "Synthetic OCR product"
    declaration.normalized_value = "Synthetic OCR product"
    declaration.extraction_status = "FOUND"
    declaration.source_image_id = source
    response.raw_ocr_blocks = [{"text": "Synthetic OCR product", "source_image_id": source,
                                "bbox": [10, 10, 100, 40], "confidence": 0.96}]
    return response

inspections.ai_client_instance.analyze = synthetic_analysis

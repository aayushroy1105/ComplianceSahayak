from fastapi import APIRouter, Form, UploadFile, File, HTTPException
from ocr_api.schemas import ExtractResponse, TextBlock
from ocr_api.paddle_engine import ocr_engine

router = APIRouter()

@router.get("/health")
async def health_check():
    return {
        "status": "ok", 
        "service": "ocr_engine",
        "model_initialized": getattr(ocr_engine, 'initialized', False)
    }

@router.post("/extract", response_model=ExtractResponse)
async def extract_text(
    scan_id: str = Form(None),
    request_id: str = Form(None),
    image: UploadFile = File(...)
):
    ident = scan_id or request_id
    if not ident:
        raise HTTPException(status_code=400, detail="Must provide scan_id or request_id")
        
    if not image:
        raise HTTPException(status_code=400, detail="Image is required")
        
    try:
        image_bytes = await image.read()
        detailed = ocr_engine.extract_text_detailed(image_bytes)
        
        text_blocks = [TextBlock(**b) for b in detailed["blocks"]]
        
        return ExtractResponse(
            success=True,
            image_id=ident,
            text_blocks=text_blocks,
            ocr_model_version=ocr_engine.version,
            processing_time_ms=detailed["processing_time_ms"],
            quality_warnings=detailed.get("quality_warnings", []),
            ocr_metrics=detailed.get("metrics"),
        )
    except ValueError as e:
        message = str(e)
    except Exception as e:
        message = f"OCR Inference failed: {str(e)}"

    return ExtractResponse(
        success=False,
        image_id=ident,
        text_blocks=[],
        ocr_model_version="error",
        processing_time_ms=0,
        error_message=message,
    )

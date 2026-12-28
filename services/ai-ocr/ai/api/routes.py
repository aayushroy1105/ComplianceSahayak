import tempfile
import os
import re
import json
import math
import shutil
import time
from fastapi import APIRouter, Depends, Form, UploadFile, File, Request
from typing import Optional, List, Sequence
from PIL import Image, ImageEnhance, ImageOps
from schemas.base import AnalyzeResponse, Declaration, ModelInfo, Product, PackageContext, Applicability, Compliance, Evidence
from core.config import settings
from core.logging import log_event
from api.errors import AIAPIException
from core.vision import validate_image, assess_image_quality, preprocess_image, PreprocessingConfig, ImageQualityStatus
from api.dependencies import (
    get_ocr_client, get_extractor, get_product_classifier,
    get_context_classifier, get_applicability_engine,
    get_retriever, get_rule_engine, get_llm_generator
)
from services.extraction.dot_matrix import recover_dot_matrix_blocks
from services.extraction.vision import read_with_vision

router = APIRouter()


def _clamp_and_round_outward(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    width: int,
    height: int,
) -> Optional[List[int]]:
    """Clamp continuous XYXY coordinates to [0, width] x [0, height] and round outward."""
    if width <= 0 or height <= 0:
        return None
    vals = (x1, y1, x2, y2)
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in vals):
        return None

    x_min, x_max = min(float(x1), float(x2)), max(float(x1), float(x2))
    y_min, y_max = min(float(y1), float(y2)), max(float(y1), float(y2))

    cx1 = max(0.0, min(float(width), x_min))
    cy1 = max(0.0, min(float(height), y_min))
    cx2 = max(0.0, min(float(width), x_max))
    cy2 = max(0.0, min(float(height), y_max))

    if cx1 >= cx2 or cy1 >= cy2:
        return None

    ix1 = max(0, min(width, math.floor(cx1)))
    iy1 = max(0, min(height, math.floor(cy1)))
    ix2 = max(0, min(width, math.ceil(cx2)))
    iy2 = max(0, min(height, math.ceil(cy2)))

    if ix1 >= ix2 or iy1 >= iy2:
        return None
    return [ix1, iy1, ix2, iy2]


def _is_valid_bbox(bbox: object) -> bool:
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return False
    return all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in bbox)


def restore_fallback_crop_bbox(
    bbox: Sequence[float],
    *,
    side: str,
    proc_w: int,
    proc_h: int,
) -> Optional[List[int]]:
    """Restore a bbox from a rotated, 2x-scaled edge crop into [0, proc_w] x [0, proc_h]."""
    if proc_w <= 0 or proc_h <= 0 or not _is_valid_bbox(bbox):
        return None

    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    bx1, by1, bx2, by2 = min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
    if bx1 >= bx2 or by1 >= by2:
        return None

    if side == "right":
        crop_x = int(proc_w * 0.75)
        crop_w = proc_w - crop_x
        if crop_w <= 0:
            return None
        scaled_h = float(proc_h * 2)
        # Forward was crop -> 2x scale -> ROTATE_270 (90 deg CW: (x, y) -> (H - y, x)).
        # Inverse rotation: (sx, sy) = (y', scaled_h - x')
        sx1, sy1 = by1, scaled_h - bx2
        sx2, sy2 = by2, scaled_h - bx1
        offset_x = float(crop_x)
    elif side == "left":
        crop_w = int(proc_w * 0.25)
        if crop_w <= 0:
            return None
        scaled_w = float(crop_w * 2)
        # Forward was crop -> 2x scale -> ROTATE_90 (90 deg CCW: (x, y) -> (y, W - x)).
        # Inverse rotation: (sx, sy) = (scaled_w - y', x')
        sx1, sy1 = scaled_w - by2, bx1
        sx2, sy2 = scaled_w - by1, bx2
        offset_x = 0.0
    else:
        raise ValueError(f"Unsupported fallback crop side: {side!r}")

    # Undo 2x Lanczos scaling, then add crop offset in the processed frame.
    px1 = (sx1 / 2.0) + offset_x
    py1 = sy1 / 2.0
    px2 = (sx2 / 2.0) + offset_x
    py2 = sy2 / 2.0
    return _clamp_and_round_outward(px1, py1, px2, py2, proc_w, proc_h)


def scale_bbox_to_original_frame(
    bbox: Sequence[float],
    *,
    proc_w: int,
    proc_h: int,
    orig_w: int,
    orig_h: int,
) -> Optional[List[int]]:
    """Map a bbox from [0, proc_w] x [0, proc_h] to [0, orig_w] x [0, orig_h]."""
    if proc_w <= 0 or proc_h <= 0 or orig_w <= 0 or orig_h <= 0 or not _is_valid_bbox(bbox):
        return None

    x1, y1, x2, y2 = float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])
    cx1 = max(0.0, min(float(proc_w), min(x1, x2)))
    cy1 = max(0.0, min(float(proc_h), min(y1, y2)))
    cx2 = max(0.0, min(float(proc_w), max(x1, x2)))
    cy2 = max(0.0, min(float(proc_h), max(y1, y2)))
    if cx1 >= cx2 or cy1 >= cy2:
        return None

    if proc_w == orig_w and proc_h == orig_h:
        return _clamp_and_round_outward(cx1, cy1, cx2, cy2, orig_w, orig_h)

    scale_x = float(orig_w) / float(proc_w)
    scale_y = float(orig_h) / float(proc_h)
    return _clamp_and_round_outward(
        cx1 * scale_x,
        cy1 * scale_y,
        cx2 * scale_x,
        cy2 * scale_y,
        orig_w,
        orig_h,
    )


def _normalize_id_slots(raw_items: List[object], image_count: int) -> List[str]:
    """Strip entries, drop empty-only lists, and preserve positional mapping."""
    stripped = [str(item).strip() if item is not None else "" for item in raw_items]
    non_blank = [s for s in stripped if s]
    if not non_blank:
        return []
    if len(non_blank) == image_count:
        return non_blank
    return stripped


def _resolve_request_image_ids(
    image_count: int,
    scan_id: str,
    metadata: Optional[str],
    image_ids_form: Optional[List[str]],
) -> List[str]:
    """Resolve per-image source identifiers preserving input image order."""
    form_slots: List[str] = []
    if image_ids_form:
        raw_form_items: List[object] = list(image_ids_form)
        if len(image_ids_form) == 1 and image_ids_form[0].strip().startswith("["):
            try:
                parsed = json.loads(image_ids_form[0])
                if isinstance(parsed, list):
                    raw_form_items = parsed
            except (ValueError, TypeError):
                pass
        form_slots = _normalize_id_slots(raw_form_items, image_count)

    meta_slots: List[str] = []
    if metadata:
        try:
            meta_dict = json.loads(metadata)
            if isinstance(meta_dict, dict) and isinstance(meta_dict.get("image_ids"), list):
                meta_slots = _normalize_id_slots(meta_dict["image_ids"], image_count)
        except (ValueError, TypeError):
            pass

    resolved: List[str] = []
    for idx in range(image_count):
        form_val = form_slots[idx] if idx < len(form_slots) else ""
        meta_val = meta_slots[idx] if idx < len(meta_slots) else ""
        if form_val:
            resolved.append(form_val)
        elif meta_val:
            resolved.append(meta_val)
        elif image_count == 1:
            resolved.append(scan_id)
        else:
            resolved.append(f"{scan_id}_img_{idx}")
    return resolved


def _get_display_oriented_size(image_path: str) -> tuple[int, int]:
    with Image.open(image_path) as im:
        try:
            im = ImageOps.exif_transpose(im)
        except Exception:
            pass
        return im.size

@router.get("/health")
async def health_check(request: Request):
    app = request.app
    
    legal_index_ready = False
    if hasattr(app.state, 'indexer'):
        try:
            # Perform a lightweight query or status check to confirm index is alive and queryable
            legal_index_ready = app.state.indexer.health_check()
        except Exception:
            legal_index_ready = False
            
    log_event("health_check", status="OK", legal_index_ready=legal_index_ready)
    return {
        "status": "ok", 
        "service": settings.PROJECT_NAME, 
        "version": settings.VERSION,
        "legal_index_ready": legal_index_ready
    }

@router.post("/ai/extract", response_model=AnalyzeResponse, name="extract_package")
@router.post("/ai/analyze", response_model=AnalyzeResponse)
async def analyze_package(
    request: Request,
    scan_id: str = Form(...),
    images: List[UploadFile] = File(None),
    metadata: Optional[str] = Form(None),
    image_ids: Optional[List[str]] = Form(None),
    ocr_client = Depends(get_ocr_client),
    extractor = Depends(get_extractor),
    product_classifier = Depends(get_product_classifier),
    context_classifier = Depends(get_context_classifier),
    applicability_engine = Depends(get_applicability_engine),
    retriever = Depends(get_retriever),
    rule_engine = Depends(get_rule_engine),
    llm_generator = Depends(get_llm_generator)
):
    extraction_only = request.scope["route"].name == "extract_package"
    log_event("analyze_package_start", scan_id=scan_id)
    
    if not scan_id:
        log_event("analyze_package_error", reason="missing_scan_id")
        raise AIAPIException(category="INVALID_REQUEST", detail="scan_id is required")

    if not images or len(images) == 0:
        log_event("analyze_package_error", reason="missing_image")
        raise AIAPIException(category="INVALID_IMAGE", detail="at least one image file is required")

    # MOCK MODE BYPASS
    if settings.MOCK_AI:
        log_event("analyze_package_mock", scan_id=scan_id)
        response = AnalyzeResponse(
            success=True,
            scan_id=scan_id,
            product=Product(
                product_name="Unknown", 
                product_category="mock_category", 
                classification_confidence=0.99
            ),
            package_context=PackageContext(
                package_context="mock_context", 
                context_confidence=0.99,
                relevant_metadata={}
            ),
            declarations=[],
            applicability=Applicability(status="REVIEW_REQUIRED", applicable_rule_ids=[]),
            compliance=Compliance(status="INCONCLUSIVE"),
            violations=[],
            corrective_actions=[],
            legal_references=[],
            evidence=[],
            review_required=True,
            review_reason="LOW_IMAGE_QUALITY",
            model_info=ModelInfo(
                ocr_version="mock",
                classification_model_version="mock",
                embedding_model_version="mock",
                llm_version="mock",
                rag_version="mock",
                rule_engine_version="mock",
                legal_corpus_version="mock"
            )
        )
        log_event("analyze_package_complete", scan_id=scan_id, mock=True)
        return response

    # REAL PIPELINE ORCHESTRATION
    # Check index readiness first
    legal_index_ready = False
    if not extraction_only and hasattr(request.app.state, 'indexer'):
        try:
            legal_index_ready = request.app.state.indexer.health_check()
        except Exception:
            pass
            
    if not extraction_only and not legal_index_ready:
        log_event("analyze_package_error", reason="legal_index_unavailable")
        return AnalyzeResponse(
            success=False,
            scan_id=scan_id,
            product=Product(product_name="Unknown", product_category="Unknown", classification_confidence=0.0),
            package_context=PackageContext(package_context="Unknown", context_confidence=0.0, relevant_metadata={}),
            declarations=[],
            applicability=Applicability(status="REVIEW_REQUIRED", applicable_rule_ids=[]),
            compliance=Compliance(status="INCONCLUSIVE"),
            violations=[],
            corrective_actions=[],
            legal_references=[],
            evidence=[],
            review_required=True,
            review_reason="LEGAL_CONTEXT_INSUFFICIENT",
            model_info=ModelInfo(
                ocr_version="v1",
                classification_model_version="v1",
                embedding_model_version="v1",
                llm_version="v1",
                rag_version="v1",
                rule_engine_version="v1",
                legal_corpus_version="v1"
            )
        )

    temp_paths = []
    processed_paths = []
    all_ocr_blocks = []
    read_photos = {}
    valid_images = 0
    ocr_versions = set()
    failed_images = []
    resolved_image_ids = _resolve_request_image_ids(len(images), scan_id, metadata, image_ids)
    
    deadline = time.monotonic() + settings.AI_REQUEST_BUDGET_S
    try:
        # Loop through all provided images
        for img_idx, img in enumerate(images):
            current_image_id = resolved_image_ids[img_idx]
            fd, temp_path = tempfile.mkstemp(suffix=".jpg")
            temp_paths.append(temp_path)
            
            # A. File Handling & Vision (Phase 2)
            with os.fdopen(fd, "wb") as buffer:
                shutil.copyfileobj(img.file, buffer)
                
            val_res = validate_image(temp_path)
            if not val_res.is_valid:
                log_event("image_validation_failed", scan_id=scan_id, image_idx=img_idx, error=val_res.error_message)
                failed_images.append({"image_id": current_image_id, "reason": "INVALID_IMAGE"})
                continue # Skip invalid images rather than failing the whole inspection
            valid_images += 1
                
            qual_res = assess_image_quality(temp_path)
            if qual_res.status == ImageQualityStatus.POOR:
                log_event("image_quality_poor", scan_id=scan_id, image_idx=img_idx)
                # We can still try OCR, but confidence might be lower
                
            prep_config = PreprocessingConfig(max_dimension=1920, upscale_factor=1.0, apply_grayscale=False, apply_contrast_enhancement=True)
            processed_path = temp_path + f"_processed_{img_idx}.jpg"
            processed_paths.append(processed_path)
            prep_res = preprocess_image(temp_path, processed_path, prep_config)
            
            target_image_path = processed_path if prep_res.success else temp_path
            if prep_res.success and prep_res.original_dimensions and prep_res.processed_dimensions:
                orig_w, orig_h = prep_res.original_dimensions
                proc_w, proc_h = prep_res.processed_dimensions
            else:
                orig_w, orig_h = _get_display_oriented_size(target_image_path)
                proc_w, proc_h = orig_w, orig_h

            if time.monotonic() >= deadline:
                log_event("ocr_request_budget_exhausted", scan_id=scan_id, image_idx=img_idx)
                failed_images.append({"image_id": current_image_id, "reason": "TIME_LIMIT"})
                continue

            # B. OCR (Phase 3)
            try:
                ocr_result = await ocr_client.extract_text(target_image_path, current_image_id)
                if version := ocr_result.get("ocr_model_version"):
                    ocr_versions.add(version)
                blocks = [dict(b) for b in ocr_result.get("text_blocks", [])]
                
                # Vertical Text Fallback: If OCR is nearly empty OR missing critical tokens (MRP, Date)
                horizontal_text = " ".join([b.get("text", "") for b in blocks])
                needs_rotation = False
                
                # Token-aware checks for MRP and Dates
                mrp_pattern = re.compile(r'\b(m\.?r\.?p\.?|rs\.?|₹|inr)\b', re.IGNORECASE)
                date_pattern = re.compile(r'\b(exp|expiry|mf|mfg|mfd)\b', re.IGNORECASE)
                
                if not mrp_pattern.search(horizontal_text) or not date_pattern.search(horizontal_text):
                    needs_rotation = True
                    
                if (len(blocks) < 3 or needs_rotation) and time.monotonic() < deadline:
                    try:
                        with Image.open(target_image_path) as im:
                            im = ImageOps.exif_transpose(im)
                            w, h = im.size
                            
                            # RIGHT EDGE CROP (25%) -> Rotate 270 (90 deg CW)
                            right_box = (int(w * 0.75), 0, w, h)
                            right_edge = im.crop(right_box)
                            right_edge = right_edge.resize((right_edge.width * 2, right_edge.height * 2), Image.Resampling.LANCZOS)
                            right_edge = ImageEnhance.Contrast(right_edge).enhance(1.5)
                            right_edge = ImageEnhance.Sharpness(right_edge).enhance(2.0)
                            right_rot = right_edge.transpose(Image.ROTATE_270)
                            right_path = target_image_path + "_right_rot.jpg"
                            right_rot.save(right_path)
                            temp_paths.append(right_path)
                            
                            # LEFT EDGE CROP (25%) -> Rotate 90 (90 deg CCW)
                            left_box = (0, 0, int(w * 0.25), h)
                            left_edge = im.crop(left_box)
                            left_edge = left_edge.resize((left_edge.width * 2, left_edge.height * 2), Image.Resampling.LANCZOS)
                            left_edge = ImageEnhance.Contrast(left_edge).enhance(1.5)
                            left_edge = ImageEnhance.Sharpness(left_edge).enhance(2.0)
                            left_rot = left_edge.transpose(Image.ROTATE_90)
                            left_path = target_image_path + "_left_rot.jpg"
                            left_rot.save(left_path)
                            temp_paths.append(left_path)
                            
                        ocr_right = await ocr_client.extract_text(right_path, current_image_id)
                        ocr_left = await ocr_client.extract_text(left_path, current_image_id)
                        
                        existing_texts = set([re.sub(r'[^a-z0-9]', '', b.get("text", "").lower()) for b in blocks])
                        for side, crop_ocr in (("right", ocr_right), ("left", ocr_left)):
                            for fb in crop_ocr.get("text_blocks", []):
                                norm_fb = re.sub(r'[^a-z0-9]', '', fb.get("text", "").lower())
                                if len(norm_fb) > 2 and norm_fb not in existing_texts:
                                    fb_copy = dict(fb)
                                    if fb_copy.get("bbox") is not None:
                                        fb_copy["bbox"] = restore_fallback_crop_bbox(
                                            fb_copy["bbox"],
                                            side=side,
                                            proc_w=w,
                                            proc_h=h,
                                        )
                                    blocks.append(fb_copy)
                                    existing_texts.add(norm_fb)
                                
                    except Exception as fallback_e:
                        log_event("ocr_fallback_rotation_error", detail=str(fallback_e))

                # Targeted high-resolution dot-matrix crop recovery (only when date/MRP labels lack reliable values)
                try:
                    dm_blocks = [] if time.monotonic() >= deadline else await recover_dot_matrix_blocks(
                        ocr_client=ocr_client,
                        target_image_path=target_image_path,
                        existing_blocks=blocks,
                        current_image_id=current_image_id,
                        proc_w=proc_w,
                        proc_h=proc_h,
                    )
                    if dm_blocks:
                        blocks.extend(dm_blocks)
                except Exception as dm_e:
                    log_event("ocr_dot_matrix_recovery_error", detail=str(dm_e))

                for b in blocks:
                    if b.get("bbox") is not None:
                        b["bbox"] = scale_bbox_to_original_frame(
                            b["bbox"],
                            proc_w=proc_w,
                            proc_h=proc_h,
                            orig_w=orig_w,
                            orig_h=orig_h,
                        )
                    b["source_image_id"] = current_image_id

                all_ocr_blocks.extend(blocks)
                if blocks:
                    read_photos[current_image_id] = temp_path
                if not any(str(block.get("text") or "").strip() for block in blocks):
                    failed_images.append({"image_id": current_image_id, "reason": "NO_READABLE_TEXT"})
            except AIAPIException as e:
                if e.category == "OCR_FAILURE":
                    log_event("ocr_failure_mapped", scan_id=scan_id, image_idx=img_idx, detail=e.detail)
                    failed_images.append({"image_id": current_image_id, "reason": "OCR_FAILURE"})
                    continue
                raise e

        if not all_ocr_blocks:
            log_event("ocr_failure_all_images", scan_id=scan_id)
            reason = "OCR_UNCERTAIN" if valid_images else "INVALID_IMAGE"
            result = _build_inconclusive_response(scan_id, reason)
            if extraction_only:
                result.extraction_outcome = "FAILED"
                result.extraction_diagnostics = {"images": failed_images}
            return result
            
        # C. Extraction & Classification (Phase 4 & 5)
        declarations = extractor.extract(all_ocr_blocks, image_id=scan_id)
        vision = None
        if extraction_only:
            declarations, vision = await read_with_vision(declarations, all_ocr_blocks, read_photos, deadline)
        product = product_classifier.classify(declarations, all_ocr_blocks)
        package_context = context_classifier.classify(declarations, all_ocr_blocks)
        
        if extraction_only:
            result = _build_inconclusive_response(scan_id, "AWAITING_ASSESSMENT")
            useful = any(d.extraction_status == "FOUND" and d.raw_value for d in declarations)
            result.extraction_outcome = "SUCCESS" if useful and not failed_images else "PARTIAL"
            result.extraction_diagnostics = {"images": failed_images, **({"vision": vision} if vision else {})}
            result.product = Product.model_validate(product.model_dump())
            result.package_context = PackageContext.model_validate(package_context.model_dump())
            result.declarations = [Declaration.model_validate(d.model_dump()) for d in declarations]
            result.evidence = [
                Evidence(
                    evidence_id=f"OCR_{d.field_name}",
                    image_id=d.source_image_id,
                    evidence_type="OCR_TEXT",
                    ocr_text=d.source_text or d.raw_value,
                    bounding_box=d.value_bounding_box or d.bounding_box,
                    declaration_reference=d.field_name,
                )
                for d in declarations if d.source_image_id and d.bounding_box and (d.raw_value or d.source_text)
            ]
            result.model_info = ModelInfo(
                ocr_version=", ".join(sorted(ocr_versions)) if ocr_versions else "unknown",
                classification_model_version=product.classification_method or "unknown",
                embedding_model_version="not_run",
                llm_version=(f"vision:{os.path.basename(settings.VLM_MODEL_DIR.rstrip('/'))}"
                             if vision and vision["status"] == "ran" else "not_run"),
                rag_version="not_run",
                rule_engine_version="not_run",
                legal_corpus_version="not_used",
            )
            result.raw_ocr_blocks = all_ocr_blocks
            return result

        # D. Applicability (Phase 6)
        applicability = applicability_engine.evaluate(product, package_context)
        
        # E. RAG Retrieval (Phase 7)
        # We query based on product/context to get relevant semantic matches, filtered by applicability
        query = f"Rules for {product.product_category} {package_context.package_context}"
        retrieval = retriever.retrieve(query=query, applicability_result=applicability, k=5)
        
        # F. Rule Engine (Phase 8)
        compliance, violations, evidence, rev_req, rev_reason = rule_engine.evaluate(
            declarations=declarations,
            applicability=applicability,
            retrieval=retrieval,
            package_context=package_context
        )

        # Propagate declaration-level NEEDS_REVIEW (e.g. unreadable/low-confidence dot-matrix dates)
        needs_review_fields = [d.field_name for d in declarations if getattr(d, "review_status", None) == "NEEDS_REVIEW"]
        if needs_review_fields and not rev_req:
            rev_req = True
            rev_reason = rev_reason or f"NEEDS_REVIEW:{','.join(needs_review_fields)}"
        
        # G. LLM Advisory (Phase 9)
        corrective_actions = []
        if compliance.status == "NON_COMPLIANT":
            corrective_actions = llm_generator.generate_corrections(violations=violations, retrieval=retrieval)
            
        model_info = ModelInfo(
            ocr_version="v1.0",
            classification_model_version="v1.0",
            embedding_model_version="v1.0",
            llm_version="mock_v1",
            rag_version="v1.0",
            rule_engine_version="v1.0",
            legal_corpus_version="v1.0"
        )
        
        response = AnalyzeResponse(
            success=True,
            scan_id=scan_id,
            product=product.model_dump() if hasattr(product, 'model_dump') else product.dict(),
            package_context=package_context.model_dump() if hasattr(package_context, 'model_dump') else package_context.dict(),
            declarations=[d.model_dump() if hasattr(d, 'model_dump') else d.dict() for d in declarations],
            applicability={"status": "REVIEW_REQUIRED" if applicability.status == "INSUFFICIENT_CONTEXT" else applicability.status, "applicable_rule_ids": applicability.applicable_rule_ids},
            compliance={"status": compliance.status},
            violations=[v.model_dump() if hasattr(v, 'model_dump') else v.dict() for v in violations],
            corrective_actions=[c.model_dump() if hasattr(c, 'model_dump') else c.dict() for c in corrective_actions],
            legal_references=[], # Could map from retrieval if needed, but keeping simple
            evidence=[e.model_dump() if hasattr(e, 'model_dump') else e.dict() for e in evidence],
            review_required=rev_req,
            review_reason=rev_reason,
            model_info=model_info,
            raw_ocr_blocks=all_ocr_blocks
        )
        
        log_event("analyze_package_complete", scan_id=scan_id, mock=False, compliance=compliance.status)
        return response

    finally:
        for p in temp_paths + processed_paths:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass


def _build_inconclusive_response(scan_id: str, review_reason: str) -> AnalyzeResponse:
    return AnalyzeResponse(
        success=True,
        scan_id=scan_id,
        product=Product(product_name="Unknown", product_category="UNKNOWN", classification_confidence=0.0),
        package_context=PackageContext(package_context="UNKNOWN", context_confidence=0.0, relevant_metadata={}),
        declarations=[],
        applicability=Applicability(status="REVIEW_REQUIRED", applicable_rule_ids=[], candidate_rule_ids=[]),
        compliance=Compliance(status="INCONCLUSIVE"),
        violations=[],
        corrective_actions=[],
        legal_references=[],
        evidence=[],
        review_required=True,
        review_reason=review_reason,
        model_info=ModelInfo(
            ocr_version="v1.0",
            classification_model_version="v1.0",
            embedding_model_version="v1.0",
            llm_version="mock_v1",
            rag_version="v1.0",
            rule_engine_version="v1.0",
            legal_corpus_version="v1.0"
        )
    )

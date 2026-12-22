"""Targeted high-resolution dot-matrix crop recovery and variant comparison.

Invoked only when initial OCR detects explicit date (Mfg/Exp) or MRP labels
without reliable corresponding values. Evaluates general upscaling, blur+contrast,
and sharpen+contrast variants, maps coordinates back to the processed image frame,
and records cross-variant agreement so low-confidence/disagreeing dot-matrix digits
are gated into NEEDS_REVIEW rather than silently accepted.
"""

from __future__ import annotations

import os
import re
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from services.extraction.lexicon import has_field_label
from services.extraction.parsers.date_parser import is_referential_date_prose, parse_date_detailed
from services.extraction.parsers.mrp_parser import parse_mrp_detailed


def _extract_xyxy(raw_bbox: Any) -> Optional[Tuple[float, float, float, float]]:
    if not raw_bbox or not isinstance(raw_bbox, (list, tuple)):
        return None
    try:
        if len(raw_bbox) == 4 and all(isinstance(v, (int, float)) for v in raw_bbox):
            x1, y1, x2, y2 = [float(v) for v in raw_bbox]
            return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))
        if len(raw_bbox) >= 4 and isinstance(raw_bbox[0], (list, tuple)):
            xs = [float(p[0]) for p in raw_bbox]
            ys = [float(p[1]) for p in raw_bbox]
            return (min(xs), min(ys), max(xs), max(ys))
    except (TypeError, ValueError, IndexError):
        return None
    return None


def find_missing_date_or_price_label_roi(
    blocks: List[Dict[str, Any]],
    proc_w: int,
    proc_h: int,
) -> Optional[Tuple[int, int, int, int]]:
    """Return a single merged processed-frame ROI to the right of dangling date/MRP labels."""
    if not blocks or proc_w <= 0 or proc_h <= 0:
        return None

    # Check whether valid dates or MRP are already present inline
    has_mfg_val = any(
        parse_date_detailed(b.get("text", ""), (b.get("text") or "").lower(), "MANUFACTURING_DATE")["status"] == "FOUND"
        for b in blocks
    )
    has_exp_val = any(
        parse_date_detailed(b.get("text", ""), (b.get("text") or "").lower(), "EXPIRY_DATE")["status"] == "FOUND"
        for b in blocks
    )
    has_mrp_val = any(
        parse_mrp_detailed(b.get("text", ""), (b.get("text") or "").lower())["status"] == "FOUND"
        for b in blocks
    )

    target_label_boxes: List[Tuple[float, float, float, float]] = []
    for b in blocks:
        txt = str(b.get("text") or "").strip()
        if not txt:
            continue
        box = _extract_xyxy(b.get("bbox"))
        if not box:
            continue

        need_mfg = (not has_mfg_val) and has_field_label(txt, "MANUFACTURING_DATE") and not is_referential_date_prose(txt)
        need_exp = (not has_exp_val) and has_field_label(txt, "EXPIRY_DATE") and not is_referential_date_prose(txt)
        need_mrp = (not has_mrp_val) and has_field_label(txt, "MRP")
        if need_mfg or need_exp or need_mrp:
            target_label_boxes.append(box)

    if not target_label_boxes:
        return None

    max_label_x2 = max(b[2] for b in target_label_boxes)
    min_y1 = min(b[1] for b in target_label_boxes)
    max_y2 = max(b[3] for b in target_label_boxes)
    avg_h = sum(max(8.0, b[3] - b[1]) for b in target_label_boxes) / len(target_label_boxes)

    # Value column sits immediately to the right of the label column (or slightly below)
    crop_x1 = max(0, int(max_label_x2 - 0.5 * avg_h))
    crop_x2 = min(proc_w, int(max(max_label_x2 + max(180.0, 0.55 * proc_w), proc_w * 0.92)))
    crop_y1 = max(0, int(min_y1 - 0.8 * avg_h))
    crop_y2 = min(proc_h, int(max_y2 + 1.4 * avg_h))

    if (crop_x2 - crop_x1) < 30 or (crop_y2 - crop_y1) < 16:
        return None
    return (crop_x1, crop_y1, crop_x2, crop_y2)


def generate_dot_matrix_variants(crop_im: Image.Image) -> List[Tuple[str, float, Image.Image]]:
    """Build general upscaling/blur/contrast/sharpen variants for dot-matrix ink."""
    scale = 2.0
    w2 = max(1, int(round(crop_im.width * scale)))
    h2 = max(1, int(round(crop_im.height * scale)))
    up2 = crop_im.resize((w2, h2), Image.Resampling.LANCZOS)

    blur_con = ImageEnhance.Contrast(up2.filter(ImageFilter.GaussianBlur(radius=1.0))).enhance(2.0)
    sharp_con = ImageEnhance.Contrast(ImageEnhance.Sharpness(up2).enhance(2.0)).enhance(1.6)
    return [
        ("lanczos_2x", scale, up2),
        ("blur_contrast_2x", scale, blur_con),
        ("sharpen_contrast_2x", scale, sharp_con),
    ]


def _norm_token(text: str) -> str:
    return re.sub(r"[^a-z0-9./]", "", (text or "").strip().lower())


async def recover_dot_matrix_blocks(
    ocr_client: Any,
    target_image_path: str,
    existing_blocks: List[Dict[str, Any]],
    current_image_id: str,
    proc_w: int,
    proc_h: int,
) -> List[Dict[str, Any]]:
    """Run targeted high-res OCR variants on missing date/MRP regions and score consensus."""
    roi = find_missing_date_or_price_label_roi(existing_blocks, proc_w, proc_h)
    if roi is None:
        return []

    crop_x1, crop_y1, crop_x2, crop_y2 = roi
    temp_files: List[str] = []
    variant_hits: List[Dict[str, Any]] = []

    try:
        with Image.open(target_image_path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            crop_im = im.crop((crop_x1, crop_y1, crop_x2, crop_y2))
            variants = generate_dot_matrix_variants(crop_im)

        for v_name, scale, v_im in variants:
            fd, v_path = tempfile.mkstemp(suffix=f"_{v_name}.png")
            os.close(fd)
            temp_files.append(v_path)
            v_im.save(v_path)

            res = await ocr_client.extract_text(v_path, current_image_id)
            for tb in res.get("text_blocks", []):
                txt = str(tb.get("text") or "").strip()
                if not txt:
                    continue
                box = _extract_xyxy(tb.get("bbox"))
                if not box:
                    continue
                mapped = [
                    round(crop_x1 + box[0] / scale, 2),
                    round(crop_y1 + box[1] / scale, 2),
                    round(crop_x1 + box[2] / scale, 2),
                    round(crop_y1 + box[3] / scale, 2),
                ]
                variant_hits.append(
                    {
                        "text": txt,
                        "confidence": float(tb.get("confidence", 0.0) or 0.0),
                        "bbox": mapped,
                        "source_image_id": current_image_id,
                        "is_dot_matrix_recovery": True,
                        "ocr_variant": v_name,
                        "_norm": _norm_token(txt),
                    }
                )
    except Exception:
        return []
    finally:
        for p in temp_files:
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass

    if not variant_hits:
        return []

    # Count distinct variants agreeing on each normalized token and keep highest-confidence representative
    by_norm: Dict[str, List[Dict[str, Any]]] = {}
    for h in variant_hits:
        k = h["_norm"]
        if not k:
            continue
        by_norm.setdefault(k, []).append(h)

    recovered: List[Dict[str, Any]] = []
    for k, group in by_norm.items():
        agree_variants = len({g["ocr_variant"] for g in group})
        best = max(group, key=lambda g: g["confidence"])
        best_out = {
            "text": best["text"],
            "confidence": best["confidence"],
            "bbox": best["bbox"],
            "source_image_id": best["source_image_id"],
            "is_dot_matrix_recovery": True,
            "ocr_variant": best["ocr_variant"],
            "variant_agreement": agree_variants,
        }
        recovered.append(best_out)

    return recovered

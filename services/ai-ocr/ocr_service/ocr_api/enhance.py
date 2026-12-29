"""Targeted multi-scale tiling, ROI upscaling, orientation retry, geometric deduplication,
and image-quality heuristics for PP-OCRv6 packaging recognition (W1).

All crop and rotation coordinate transforms operate in the continuous pixel-boundary
frame [0, W] x [0, H] consistent with ocr_api/geometry.py.
"""

from __future__ import annotations

import math
import re
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from ocr_api.geometry import AffineMatrix2x3, bbox_iou, validate_bbox, validate_dimensions

_DECLARATION_KEYWORD_RE = re.compile(
    r"(?:₹|\b(?:m\.?r\.?p\.?|rs\.?|inr|price|incl(?:usive)?|taxes|m\.?f\.?[dg]\.?|"
    r"e\.?x\.?p\.?|best\s+before|use\s+by|use\s+before|batch|lot|net|wt\.?|qty\.?|"
    r"care|e-?mail|tel\.?|phone|toll)\b|@)",
    re.IGNORECASE,
)

_CODING_OR_NUMERIC_RE = re.compile(r"(?:\d[\d/:.\-]{2,}|[A-Z]\d{2,}|[#*@]\s*\d)")

_DATE_OR_PRICE_STRUCT_RE = re.compile(
    r"(?:\d{1,2}[-/.]\d{1,2}[-/.]\d{2,4}|\d{1,2}[-/.]\d{2,4}|\d+\.\d{2}|(?:rs\.?|inr|₹)\s*\d{2,})",
    re.IGNORECASE,
)

_DM_ANCHOR_RE = re.compile(
    r"\b(?:m\.?f\.?[dg]\.?|pkd\.?|e\.?x\.?p\.?(?:iry)?|batch|lot|coding\s*area|see\s+below|see\s+above|m\.?r\.?p\.?)\b",
    re.IGNORECASE,
)

_DM_COMPLETE_PRICE_RE = re.compile(r"(?:\d{2,}\.\d{2}|\b\d{3,}\b)")
_DM_CLEAN_DATE_RE = re.compile(r"\d{1,2}[-/.]\d{2,4}")
_DM_SMEARED_MRP_RE = re.compile(r"(?:\bm\.?r\.?p\.?\s*[.:]?\s*\d{1,2}\s*$|@\s*\d{2,4}\.\d{2}\b)", re.IGNORECASE)


def build_crop_affine(
    x0: float,
    y0: float,
    scale_x: float,
    scale_y: float,
    rot_cw: int,
    crop_w: int,
    crop_h: int,
) -> AffineMatrix2x3:
    """Build forward 2x3 boundary-frame affine mapping [0, W]x[0, H] -> crop -> scale -> rot_cw.

    Inverse mapping via app.geometry.invert_polygon(..., affine_matrix=M) recovers exact
    original decoded-image boundary coordinates [0, W] x [0, H].
    """
    sx = float(scale_x)
    sy = float(scale_y)
    if not (math.isfinite(sx) and math.isfinite(sy)) or sx <= 0.0 or sy <= 0.0:
        raise ValueError(f"Invalid scale ({scale_x}, {scale_y})")
    cw, ch = validate_dimensions(crop_w, crop_h)
    pw = cw * sx
    ph = ch * sy
    xo = float(x0)
    yo = float(y0)
    deg = int(rot_cw) % 360
    if deg == 0:
        return [
            [sx, 0.0, -sx * xo],
            [0.0, sy, -sy * yo],
        ]
    if deg == 90:
        return [
            [0.0, -sy, ph + sy * yo],
            [sx, 0.0, -sx * xo],
        ]
    if deg == 180:
        return [
            [-sx, 0.0, pw + sx * xo],
            [0.0, -sy, ph + sy * yo],
        ]
    if deg == 270:
        return [
            [0.0, sy, -sy * yo],
            [-sx, 0.0, pw + sx * xo],
        ]
    raise ValueError(f"rot_cw must be one of 0, 90, 180, 270; got {rot_cw}")


def apply_unsharp_enhance(
    crop_bgr: np.ndarray,
    scale: float = 2.0,
    max_dim: int = 1280,
) -> Tuple[np.ndarray, float, float]:
    """Scale crop with unsharp masking (upscale) or INTER_AREA (downscale), capped at max_dim."""
    ch, cw = crop_bgr.shape[:2]
    max_side = max(1, cw, ch)
    eff_scale = min(float(scale), float(max_dim) / float(max_side))
    if abs(eff_scale - 1.0) > 1e-6:
        new_w = max(1, int(round(cw * eff_scale)))
        new_h = max(1, int(round(ch * eff_scale)))
        interp = cv2.INTER_CUBIC if eff_scale > 1.0 else cv2.INTER_AREA
        resized = cv2.resize(crop_bgr, (new_w, new_h), interpolation=interp)
    else:
        resized = crop_bgr
        new_w, new_h = cw, ch

    if eff_scale > 1.0 + 1e-6:
        gaussian = cv2.GaussianBlur(resized, (0, 0), 2.0)
        out = cv2.addWeighted(resized, 1.5, gaussian, -0.5, 0)
    else:
        out = resized
    return out, float(new_w) / float(cw), float(new_h) / float(ch)


def apply_dot_matrix_enhance(
    crop_bgr: np.ndarray,
    scale: float = 3.0,
    max_dim: int = 1280,
    *,
    invert: bool = False,
) -> Tuple[np.ndarray, float, float]:
    """Upscale and enhance dot-matrix/inkjet crops with CLAHE and morphological stroke bridging."""
    ch, cw = crop_bgr.shape[:2]
    max_side = max(1, cw, ch)
    eff_scale = min(float(scale), float(max_dim) / float(max_side))
    if abs(eff_scale - 1.0) > 1e-6:
        new_w = max(1, int(round(cw * eff_scale)))
        new_h = max(1, int(round(ch * eff_scale)))
        interp = cv2.INTER_CUBIC if eff_scale > 1.0 else cv2.INTER_AREA
        resized = cv2.resize(crop_bgr, (new_w, new_h), interpolation=interp)
    else:
        resized = crop_bgr
        new_w, new_h = cw, ch

    gray = cv2.cvtColor(resized, cv2.COLOR_BGR2GRAY)
    if invert:
        gray = 255 - gray

    clahe = cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    # Opening on dark-ink grayscale bridges gaps between broken foreground dots
    bridged = cv2.morphologyEx(clahe, cv2.MORPH_OPEN, kernel)
    blended = cv2.addWeighted(clahe, 0.55, bridged, 0.45, 0)
    blurred = cv2.GaussianBlur(blended, (0, 0), 1.2)
    sharp = cv2.addWeighted(blended, 1.35, blurred, -0.35, 0)
    out = cv2.cvtColor(sharp, cv2.COLOR_GRAY2BGR)
    return out, float(new_w) / float(cw), float(new_h) / float(ch)


def plan_tiles(
    w: int,
    h: int,
    pass1_blocks: Sequence[Dict[str, Any]],
    *,
    min_long_side: int = 2000,
    tile_size: int = 1280,
    overlap: float = 0.2,
    max_tiles: int = 4,
    small_text_frac: float = 0.012,
) -> List[Tuple[int, int, int, int]]:
    """Plan overlapping tiles ONLY for high-resolution images with tiny or sparse Pass-1 detections."""
    if w <= 0 or h <= 0 or max(w, h) < min_long_side or max_tiles <= 0:
        return []

    heights = sorted(
        float(b["bbox"][3] - b["bbox"][1])
        for b in pass1_blocks
        if b.get("bbox") and len(b["bbox"]) == 4 and (b["bbox"][3] - b["bbox"][1]) > 0
    )
    med_h = heights[len(heights) // 2] if heights else 0.0
    low_block_count = len(pass1_blocks) < 5
    small_text = bool(heights) and (med_h < small_text_frac * float(h))
    if not (low_block_count or small_text):
        return []

    if max_tiles >= 4:
        # 2x2 overlapping quadrant coverage sized >= tile_size to avoid cutting text across seams
        ov = max(0.05, min(0.4, overlap))
        tw = min(w, max(tile_size, int(math.ceil(w * (0.5 + ov * 0.5)))))
        th = min(h, max(tile_size, int(math.ceil(h * (0.5 + ov * 0.5)))))
        xs = [0] if tw >= w else [0, w - tw]
        ys = [0] if th >= h else [0, h - th]
        tiles: List[Tuple[int, int, int, int]] = []
        for y0 in ys:
            for x0 in xs:
                tiles.append((x0, y0, min(w, x0 + tw), min(h, y0 + th)))
        return tiles[:max_tiles]

    # General stride fallback when max_tiles < 4
    stride = max(64, int(round(tile_size * (1.0 - overlap))))
    tiles = []
    for y0 in range(0, h, stride):
        y1 = min(h, y0 + tile_size)
        for x0 in range(0, w, stride):
            x1 = min(w, x0 + tile_size)
            tiles.append((x0, y0, x1, y1))
            if len(tiles) >= max_tiles:
                return tiles
    return tiles


def _boxes_overlap_or_close(a: Tuple[int, int, int, int], b: Tuple[int, int, int, int], pad: int = 12) -> bool:
    return not (
        a[2] + pad < b[0]
        or b[2] + pad < a[0]
        or a[3] + pad < b[1]
        or b[3] + pad < a[1]
    )


def plan_rois(
    pass1_blocks: Sequence[Dict[str, Any]],
    w: int,
    h: int,
    *,
    small_text_frac: float = 0.012,
    max_rois: int = 4,
) -> List[Tuple[int, int, int, int]]:
    """Plan high-res upscaled ROIs around small, low-confidence, or declaration-keyword blocks."""
    if w <= 0 or h <= 0 or max_rois <= 0 or not pass1_blocks:
        return []

    raw_candidates: List[Tuple[float, Tuple[int, int, int, int]]] = []
    img_area = float(w * h)
    for b in pass1_blocks:
        bb = b.get("bbox")
        if not bb or len(bb) != 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bb]
        bw, bh = x2 - x1, y2 - y1
        if bw <= 0 or bh <= 0:
            continue
        txt = str(b.get("text") or "").strip()
        conf = float(b.get("confidence") or 0.0)
        is_small = bh < small_text_frac * float(h)
        is_low_conf = conf < 0.80
        is_decl_kw = bool(_DECLARATION_KEYWORD_RE.search(txt))
        if not (is_small or is_low_conf or is_decl_kw):
            continue

        # Expand asymmetrically rightward & vertically to capture adjacent MRP/date values
        pad_l = max(24, int(1.0 * bh))
        pad_r = max(140 if is_decl_kw else 40, int(max(0.8 * bw, 4.0 * bh)))
        pad_v = max(18, int(1.5 * bh))
        rx1 = max(0, x1 - pad_l)
        ry1 = max(0, y1 - pad_v)
        rx2 = min(w, x2 + pad_r)
        ry2 = min(h, y2 + pad_v)
        area = float((rx2 - rx1) * (ry2 - ry1))
        if (rx2 - rx1) < 20 or (ry2 - ry1) < 12 or area > 0.65 * img_area:
            continue
        prio = (2.0 if is_decl_kw else 0.0) + (1.5 if is_low_conf else 0.0) + (1.0 if is_small else 0.0)
        raw_candidates.append((prio, (rx1, ry1, rx2, ry2)))

    if not raw_candidates:
        return []

    raw_candidates.sort(key=lambda item: item[0], reverse=True)
    merged: List[Tuple[int, int, int, int]] = []
    for _, box in raw_candidates:
        combined = box
        new_merged: List[Tuple[int, int, int, int]] = []
        for ex in merged:
            if _boxes_overlap_or_close(combined, ex, pad=10):
                u = (min(combined[0], ex[0]), min(combined[1], ex[1]), max(combined[2], ex[2]), max(combined[3], ex[3]))
                if float((u[2] - u[0]) * (u[3] - u[1])) <= 0.65 * img_area:
                    combined = u
                    continue
            new_merged.append(ex)
        merged = new_merged + [combined]

    return merged[:max_rois]


def plan_dot_matrix_rois(
    pass1_blocks: Sequence[Dict[str, Any]],
    w: int,
    h: int,
    *,
    max_rois: int = 2,
) -> List[Dict[str, Any]]:
    """Plan targeted crops around dot-matrix pointers, smeared MRP fragments, and low-conf coding stamps."""
    if w <= 0 or h <= 0 or max_rois <= 0 or not pass1_blocks:
        return []

    raw_candidates: List[Tuple[float, Tuple[int, int, int, int]]] = []
    img_area = float(w * h)
    crisp_struct_boxes: List[Tuple[float, float, float, float]] = []
    for sb in pass1_blocks:
        sbb = sb.get("bbox")
        if not sbb or len(sbb) != 4:
            continue
        stxt = str(sb.get("text") or "").strip()
        sconf = float(sb.get("confidence") or 0.0)
        if sconf >= 0.90 and "#" not in stxt and "*" not in stxt and not _DM_SMEARED_MRP_RE.search(stxt):
            if _DATE_OR_PRICE_STRUCT_RE.search(stxt):
                crisp_struct_boxes.append(tuple(float(v) for v in sbb))

    for b in pass1_blocks:
        bb = b.get("bbox")
        if not bb or len(bb) != 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bb]
        bw, bh = x2 - x1, y2 - y1
        if bw <= 0 or bh <= 0:
            continue
        txt = str(b.get("text") or "").strip()
        if not txt:
            continue
        conf = float(b.get("confidence") or 0.0)

        anchor_matches = _DM_ANCHOR_RE.findall(txt)
        is_anchor = bool(anchor_matches)
        is_smeared_mrp = bool(_DM_SMEARED_MRP_RE.search(txt))
        has_complete_price = bool(_DM_COMPLETE_PRICE_RE.search(txt)) and not is_smeared_mrp
        has_hash_or_star = ("#" in txt) or ("*" in txt)
        has_clean_date = bool(_DM_CLEAN_DATE_RE.search(txt)) and conf >= 0.95 and not has_hash_or_star

        anchor_trigger = is_anchor and (len(txt) <= 64 or is_smeared_mrp or has_hash_or_star) and (
            is_smeared_mrp or (not has_complete_price and not has_clean_date)
        )
        is_coding_shape = bool(_CODING_OR_NUMERIC_RE.search(txt)) or has_hash_or_star or ("/" in txt and any(c.isdigit() for c in txt))
        token_trigger = (
            is_smeared_mrp
            or (
                is_coding_shape
                and len(txt) <= 45
                and not has_clean_date
                and not has_complete_price
                and (conf < 0.90 or has_hash_or_star)
            )
        )

        if not (anchor_trigger or token_trigger):
            continue

        if anchor_trigger:
            pad_l = max(24, int(0.8 * bh))
            pad_r = max(280 if is_smeared_mrp else 240, int((6.5 if is_smeared_mrp else 6.0) * bh))
            pad_v_up = max(28 if is_smeared_mrp else 16, int((2.2 if is_smeared_mrp else 1.6) * bh))
            has_below_ptr = bool(re.search(r"\b(?:coding\s*area|see\s+below|use\s+by)\b", txt, re.IGNORECASE))
            pad_v_down = max(48, int(3.2 * bh)) if has_below_ptr else pad_v_up
            prio = 3.0 if (is_smeared_mrp or has_hash_or_star) else 2.2
        else:
            pad_l = max(28, int(0.9 * bh))
            pad_r = max(56, int(1.6 * bh))
            pad_v_up = max(16, int(0.9 * bh))
            pad_v_down = pad_v_up
            prio = 2.6 if (has_hash_or_star or conf < 0.85) else 1.8

        rx1 = max(0, x1 - pad_l)
        ry1 = max(0, y1 - pad_v_up)
        rx2 = min(w, x2 + pad_r)
        ry2 = min(h, y2 + pad_v_down)
        rw, rh = rx2 - rx1, ry2 - ry1
        area = float(rw * rh)
        if rw < 20 or rh < 12 or area > 0.28 * img_area:
            continue
        if anchor_trigger and not is_smeared_mrp and not has_hash_or_star and crisp_struct_boxes:
            covered = sum(
                1
                for sx1, sy1, sx2, sy2 in crisp_struct_boxes
                if sx2 > rx1 and sx1 < rx2 and sy2 > ry1 and sy1 < ry2
            )
            if covered >= max(1, len(anchor_matches)):
                continue
        raw_candidates.append((prio, (rx1, ry1, rx2, ry2)))

    if not raw_candidates:
        return []

    raw_candidates.sort(key=lambda item: item[0], reverse=True)
    merged: List[Tuple[float, Tuple[int, int, int, int]]] = []
    for prio, box in raw_candidates:
        combined = box
        best_prio = prio
        new_merged: List[Tuple[float, Tuple[int, int, int, int]]] = []
        for ex_prio, ex_box in merged:
            if _boxes_overlap_or_close(combined, ex_box, pad=12):
                u = (min(combined[0], ex_box[0]), min(combined[1], ex_box[1]), max(combined[2], ex_box[2]), max(combined[3], ex_box[3]))
                if float((u[2] - u[0]) * (u[3] - u[1])) <= 0.28 * img_area:
                    combined = u
                    best_prio = max(best_prio, ex_prio)
                    continue
            new_merged.append((ex_prio, ex_box))
        merged = new_merged + [(best_prio, combined)]

    merged.sort(key=lambda item: item[0], reverse=True)
    return [{"crop": box, "priority": round(prio, 3)} for prio, box in merged[:max_rois]]


def plan_orientation_retries(
    pass1_blocks: Sequence[Dict[str, Any]],
    w: int,
    h: int,
    *,
    max_rot90: int = 2,
    max_rot180: int = 2,
) -> List[Dict[str, Any]]:
    """Plan targeted 90/270 retries for vertical boxes and 180 retries for upside-down coding/dates."""
    if w <= 0 or h <= 0 or not pass1_blocks:
        return []

    plans: List[Dict[str, Any]] = []
    cnt_90 = 0
    cnt_180 = 0

    for b in pass1_blocks:
        bb = b.get("bbox")
        if not bb or len(bb) != 4:
            continue
        x1, y1, x2, y2 = [int(v) for v in bb]
        bw, bh = x2 - x1, y2 - y1
        if bw <= 0 or bh <= 0:
            continue
        txt = str(b.get("text") or "").strip()
        conf = float(b.get("confidence") or 0.0)
        alnum = re.sub(r"[^a-zA-Z0-9]", "", txt)

        # Vertical strip candidate (h >= 2 * w)
        if bh >= 2.0 * max(1, bw) and (conf < 0.88 or len(alnum) < 4) and cnt_90 < max_rot90:
            pad_x = max(20, int(0.8 * bw))
            pad_y = max(20, int(0.15 * bh))
            crop = (max(0, x1 - pad_x), max(0, y1 - pad_y), min(w, x2 + pad_x), min(h, y2 + pad_y))
            plans.append({"crop": crop, "angles": [90, 270], "orig_conf": conf, "kind": "vertical"})
            cnt_90 += 1
            continue

        # 180-deg inverted numeric/coding/garbled date candidate
        non_alpha_ratio = sum(1 for ch in txt if not ch.isalpha() and not ch.isspace()) / max(1, len(txt))
        is_coding = non_alpha_ratio >= 0.45 or bool(_CODING_OR_NUMERIC_RE.search(txt))
        if conf < 0.78 and is_coding and cnt_180 < max_rot180:
            pad_x = max(36, int(0.4 * bw))
            pad_y = max(20, int(0.8 * bh))
            crop = (max(0, x1 - pad_x), max(0, y1 - pad_y), min(w, x2 + pad_x), min(h, y2 + pad_y))
            plans.append({"crop": crop, "angles": [180], "orig_conf": conf, "kind": "inverted"})
            cnt_180 += 1

    return plans


def _bbox_containment(a: Sequence[float], b: Sequence[float]) -> float:
    ax1, ay1, ax2, ay2 = validate_bbox(a)
    bx1, by1, bx2, by2 = validate_bbox(b)
    inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter = inter_w * inter_h
    if inter <= 0.0:
        return 0.0
    min_area = min((ax2 - ax1) * (ay2 - ay1), (bx2 - bx1) * (by2 - by1))
    return inter / max(1.0, min_area)


def _norm_block_text(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _alnum_block_text(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def only_new_text(blocks: Sequence[Dict[str, Any]], earlier: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Drop blocks that repeat what an earlier pass read at that place, so a later look cannot resize it."""
    return [
        block for block in blocks
        if not any(
            _bbox_containment(block["bbox"], other["bbox"]) >= 0.5
            and _alnum_block_text(block["text"]) in _alnum_block_text(other["text"])
            for other in earlier
        )
    ]


def merge_detections(blocks: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int]:
    """Geometric deduplication replacing text-only dedup in enhanced OCR mode.

    Same normalized text at distinct spatial locations is preserved; overlapping
    duplicates and cropped substrings across passes are collapsed cleanly.
    """
    valid_in: List[Dict[str, Any]] = []
    for b in blocks:
        txt = str(b.get("text") or "").strip()
        if not txt:
            continue
        valid_in.append(dict(b))

    if not valid_in:
        return [], 0

    kept: List[Dict[str, Any]] = []
    for cand in valid_in:
        c_norm = _norm_block_text(cand["text"])
        c_alnum = _alnum_block_text(cand["text"])
        c_conf = float(cand.get("confidence") or 0.0)
        c_box = cand.get("bbox")
        c_pass = cand.get("ocr_pass", "full")

        replaced_idx: Optional[int] = None
        dropped = False

        if c_box and len(c_box) == 4:
            for i, prev in enumerate(kept):
                p_box = prev.get("bbox")
                if not p_box or len(p_box) != 4:
                    continue
                iou = bbox_iou(c_box, p_box)
                contain = _bbox_containment(c_box, p_box)
                p_norm = _norm_block_text(prev["text"])
                p_alnum = _alnum_block_text(prev["text"])
                p_conf = float(prev.get("confidence") or 0.0)
                p_pass = prev.get("ocr_pass", "full")

                # Rotated edge crops can turn the end of an existing horizontal
                # line into one or two letters. Keep isolated edge detections
                # and short numeric values, which may be real package text.
                if (c_pass == "edge_strip" and p_pass == "full" and 0 < len(c_alnum) <= 2
                        and c_alnum.isalpha() and len(p_alnum) >= 8 and p_conf >= 0.85
                        and contain >= 0.40):
                    dropped = True
                    break

                same_text = (c_norm == p_norm) or (c_alnum and c_alnum == p_alnum)
                if same_text and (iou >= 0.45 or contain >= 0.75):
                    agree_total = int(prev.get("variant_agreement") or 1) + int(cand.get("variant_agreement") or 1)
                    is_dm = bool(prev.get("is_dot_matrix_recovery") or cand.get("is_dot_matrix_recovery") or c_pass == "dot_matrix_roi" or p_pass == "dot_matrix_roi")
                    cand_wins = (c_conf > p_conf + 1e-6) or (
                        abs(c_conf - p_conf) <= 1e-6 and c_pass == "full" and p_pass != "full"
                    )
                    if cand_wins:
                        cand["variant_agreement"] = agree_total
                        if is_dm:
                            cand["is_dot_matrix_recovery"] = True
                        replaced_idx = i
                    else:
                        prev["variant_agreement"] = agree_total
                        if is_dm:
                            prev["is_dot_matrix_recovery"] = True
                        dropped = True
                    break

                if not same_text and (contain >= 0.85 or iou >= 0.70):
                    c_h = max(1.0, float(c_box[3]) - float(c_box[1]))
                    p_h = max(1.0, float(p_box[3]) - float(p_box[1]))
                    h_ratio = max(c_h / p_h, p_h / c_h)
                    if h_ratio > 1.80 and iou < 0.70:
                        # Mismatched multi-line vs single-line heights must not overwrite or swallow each other
                        continue

                    c_struct = bool(_DATE_OR_PRICE_STRUCT_RE.search(cand["text"]))
                    p_struct = bool(_DATE_OR_PRICE_STRUCT_RE.search(prev["text"]))
                    if c_pass == "dot_matrix_roi":
                        c_digits = sum(1 for ch in c_alnum if ch.isdigit())
                        p_digits = sum(1 for ch in p_alnum if ch.isdigit())
                        c_agree = int(cand.get("variant_agreement") or 1)
                        # Protect high-confidence structured blocks against unstructured dot-matrix overwrites (e.g. 08/11/2024 -> 0811112024)
                        if p_struct and p_conf >= 0.90:
                            if not c_struct:
                                dropped = True
                                break
                            if c_conf > p_conf or (c_agree >= 2 and c_conf >= p_conf - 0.04):
                                replaced_idx = i
                            else:
                                dropped = True
                            break
                        if (c_struct or not p_struct) and c_digits >= p_digits + 2 and c_conf >= 0.75 and c_conf >= p_conf - 0.15:
                            replaced_idx = i
                            break
                        if c_struct and p_struct and (c_conf > p_conf or (c_agree >= 2 and c_conf >= p_conf - 0.04)):
                            replaced_idx = i
                            break
                    elif p_pass == "dot_matrix_roi" and c_struct and c_conf >= 0.90 and not p_struct:
                        replaced_idx = i
                        break

                    c_super = bool(p_alnum) and (p_alnum in c_alnum) and len(c_alnum) > len(p_alnum)
                    p_super = bool(c_alnum) and (c_alnum in p_alnum) and len(p_alnum) > len(c_alnum)
                    # A short edge crop can score near 1.0 while losing most of a line.
                    c_super_wins = c_super and (
                        (c_conf >= p_conf - 0.05 and c_conf >= 0.75)
                        or (p_conf < 0.78 and c_conf >= 0.65)
                        or (len(c_alnum) >= len(p_alnum) + 3 and c_conf >= 0.82)
                        or (c_pass == "full" and p_pass == "edge_strip" and c_conf >= 0.75
                            and len(c_alnum) >= 2 * len(p_alnum) and p_alnum.isalpha())
                    )
                    p_super_wins = p_super and (
                        (p_conf >= c_conf - 0.05 and p_conf >= 0.75)
                        or (c_conf < 0.78 and p_conf >= 0.65)
                        or (len(p_alnum) >= len(c_alnum) + 3 and p_conf >= 0.82)
                        or (p_pass == "full" and c_pass == "edge_strip" and p_conf >= 0.75
                            and len(p_alnum) >= 2 * len(c_alnum) and c_alnum.isalpha())
                    )
                    if c_super_wins:
                        replaced_idx = i
                    elif p_super_wins:
                        dropped = True
                    else:
                        if (c_conf > p_conf + 0.03) or (
                            c_conf >= p_conf - 0.02 and len(c_alnum) >= len(p_alnum) + 2
                        ):
                            replaced_idx = i
                        else:
                            dropped = True
                    break

        if dropped:
            continue
        if replaced_idx is not None:
            kept[replaced_idx] = cand
        else:
            kept.append(cand)

    duplicates_removed = len(valid_in) - len(kept)
    return kept, duplicates_removed


def assess_quality(
    img_bgr: np.ndarray,
    blocks: Sequence[Dict[str, Any]],
    *,
    blur_threshold: float = 45.0,
    glare_frac_min: float = 0.06,
    glare_frac_max: float = 0.75,
) -> List[str]:
    """Compute non-destructive image quality & readability warnings."""
    if img_bgr is None or img_bgr.size == 0:
        return []
    h, w = img_bgr.shape[:2]
    warnings: List[str] = []

    if max(w, h) < 800:
        warnings.append("LOW_RESOLUTION")

    long_side = max(w, h)
    if long_side > 1024:
        scale = 1024.0 / float(long_side)
        small = cv2.resize(
            img_bgr,
            (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        small = img_bgr

    gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
    lap_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    # Exclude blank uniform images (lap_var == 0 with near-zero std) from SEVERE_BLUR noise
    if lap_var < blur_threshold and float(gray.std()) >= 3.0:
        warnings.append("SEVERE_BLUR")

    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    s_ch = hsv[:, :, 1]
    v_ch = hsv[:, :, 2]
    median_v = float(np.median(v_ch))
    clipped = (v_ch > 245) & (s_ch < 25)
    glare_frac = float(clipped.mean())
    if glare_frac_min <= glare_frac <= glare_frac_max and median_v < 230.0:
        warnings.append("GLARE")

    for b in blocks:
        txt = str(b.get("text") or "").strip()
        conf = float(b.get("confidence") or 0.0)
        bb = b.get("bbox")
        if txt and conf < 0.60 and bb and len(bb) == 4 and _DECLARATION_KEYWORD_RE.search(txt):
            warnings.append(f"UNREADABLE_DECLARATION_REGION:{list(bb)}")
            break

    return warnings

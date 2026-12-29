import logging
import math
import re
import time
from collections.abc import Mapping
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from paddleocr import PaddleOCR

from ocr_api.config import settings
from ocr_api.enhance import (
    apply_dot_matrix_enhance,
    apply_unsharp_enhance,
    assess_quality,
    build_crop_affine,
    merge_detections,
    only_new_text,
    plan_dot_matrix_rois,
    plan_orientation_retries,
    plan_rois,
    plan_tiles,
)
from ocr_api.geometry import (
    AffineMatrix2x3,
    build_paddlex_boundary_rotation_matrix,
    clamp_bbox,
    invert_polygon,
    paddlex_rotated_dimensions,
    polygon_to_bbox,
    validate_bbox,
    validate_dimensions,
)

logger = logging.getLogger(__name__)


def _as_sequence(value: Any, field_name: str) -> Optional[List[Any]]:
    if value is None:
        return []
    if isinstance(value, (str, bytes, bytearray, Mapping)):
        logger.warning(
            "Expected sequence for %s, got %s", field_name, type(value).__name__
        )
        return None
    if isinstance(value, np.ndarray):
        if value.ndim == 0:
            logger.warning("Expected non-scalar sequence for %s, got 0-d ndarray", field_name)
            return None
        return list(value)
    try:
        return list(value)
    except TypeError:
        logger.warning(
            "Expected sequence for %s, got non-iterable %s",
            field_name,
            type(value).__name__,
        )
        return None


def _extract_polygon_vertices(poly: Any) -> List[Tuple[float, float]]:
    if poly is None or isinstance(poly, (str, bytes, bytearray, Mapping)):
        raise ValueError(f"Invalid polygon container: {type(poly).__name__}")

    if isinstance(poly, np.ndarray):
        if poly.ndim != 2 or poly.shape[0] < 3 or poly.shape[1] != 2 or poly.dtype == np.bool_:
            raise ValueError(
                f"Invalid ndarray polygon shape/dtype: shape={poly.shape}, dtype={poly.dtype}"
            )
        raw_points = poly.tolist()
    else:
        try:
            raw_points = list(poly)
        except TypeError as exc:
            raise ValueError(f"Polygon is not iterable: {type(poly).__name__}") from exc
        if len(raw_points) < 3:
            raise ValueError(f"Polygon must have at least 3 vertices, got {len(raw_points)}")

    vertices: List[Tuple[float, float]] = []
    for pt in raw_points:
        if isinstance(pt, np.ndarray):
            if pt.ndim != 1 or pt.shape[0] != 2 or pt.dtype == np.bool_:
                raise ValueError(f"Invalid ndarray vertex: shape={pt.shape}, dtype={pt.dtype}")
            coords = pt.tolist()
        elif isinstance(pt, (str, bytes, bytearray, Mapping)):
            raise ValueError(f"Invalid vertex type: {type(pt).__name__}")
        else:
            try:
                coords = list(pt)
            except TypeError as exc:
                raise ValueError(f"Vertex is not iterable: {type(pt).__name__}") from exc
            if len(coords) != 2:
                raise ValueError(f"Vertex must have length 2, got {len(coords)}")

        if isinstance(coords[0], (bool, np.bool_)) or isinstance(coords[1], (bool, np.bool_)):
            raise ValueError(f"Boolean coordinates are not allowed in polygon vertex: {coords!r}")

        x = float(coords[0])
        y = float(coords[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"Non-finite polygon coordinates: ({x}, {y})")
        vertices.append((x, y))

    # Reject strictly collinear zero-area polygons using a coordinate-shifted shoelace sum.
    x0, y0 = vertices[0]
    twice_area = 0.0
    n = len(vertices)
    for idx in range(n):
        x1, y1 = vertices[idx]
        x2, y2 = vertices[(idx + 1) % n]
        twice_area += (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
    if not math.isfinite(twice_area) or abs(twice_area) == 0.0:
        raise ValueError("Degenerate zero-area polygon")

    return vertices


def _resolve_doc_ori_affine(
    res_dict: Mapping[str, Any],
    orig_w: int,
    orig_h: int,
    *,
    input_img: Optional[np.ndarray] = None,
) -> Tuple[bool, Optional[AffineMatrix2x3]]:
    """Verify Pass 1 doc_preprocessor_res orientation metadata and return forward affine."""
    dpr = res_dict.get("doc_preprocessor_res")
    if not isinstance(dpr, Mapping):
        logger.warning(
            "Pass 1 result missing valid doc_preprocessor_res; skipping Pass 1 boxes"
        )
        return False, None

    dpr_settings = dpr.get("model_settings")
    if isinstance(dpr_settings, Mapping) and dpr_settings.get("use_doc_unwarping") is True:
        logger.warning(
            "Pass 1 unexpectedly ran with use_doc_unwarping=True; skipping non-invertible boxes"
        )
        return False, None

    angle = dpr.get("angle")
    output_img = dpr.get("output_img")
    rot_img = dpr.get("rot_img")

    if angle is None:
        top_settings = res_dict.get("model_settings")
        ref_img = input_img if input_img is not None else dpr.get("input_img")
        dpr_settings_safe = dpr_settings is None or (
            isinstance(dpr_settings, Mapping)
            and dpr_settings.get("use_doc_orientation_classify") is False
            and dpr_settings.get("use_doc_unwarping") is False
        )
        if (
            isinstance(top_settings, Mapping)
            and top_settings.get("use_doc_preprocessor") is False
            and dpr_settings_safe
            and isinstance(ref_img, np.ndarray)
            and isinstance(output_img, np.ndarray)
            and output_img.shape == ref_img.shape
            and output_img.shape[:2] == (orig_h, orig_w)
            and np.array_equal(output_img, ref_img)
            and (
                rot_img is None
                or (
                    isinstance(rot_img, np.ndarray)
                    and rot_img.shape == ref_img.shape
                    and np.array_equal(rot_img, ref_img)
                )
            )
        ):
            return True, None
        logger.warning(
            "Pass 1 doc_preprocessor_res has angle=None without verified unrotated identity; skipping Pass 1 boxes"
        )
        return False, None

    if isinstance(angle, bool) or not isinstance(angle, (int, np.integer)):
        logger.warning("Pass 1 reported non-integer doc orientation angle %r; skipping", angle)
        return False, None

    angle_int = int(angle)

    if angle_int in (0, 90, 180, 270):
        if (
            not isinstance(dpr_settings, Mapping)
            or dpr_settings.get("use_doc_orientation_classify") is not True
            or dpr_settings.get("use_doc_unwarping") is not False
        ):
            logger.warning(
                "Pass 1 angle=%d requires doc_preprocessor_res.model_settings "
                "{'use_doc_orientation_classify': True, 'use_doc_unwarping': False}, "
                "got %r; skipping Pass 1 boxes",
                angle_int,
                dpr_settings,
            )
            return False, None

        if angle_int == 0:
            if isinstance(output_img, np.ndarray) and output_img.shape[:2] != (orig_h, orig_w):
                logger.warning(
                    "Pass 1 angle=0 output_img shape %s != expected (%d, %d); skipping",
                    output_img.shape[:2],
                    orig_h,
                    orig_w,
                )
                return False, None
            if isinstance(rot_img, np.ndarray) and rot_img.shape[:2] != (orig_h, orig_w):
                logger.warning(
                    "Pass 1 angle=0 rot_img shape %s != expected (%d, %d); skipping",
                    rot_img.shape[:2],
                    orig_h,
                    orig_w,
                )
                return False, None
            return True, None

        exp_w, exp_h = paddlex_rotated_dimensions(orig_w, orig_h, angle_int)
        if isinstance(output_img, np.ndarray) and output_img.shape[:2] != (exp_h, exp_w):
            logger.warning(
                "Pass 1 angle=%d output_img shape %s != expected (%d, %d); skipping",
                angle_int,
                output_img.shape[:2],
                exp_h,
                exp_w,
            )
            return False, None
        if isinstance(rot_img, np.ndarray) and rot_img.shape[:2] != (exp_h, exp_w):
            logger.warning(
                "Pass 1 angle=%d rot_img shape %s != expected (%d, %d); skipping",
                angle_int,
                rot_img.shape[:2],
                exp_h,
                exp_w,
            )
            return False, None
        return True, build_paddlex_boundary_rotation_matrix(orig_w, orig_h, angle_int)

    if angle_int == -1:
        # PaddleX sets angle=-1 when doc orientation classification was bypassed.
        # Only accept identity when explicit False settings and exact pixels confirm no change.
        ref_img = input_img if input_img is not None else dpr.get("input_img")
        settings_safe = (
            isinstance(dpr_settings, Mapping)
            and dpr_settings.get("use_doc_orientation_classify") is False
            and dpr_settings.get("use_doc_unwarping") is False
        )
        img_unmodified = (
            isinstance(ref_img, np.ndarray)
            and isinstance(output_img, np.ndarray)
            and output_img.shape == ref_img.shape
            and output_img.shape[:2] == (orig_h, orig_w)
            and np.array_equal(output_img, ref_img)
            and (
                rot_img is None
                or (
                    isinstance(rot_img, np.ndarray)
                    and rot_img.shape == ref_img.shape
                    and rot_img.shape[:2] == (orig_h, orig_w)
                    and np.array_equal(rot_img, ref_img)
                )
            )
        )
        if settings_safe and img_unmodified:
            return True, None
        logger.warning(
            "Pass 1 angle=-1 could not be verified as unmodified identity; skipping Pass 1 boxes"
        )
        return False, None

    logger.warning("Unsupported Pass 1 doc orientation angle %r; skipping Pass 1 boxes", angle_int)
    return False, None


def _verify_strip_unmodified(
    result: Any,
    *,
    expected_img: np.ndarray,
    pass_name: str,
) -> bool:
    """Confirm rotated right-edge strip OCR returned an unmodified preprocessor output."""
    if not result or not isinstance(result, (list, tuple)) or len(result) == 0:
        logger.warning("%s returned empty or invalid OCR result; skipping", pass_name)
        return False
    res_dict = result[0]
    if not isinstance(res_dict, Mapping) or len(res_dict) == 0:
        logger.warning("%s returned empty or invalid result dictionary; skipping", pass_name)
        return False

    dpr = res_dict.get("doc_preprocessor_res")
    if dpr is None or not isinstance(dpr, Mapping):
        logger.warning("%s missing or invalid doc_preprocessor_res; skipping", pass_name)
        return False

    if "model_settings" in dpr:
        dpr_settings = dpr.get("model_settings")
        if not isinstance(dpr_settings, Mapping):
            logger.warning(
                "%s doc_preprocessor_res.model_settings must be a mapping when present, got %r; skipping",
                pass_name,
                dpr_settings,
            )
            return False
        if (
            dpr_settings.get("use_doc_unwarping") is True
            or dpr_settings.get("use_doc_orientation_classify") is True
        ):
            logger.warning(
                "%s unexpectedly enabled doc preprocessor (%r); skipping",
                pass_name,
                dpr_settings,
            )
            return False
        if (
            dpr_settings.get("use_doc_orientation_classify") is not False
            or dpr_settings.get("use_doc_unwarping") is not False
        ):
            logger.warning(
                "%s model_settings missing explicit False preprocessing flags (%r); skipping",
                pass_name,
                dpr_settings,
            )
            return False

    if "angle" in dpr and dpr.get("angle") is not None:
        angle = dpr.get("angle")
        if (
            isinstance(angle, bool)
            or not isinstance(angle, (int, np.integer))
            or int(angle) not in (-1, 0)
        ):
            logger.warning("%s unexpected doc orientation angle %r; skipping", pass_name, angle)
            return False

    output_img = dpr.get("output_img")
    if not isinstance(expected_img, np.ndarray) or not isinstance(output_img, np.ndarray):
        logger.warning("%s missing valid ndarray output_img; skipping", pass_name)
        return False
    if output_img.shape != expected_img.shape:
        logger.warning(
            "%s output_img shape %s != strip shape %s; skipping",
            pass_name,
            output_img.shape,
            expected_img.shape,
        )
        return False
    if not np.array_equal(output_img, expected_img):
        logger.warning("%s output_img pixels differ from input strip; skipping", pass_name)
        return False

    rot_img = dpr.get("rot_img")
    if rot_img is not None:
        if (
            not isinstance(rot_img, np.ndarray)
            or rot_img.shape != expected_img.shape
            or not np.array_equal(rot_img, expected_img)
        ):
            logger.warning("%s rot_img pixels differ from input strip; skipping", pass_name)
            return False

    return True


def _parse_paddle_result(
    result: Any,
    x_offset: float = 0.0,
    y_offset: float = 0.0,
    rotation_deg: float = 0.0,
    orig_w: Optional[float] = None,
    orig_h: Optional[float] = None,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    *,
    direction: str = "cw",
    affine_matrix: Optional[AffineMatrix2x3] = None,
    image_w: Optional[int] = None,
    image_h: Optional[int] = None,
) -> List[Dict[str, Any]]:
    max_w: Optional[int] = None
    max_h: Optional[int] = None
    if (image_w is None) != (image_h is None):
        raise ValueError("image_w and image_h must be provided together")
    if image_w is not None and image_h is not None:
        bw, bh = validate_dimensions(image_w, image_h)
        if not (bw.is_integer() and bh.is_integer()):
            raise ValueError(f"image_w and image_h must be integer pixel counts, got ({image_w}, {image_h})")
        max_w = int(bw)
        max_h = int(bh)

    if isinstance(x_offset, bool) or isinstance(y_offset, bool):
        raise ValueError("Crop offsets must be numeric, not bool")
    xo = float(x_offset)
    yo = float(y_offset)
    if not (math.isfinite(xo) and math.isfinite(yo)) or xo < 0.0 or yo < 0.0:
        raise ValueError(f"Crop offsets must be finite and >= 0, got ({x_offset}, {y_offset})")

    pre_rot_w = None if (rotation_deg == 0 and orig_w in (None, 0)) else orig_w
    pre_rot_h = None if (rotation_deg == 0 and orig_h in (None, 0)) else orig_h

    blocks: List[Dict[str, Any]] = []
    if not result or not isinstance(result, (list, tuple)) or len(result) == 0:
        return blocks

    res_dict = result[0]
    if not isinstance(res_dict, Mapping) or len(res_dict) == 0:
        return blocks

    raw_polys = res_dict.get("rec_polys")
    poly_source = "rec_polys"
    if raw_polys is None:
        raw_polys = res_dict.get("dt_polys", [])
        poly_source = "dt_polys"

    texts = _as_sequence(res_dict.get("rec_texts", []), "rec_texts")
    scores = _as_sequence(res_dict.get("rec_scores", []), "rec_scores")
    polys = _as_sequence(raw_polys, poly_source)
    if texts is None or scores is None or polys is None:
        return blocks

    if len(polys) != len(texts) or len(scores) != len(texts):
        logger.warning(
            "OCR result array length mismatch (rec_texts=%d, rec_scores=%d, %s=%d); "
            "skipping result to avoid misassociating polygons and text",
            len(texts),
            len(scores),
            poly_source,
            len(polys),
        )
        return blocks

    for idx, (text, score, poly) in enumerate(zip(texts, scores, polys)):
        try:
            if isinstance(score, (bool, np.bool_)):
                raise ValueError(f"Invalid boolean confidence score: {score!r}")
            confidence = float(score)
            if not math.isfinite(confidence):
                raise ValueError(f"Non-finite confidence score: {score!r}")

            vertices = _extract_polygon_vertices(poly)
            inv_poly = invert_polygon(
                vertices,
                scale_x=scale_x,
                scale_y=scale_y,
                rotation_deg=rotation_deg,
                orig_w=pre_rot_w,
                orig_h=pre_rot_h,
                x_offset=xo,
                y_offset=yo,
                affine_matrix=affine_matrix,
                direction=direction,
                allow_negative=True,
            )
            raw_bbox = polygon_to_bbox(inv_poly, allow_negative=True)
            if max_w is not None and max_h is not None:
                x_min, y_min, x_max, y_max = clamp_bbox(raw_bbox, max_w, max_h)
            else:
                x_min, y_min, x_max, y_max = validate_bbox(raw_bbox, allow_negative=False)

            x1 = math.floor(x_min)
            y1 = math.floor(y_min)
            x2 = math.ceil(x_max)
            y2 = math.ceil(y_max)

            if max_w is not None and max_h is not None:
                if not (0 <= x1 < x2 <= max_w and 0 <= y1 < y2 <= max_h):
                    raise ValueError(
                        f"Rounded bbox [{x1}, {y1}, {x2}, {y2}] violates bounds ({max_w}, {max_h})"
                    )
            elif not (0 <= x1 < x2 and 0 <= y1 < y2):
                raise ValueError(f"Rounded bbox [{x1}, {y1}, {x2}, {y2}] is invalid")

            blocks.append(
                {
                    "text": text,
                    "confidence": confidence,
                    "bbox": [x1, y1, x2, y2],
                }
            )
        except (ValueError, TypeError) as exc:
            logger.warning(
                "Skipping invalid OCR block at index %d (%r): %s",
                idx,
                text,
                exc,
            )
            continue

    return blocks

class OCREngine:
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(OCREngine, cls).__new__(cls)
            cls._instance.initialized = False
            cls._instance.enhanced = settings.OCR_ENHANCED
        return cls._instance
        
    def initialize(self):
        if self.initialized:
            return
            
        start_time = time.time()
        logger.info("Initializing PaddleOCR model (this may take a moment)...")
        options = {"engine": "onnxruntime"} if settings.OCR_ENGINE == "onnxruntime" else {}
        self.ocr = PaddleOCR(use_textline_orientation=True, lang='en', **options)
        self.version = f"paddleocr_ppocrv6_medium_{settings.OCR_ENGINE}_enhanced"
        self.enhanced = settings.OCR_ENHANCED
        self.init_time_ms = int((time.time() - start_time) * 1000)
        logger.info(f"PaddleOCR initialized in {self.init_time_ms} ms.")
        self.initialized = True

    def _run_crop_pass(
        self,
        crop_img: np.ndarray,
        *,
        pass_name: str,
        ocr_pass_tag: str,
        x0: float,
        y0: float,
        scale_x: float,
        scale_y: float,
        rot_cw: int,
        crop_w: int,
        crop_h: int,
        image_w: int,
        image_h: int,
    ) -> List[Dict[str, Any]]:
        res = self.ocr.ocr(
            crop_img,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
        )
        if not _verify_strip_unmodified(res, expected_img=crop_img, pass_name=pass_name):
            return []
        aff = build_crop_affine(
            x0=x0,
            y0=y0,
            scale_x=scale_x,
            scale_y=scale_y,
            rot_cw=rot_cw,
            crop_w=crop_w,
            crop_h=crop_h,
        )
        parsed = _parse_paddle_result(
            res,
            affine_matrix=aff,
            image_w=image_w,
            image_h=image_h,
        )
        for b in parsed:
            b["ocr_pass"] = ocr_pass_tag
        return parsed

    def extract_text_detailed(self, image_bytes: bytes) -> Dict[str, Any]:
        """Run OCR and return blocks in decoded-image coords alongside metrics and quality warnings."""
        if not self.initialized:
            self.initialize()

        t_start = time.perf_counter()
        is_enhanced = bool(getattr(self, "enhanced", False))

        np_arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("Failed to decode image bytes into a valid image matrix.")

        h, w = img.shape[:2]

        # 1. Base inference (keep DocOri active; disable non-invertible UVDoc per call)
        t_p1 = time.perf_counter()
        p1_max = int(getattr(settings, "OCR_PASS1_MAX_SIDE", 1280))
        if is_enhanced and max(w, h) > p1_max:
            s_p1 = float(p1_max) / float(max(w, h))
            p1_w = max(1, int(round(w * s_p1)))
            p1_h = max(1, int(round(h * s_p1)))
            p1_img = cv2.resize(img, (p1_w, p1_h), interpolation=cv2.INTER_AREA)
            p1_sx = float(p1_w) / float(w)
            p1_sy = float(p1_h) / float(h)
        else:
            p1_img = img
            p1_w, p1_h = w, h
            p1_sx, p1_sy = 1.0, 1.0

        result = self.ocr.ocr(
            p1_img,
            use_doc_orientation_classify=True,
            use_doc_unwarping=False,
        )
        pass1_blocks: List[Dict[str, Any]] = []
        if result and isinstance(result, (list, tuple)) and isinstance(result[0], Mapping) and len(result[0]) > 0:
            ori_ok, doc_ori_affine = _resolve_doc_ori_affine(
                result[0],
                p1_w,
                p1_h,
                input_img=p1_img,
            )
            if ori_ok:
                if abs(p1_sx - 1.0) > 1e-6 or abs(p1_sy - 1.0) > 1e-6:
                    if doc_ori_affine is None:
                        p1_affine = [[p1_sx, 0.0, 0.0], [0.0, p1_sy, 0.0]]
                    else:
                        (a, b, tx), (c, d, ty) = doc_ori_affine
                        p1_affine = [[a * p1_sx, b * p1_sy, tx], [c * p1_sx, d * p1_sy, ty]]
                else:
                    p1_affine = doc_ori_affine
                pass1_blocks = _parse_paddle_result(
                    result,
                    affine_matrix=p1_affine,
                    image_w=w,
                    image_h=h,
                )
        p1_ms = int((time.perf_counter() - t_p1) * 1000)

        if not is_enhanced:
            blocks: List[Dict[str, Any]] = list(pass1_blocks)
            crop_x = int(w * 0.7)
            crop_y = 0
            crop = img[crop_y:h, crop_x:w]
            if crop.size > 0:
                crop_up = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
                gaussian = cv2.GaussianBlur(crop_up, (0, 0), 2.0)
                enhanced = cv2.addWeighted(crop_up, 1.5, gaussian, -0.5, 0)
                scaled_h, scaled_w = enhanced.shape[:2]

                crop_90 = cv2.rotate(enhanced, cv2.ROTATE_90_CLOCKWISE)
                res_90 = self.ocr.ocr(
                    crop_90,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                )
                if _verify_strip_unmodified(res_90, expected_img=crop_90, pass_name="Pass 2 (90 CW strip)"):
                    blocks.extend(
                        _parse_paddle_result(
                            res_90,
                            x_offset=crop_x,
                            y_offset=crop_y,
                            rotation_deg=90,
                            orig_w=scaled_w,
                            orig_h=scaled_h,
                            scale_x=2.0,
                            scale_y=2.0,
                            direction="cw",
                            image_w=w,
                            image_h=h,
                        )
                    )

                crop_270 = cv2.rotate(enhanced, cv2.ROTATE_90_COUNTERCLOCKWISE)
                res_270 = self.ocr.ocr(
                    crop_270,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                )
                if _verify_strip_unmodified(res_270, expected_img=crop_270, pass_name="Pass 3 (90 CCW strip)"):
                    blocks.extend(
                        _parse_paddle_result(
                            res_270,
                            x_offset=crop_x,
                            y_offset=crop_y,
                            rotation_deg=90,
                            orig_w=scaled_w,
                            orig_h=scaled_h,
                            scale_x=2.0,
                            scale_y=2.0,
                            direction="ccw",
                            image_w=w,
                            image_h=h,
                        )
                    )

            seen = set()
            final_blocks: List[Dict[str, Any]] = []
            non_empty = 0
            for b in blocks:
                txt = str(b["text"]).strip().upper()
                if not txt:
                    continue
                non_empty += 1
                if txt not in seen:
                    seen.add(txt)
                    final_blocks.append(b)
            proc_ms = int((time.perf_counter() - t_start) * 1000)
            return {
                "blocks": final_blocks,
                "processing_time_ms": proc_ms,
                "metrics": {
                    "mode": "legacy",
                    "pass_counts": {"full": len(pass1_blocks)},
                    "pass_ms": {"full": p1_ms},
                    "tiles_run": 0,
                    "roi_retries": 0,
                    "dot_matrix_rois_run": 0,
                    "orientation_retries": 0,
                    "edge_strips_run": 2 if crop.size > 0 else 0,
                    "raw_detections": non_empty,
                    "final_detections": len(final_blocks),
                    "duplicates_removed": max(0, non_empty - len(final_blocks)),
                    "budget_exhausted": False,
                },
                "quality_warnings": [],
            }

        # Enhanced W1 pipeline (budget applies to secondary recovery passes after Pass 1)
        for b in pass1_blocks:
            b["ocr_pass"] = "full"

        all_blocks: List[Dict[str, Any]] = list(pass1_blocks)
        budget_deadline = time.perf_counter() + float(settings.OCR_TIME_BUDGET_S)
        budget_exhausted = False
        pass_counts: Dict[str, int] = {"full": len(pass1_blocks)}
        pass_ms: Dict[str, int] = {"full": p1_ms}
        tiles_run = 0
        roi_retries = 0
        dot_matrix_rois_run = 0
        orientation_retries = 0
        edge_strips_run = 0

        def _within_budget() -> bool:
            nonlocal budget_exhausted
            if time.perf_counter() >= budget_deadline:
                budget_exhausted = True
                return False
            return True

        crop_max_dim = int(getattr(settings, "OCR_CROP_MAX_DIM", 1280))

        # 2. Targeted orientation retries (90/270 for vertical boxes, 180 for inverted coding/dates)
        ori_plans = plan_orientation_retries(pass1_blocks, w, h)
        if ori_plans and _within_budget():
            t_ori = time.perf_counter()
            for plan in ori_plans:
                if not _within_budget():
                    break
                x0, y0, x1, y1 = plan["crop"]
                sub = img[y0:y1, x0:x1]
                if sub.size == 0:
                    continue
                sub_up, sx_o, sy_o = apply_unsharp_enhance(
                    sub, scale=float(settings.OCR_ROI_UPSCALE), max_dim=crop_max_dim
                )
                cw_o, ch_o = sub.shape[1], sub.shape[0]
                for ang in plan["angles"]:
                    if not _within_budget():
                        break
                    cv_code = {
                        90: cv2.ROTATE_90_CLOCKWISE,
                        180: cv2.ROTATE_180,
                        270: cv2.ROTATE_90_COUNTERCLOCKWISE,
                    }[ang]
                    rot_sub = cv2.rotate(sub_up, cv_code)
                    tag = f"rot{ang}"
                    ret_blks = self._run_crop_pass(
                        rot_sub,
                        pass_name=f"Orientation retry ({tag})",
                        ocr_pass_tag=tag,
                        x0=x0,
                        y0=y0,
                        scale_x=sx_o,
                        scale_y=sy_o,
                        rot_cw=ang,
                        crop_w=cw_o,
                        crop_h=ch_o,
                        image_w=w,
                        image_h=h,
                    )
                    orientation_retries += 1
                    if ang == 180 and ret_blks:
                        mean_c = sum(float(b["confidence"]) for b in ret_blks) / len(ret_blks)
                        has_date_or_price = any(
                            re.search(r"\d{1,2}[/.\-]\d{2,4}|(?:rs\.?|₹|\d+\.\d{2})", str(b["text"]), re.IGNORECASE)
                            for b in ret_blks
                        )
                        if mean_c <= float(plan["orig_conf"]) and not has_date_or_price:
                            continue
                    all_blocks.extend(ret_blks)
                    pass_counts[tag] = pass_counts.get(tag, 0) + len(ret_blks)
            pass_ms["orientation"] = int((time.perf_counter() - t_ori) * 1000)

        # 3. Overlapping tiles on large high-resolution images with sparse/small Pass-1 detections
        tile_boxes = plan_tiles(
            w,
            h,
            pass1_blocks,
            min_long_side=int(settings.OCR_TILE_MIN_LONG_SIDE),
            tile_size=int(settings.OCR_TILE_SIZE),
            overlap=float(settings.OCR_TILE_OVERLAP),
            max_tiles=int(settings.OCR_MAX_TILES),
            small_text_frac=float(settings.OCR_SMALL_TEXT_FRAC),
        )
        if tile_boxes and _within_budget():
            t_tile = time.perf_counter()
            for tx0, ty0, tx1, ty1 in tile_boxes:
                if not _within_budget():
                    break
                tile = img[ty0:ty1, tx0:tx1]
                if tile.size == 0:
                    continue
                tile_in, sx_t, sy_t = apply_unsharp_enhance(tile, scale=1.0, max_dim=crop_max_dim)
                t_blks = self._run_crop_pass(
                    tile_in,
                    pass_name="Tile pass",
                    ocr_pass_tag="tile",
                    x0=tx0,
                    y0=ty0,
                    scale_x=sx_t,
                    scale_y=sy_t,
                    rot_cw=0,
                    crop_w=tile.shape[1],
                    crop_h=tile.shape[0],
                    image_w=w,
                    image_h=h,
                )
                tiles_run += 1
                all_blocks.extend(t_blks)
                pass_counts["tile"] = pass_counts.get("tile", 0) + len(t_blks)
            pass_ms["tile"] = int((time.perf_counter() - t_tile) * 1000)

        # 4. Targeted upscaled ROIs for small / low-confidence / declaration-keyword clusters
        roi_boxes = plan_rois(
            pass1_blocks,
            w,
            h,
            small_text_frac=float(settings.OCR_SMALL_TEXT_FRAC),
            max_rois=int(settings.OCR_MAX_ROI_RETRIES),
        )
        if roi_boxes and _within_budget():
            t_roi = time.perf_counter()
            for rx0, ry0, rx1, ry1 in roi_boxes:
                if not _within_budget():
                    break
                sub = img[ry0:ry1, rx0:rx1]
                if sub.size == 0:
                    continue
                roi_up, sx_r, sy_r = apply_unsharp_enhance(
                    sub, scale=float(settings.OCR_ROI_UPSCALE), max_dim=crop_max_dim
                )
                r_blks = self._run_crop_pass(
                    roi_up,
                    pass_name="ROI upscale pass",
                    ocr_pass_tag="roi",
                    x0=rx0,
                    y0=ry0,
                    scale_x=sx_r,
                    scale_y=sy_r,
                    rot_cw=0,
                    crop_w=sub.shape[1],
                    crop_h=sub.shape[0],
                    image_w=w,
                    image_h=h,
                )
                roi_retries += 1
                all_blocks.extend(r_blks)
                pass_counts["roi"] = pass_counts.get("roi", 0) + len(r_blks)
            pass_ms["roi"] = int((time.perf_counter() - t_roi) * 1000)

        # 4b. Targeted dot-matrix / coding-area ROI recovery (fall back to ROI-discovered hints only if pass1 found none)
        dm_plans = plan_dot_matrix_rois(pass1_blocks, w, h)
        if not dm_plans and any(b.get("ocr_pass") == "roi" for b in all_blocks):
            dm_plans = plan_dot_matrix_rois(
                list(pass1_blocks) + [b for b in all_blocks if b.get("ocr_pass") == "roi"],
                w,
                h,
            )
        if dm_plans and _within_budget():
            t_dm = time.perf_counter()
            for dm_plan in dm_plans:
                if not _within_budget():
                    break
                rx0, ry0, rx1, ry1 = dm_plan["crop"]
                sub = img[ry0:ry1, rx0:rx1]
                if sub.size == 0:
                    continue
                sub_mean_luma = float(cv2.cvtColor(sub, cv2.COLOR_BGR2GRAY).mean())
                invert_modes = (False, True) if sub_mean_luma < 130.0 else (False,)
                for inv in invert_modes:
                    if not _within_budget():
                        break
                    dm_img, sx_dm, sy_dm = apply_dot_matrix_enhance(
                        sub, scale=3.0, max_dim=crop_max_dim, invert=inv
                    )
                    dm_blks = self._run_crop_pass(
                        dm_img,
                        pass_name="Dot-matrix ROI pass",
                        ocr_pass_tag="dot_matrix_roi",
                        x0=rx0,
                        y0=ry0,
                        scale_x=sx_dm,
                        scale_y=sy_dm,
                        rot_cw=0,
                        crop_w=sub.shape[1],
                        crop_h=sub.shape[0],
                        image_w=w,
                        image_h=h,
                    )
                    for b in dm_blks:
                        b["is_dot_matrix_recovery"] = True
                        b["variant_agreement"] = 1
                    all_blocks.extend(dm_blks)
                    pass_counts["dot_matrix_roi"] = pass_counts.get("dot_matrix_roi", 0) + len(dm_blks)
                dot_matrix_rois_run += 1
            pass_ms["dot_matrix_roi"] = int((time.perf_counter() - t_dm) * 1000)

        # 5. Selective right-edge strip fallback only when Pass 1 looks sparse or missed the right edge
        crop_x = int(w * 0.7)
        has_right_vert = any(
            b.get("bbox")
            and b["bbox"][0] >= crop_x
            and (b["bbox"][3] - b["bbox"][1]) >= 1.5 * max(1, b["bbox"][2] - b["bbox"][0])
            and float(b.get("confidence") or 0.0) >= 0.85
            for b in pass1_blocks
        )
        has_right_text = any(
            b.get("bbox") and b["bbox"][2] >= int(w * 0.78) for b in pass1_blocks
        )
        if (
            not has_right_vert
            and (len(pass1_blocks) < 12 or not has_right_text)
            and w >= 120
            and (w - crop_x) >= 24
            and _within_budget()
        ):
            t_es = time.perf_counter()
            crop = img[0:h, crop_x:w]
            if crop.size > 0:
                enhanced_es, sx_es, sy_es = apply_unsharp_enhance(crop, scale=2.0, max_dim=crop_max_dim)
                cw_es, ch_es = crop.shape[1], crop.shape[0]
                for rot_cw, cv_code, label in (
                    (90, cv2.ROTATE_90_CLOCKWISE, "Pass 2 (90 CW edge strip)"),
                    (270, cv2.ROTATE_90_COUNTERCLOCKWISE, "Pass 3 (90 CCW edge strip)"),
                ):
                    if not _within_budget():
                        break
                    rot_im = cv2.rotate(enhanced_es, cv_code)
                    es_blks = self._run_crop_pass(
                        rot_im,
                        pass_name=label,
                        ocr_pass_tag="edge_strip",
                        x0=crop_x,
                        y0=0,
                        scale_x=sx_es,
                        scale_y=sy_es,
                        rot_cw=rot_cw,
                        crop_w=cw_es,
                        crop_h=ch_es,
                        image_w=w,
                        image_h=h,
                    )
                    all_blocks.extend(es_blks)
                    edge_strips_run += 1
                    pass_counts["edge_strip"] = pass_counts.get("edge_strip", 0) + len(es_blks)
            pass_ms["edge_strip"] = int((time.perf_counter() - t_es) * 1000)

        # 6. Small copy of the whole photo: the dots of a printed stamp join into strokes when it shrinks.
        low_max = int(settings.OCR_LOWRES_MAX_SIDE)
        if 0 < low_max < max(w, h) and _within_budget():
            t_low = time.perf_counter()
            low_w, low_h = max(1, round(w * low_max / max(w, h))), max(1, round(h * low_max / max(w, h)))
            low_blks = self._run_crop_pass(
                cv2.resize(img, (low_w, low_h), interpolation=cv2.INTER_AREA),
                pass_name="Small copy pass",
                ocr_pass_tag="lowres",
                x0=0,
                y0=0,
                scale_x=low_w / w,
                scale_y=low_h / h,
                rot_cw=0,
                crop_w=w,
                crop_h=h,
                image_w=w,
                image_h=h,
            )
            low_blks = only_new_text(low_blks, all_blocks)
            all_blocks.extend(low_blks)
            pass_counts["lowres"] = len(low_blks)
            pass_ms["lowres"] = int((time.perf_counter() - t_low) * 1000)

        raw_non_empty = sum(1 for b in all_blocks if str(b.get("text") or "").strip())
        final_blocks, duplicates_removed = merge_detections(all_blocks)
        quality_warnings = assess_quality(img, final_blocks)
        proc_ms = int((time.perf_counter() - t_start) * 1000)

        return {
            "blocks": final_blocks,
            "processing_time_ms": proc_ms,
            "metrics": {
                "mode": "enhanced",
                "pass_counts": pass_counts,
                "pass_ms": pass_ms,
                "tiles_run": tiles_run,
                "roi_retries": roi_retries,
                "dot_matrix_rois_run": dot_matrix_rois_run,
                "orientation_retries": orientation_retries,
                "edge_strips_run": edge_strips_run,
                "raw_detections": raw_non_empty,
                "final_detections": len(final_blocks),
                "duplicates_removed": duplicates_removed,
                "budget_exhausted": budget_exhausted,
            },
            "quality_warnings": quality_warnings,
        }

    def extract_text(self, image_bytes: bytes) -> Tuple[List[Dict[str, Any]], int]:
        """Run OCR and return (blocks, processing_time_ms) in decoded BGR image coordinates."""
        detailed = self.extract_text_detailed(image_bytes)
        return detailed["blocks"], detailed["processing_time_ms"]

ocr_engine = OCREngine()

import logging
import math
import time
from collections.abc import Mapping
from typing import Any, Dict, List, Optional, Tuple

import cv2
import numpy as np
from paddleocr import PaddleOCR

from app.geometry import (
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
        return cls._instance
        
    def initialize(self):
        if self.initialized:
            return
            
        start_time = time.time()
        logger.info("Initializing PaddleOCR model (this may take a moment)...")
        self.ocr = PaddleOCR(use_textline_orientation=True, lang='en')
        self.version = "paddleocr_v2.6+_enhanced"
        self.init_time_ms = int((time.time() - start_time) * 1000)
        logger.info(f"PaddleOCR initialized in {self.init_time_ms} ms.")
        self.initialized = True
        
    def extract_text(self, image_bytes: bytes) -> Tuple[List[Dict[str, Any]], int]:
        """Run multi-pass OCR and return blocks in decoded BGR image coordinates.

        Bounding boxes use continuous pixel-boundary frame [0, W] x [0, H] of the
        BGR array returned by cv2.imdecode(..., cv2.IMREAD_COLOR) (post-OpenCV
        EXIF orientation handling, prior to OCR crops, scaling, or rotations).
        UVDoc unwarping is deliberately disabled per call on all three passes
        so coordinates stay geometrically traceable; recognition quality on
        strongly curved packaging may change without UVDoc unwarping.
        """
        if not self.initialized:
            self.initialize()

        start_time = time.time()

        np_arr = np.frombuffer(image_bytes, np.uint8)
        img = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)

        if img is None:
            raise ValueError("Failed to decode image bytes into a valid image matrix.")

        h, w = img.shape[:2]

        # 1. Base inference (keep DocOri active; disable non-invertible UVDoc per call)
        result = self.ocr.ocr(
            img,
            use_doc_orientation_classify=True,
            use_doc_unwarping=False,
        )
        blocks: List[Dict[str, Any]] = []
        if result and isinstance(result, (list, tuple)) and isinstance(result[0], Mapping) and len(result[0]) > 0:
            ori_ok, doc_ori_affine = _resolve_doc_ori_affine(
                result[0],
                w,
                h,
                input_img=img,
            )
            if ori_ok:
                blocks = _parse_paddle_result(
                    result,
                    affine_matrix=doc_ori_affine,
                    image_w=w,
                    image_h=h,
                )

        # Lightweight Enhancement: Target small-text/right-edge crop
        crop_x = int(w * 0.7)
        crop_y = 0
        crop = img[crop_y:h, crop_x:w]

        if crop.size > 0:
            # Upscale 2x
            crop_up = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)

            # Mild contrast/sharpness enhancement
            # Unsharp mask
            gaussian = cv2.GaussianBlur(crop_up, (0, 0), 2.0)
            enhanced = cv2.addWeighted(crop_up, 1.5, gaussian, -0.5, 0)
            scaled_h, scaled_w = enhanced.shape[:2]

            # Rotate 90 CW and 90 CCW and run OCR without DocOri or UVDoc
            crop_90 = cv2.rotate(enhanced, cv2.ROTATE_90_CLOCKWISE)
            res_90 = self.ocr.ocr(
                crop_90,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
            )
            if _verify_strip_unmodified(
                res_90,
                expected_img=crop_90,
                pass_name="Pass 2 (90 CW strip)",
            ):
                blocks_90 = _parse_paddle_result(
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
                blocks.extend(blocks_90)

            crop_270 = cv2.rotate(enhanced, cv2.ROTATE_90_COUNTERCLOCKWISE)
            res_270 = self.ocr.ocr(
                crop_270,
                use_doc_orientation_classify=False,
                use_doc_unwarping=False,
            )
            if _verify_strip_unmodified(
                res_270,
                expected_img=crop_270,
                pass_name="Pass 3 (90 CCW strip)",
            ):
                blocks_270 = _parse_paddle_result(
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
                blocks.extend(blocks_270)
            
        # Deduplicate
        seen = set()
        final_blocks = []
        for b in blocks:
            txt = str(b['text']).strip().upper()
            if not txt: continue
            
            # Simple dedup based on text content (since crops often duplicate main image text)
            if txt not in seen:
                seen.add(txt)
                final_blocks.append(b)
                
        processing_time_ms = int((time.time() - start_time) * 1000)
        return final_blocks, processing_time_ms

ocr_engine = OCREngine()

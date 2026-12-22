"""Deterministic coordinate-restoration and regression tests for ocr_api/paddle_engine.py."""

import io
import logging
import math

import cv2
import numpy as np
import pytest
from PIL import Image

from ocr_api.paddle_engine import (
    OCREngine,
    _parse_paddle_result,
    _resolve_doc_ori_affine,
    _verify_strip_unmodified,
)
from ocr_api.geometry import (
    apply_affine,
    apply_crop_offset,
    apply_rotation,
    apply_scale,
    bbox_iou,
    bbox_to_corners,
    build_paddlex_boundary_rotation_matrix,
    build_paddlex_rotation_matrix,
    clamp_bbox,
    invert_polygon,
    paddlex_rotated_dimensions,
    polygon_to_bbox,
)


def _make_isolated_engine(mock_ocr) -> OCREngine:
    """Create an OCREngine instance without touching the global singleton."""
    eng = object.__new__(OCREngine)
    eng.initialized = True
    eng.ocr = mock_ocr
    eng.version = "test_mock"
    return eng


def _rect_poly(bbox, *, allow_negative: bool = False):
    return [list(pt) for pt in bbox_to_corners(bbox, allow_negative=allow_negative)]


def _encode_png(img_bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img_bgr)
    assert ok
    return buf.tobytes()


def _forward_strip_poly(
    bbox,
    *,
    x_offset: float,
    y_offset: float,
    scale_x: float,
    scale_y: float,
    rotation_deg: float,
    direction: str,
    pre_rot_w: float,
    pre_rot_h: float,
    affine_matrix=None,
):
    pts = bbox_to_corners(bbox)
    pts = apply_crop_offset(pts, x_offset=x_offset, y_offset=y_offset)
    pts = apply_scale(pts, scale_x=scale_x, scale_y=scale_y)
    if rotation_deg != 0:
        pts = apply_rotation(
            pts,
            rotation_deg,
            pre_rot_w,
            pre_rot_h,
            direction=direction,
        )
    if affine_matrix is not None:
        pts = apply_affine(pts, affine_matrix, allow_negative=True)
    return [list(pt) for pt in pts]


# ---------------------------------------------------------------------------
# A. Parser tests
# ---------------------------------------------------------------------------


def test_parse_upright_identity_and_numpy_polys():
    poly_list = [[40, 50], [180, 50], [180, 90], [40, 90]]
    poly_np = np.array([[210, 120], [360, 120], [360, 165], [210, 165]], dtype=np.int16)
    res = [
        {
            "rec_texts": ["BATCH 01", "EXP 2027"],
            "rec_scores": [0.98, 0.94],
            "rec_polys": [poly_list, poly_np],
        }
    ]
    blocks = _parse_paddle_result(res, image_w=600, image_h=400)
    assert blocks == [
        {"text": "BATCH 01", "confidence": 0.98, "bbox": [40, 50, 180, 90]},
        {"text": "EXP 2027", "confidence": 0.94, "bbox": [210, 120, 360, 165]},
    ]


@pytest.mark.parametrize("doc_angle", [90, 180, 270])
def test_parse_docori_rotations_inverted_via_boundary_matrix(doc_angle):
    orig_w, orig_h = 600, 400
    orig_bbox = [40.0, 70.0, 210.0, 115.0]
    matrix = build_paddlex_boundary_rotation_matrix(orig_w, orig_h, doc_angle)
    rot_poly = apply_affine(bbox_to_corners(orig_bbox), matrix)
    rot_poly_np = np.array([[round(x), round(y)] for x, y in rot_poly], dtype=np.int16)

    res = [
        {
            "rec_texts": [f"DOCORI_{doc_angle}"],
            "rec_scores": [0.97],
            "rec_polys": [rot_poly_np],
        }
    ]
    blocks = _parse_paddle_result(
        res,
        affine_matrix=matrix,
        image_w=orig_w,
        image_h=orig_h,
    )
    assert len(blocks) == 1
    expected_cont = clamp_bbox(
        polygon_to_bbox(
            invert_polygon(rot_poly_np, affine_matrix=matrix, allow_negative=True),
            allow_negative=True,
        ),
        orig_w,
        orig_h,
    )
    assert blocks[0]["bbox"] == [
        math.floor(expected_cont[0]),
        math.floor(expected_cont[1]),
        math.ceil(expected_cont[2]),
        math.ceil(expected_cont[3]),
    ]
    # Note: build_paddlex_boundary_rotation_matrix uses float64 cos/sin, so
    # trig noise ~1e-14 before floor/ceil can widen integer bounds by at most 1 px
    # outward without ever shrinking the box.
    x1, y1, x2, y2 = blocks[0]["bbox"]
    assert 0 <= x1 <= orig_bbox[0] and orig_bbox[2] <= x2 <= orig_w
    assert 0 <= y1 <= orig_bbox[1] and orig_bbox[3] <= y2 <= orig_h
    assert abs(x1 - orig_bbox[0]) <= 1 and abs(x2 - orig_bbox[2]) <= 1
    assert abs(y1 - orig_bbox[1]) <= 1 and abs(y2 - orig_bbox[3]) <= 1


def test_parse_crop_offset_restoration():
    res = [
        {
            "rec_texts": ["NET WT"],
            "rec_scores": [0.92],
            "rec_polys": [_rect_poly([15, 20, 95, 65])],
        }
    ]
    blocks = _parse_paddle_result(
        res,
        x_offset=420,
        y_offset=35,
        image_w=600,
        image_h=400,
    )
    assert blocks == [
        {"text": "NET WT", "confidence": 0.92, "bbox": [435, 55, 515, 100]}
    ]


def test_parse_scaling_2x_and_anisotropic():
    res = [
        {
            "rec_texts": ["EVEN", "ODD"],
            "rec_scores": [0.95, 0.91],
            "rec_polys": [
                _rect_poly([200, 100, 350, 160]),
                _rect_poly([101, 21, 151, 51]),
            ],
        }
    ]
    blocks_2x = _parse_paddle_result(res, scale_x=2.0, scale_y=2.0, image_w=600, image_h=400)
    assert blocks_2x[0]["bbox"] == [100, 50, 175, 80]
    # [50.5, 10.5, 75.5, 25.5] rounds outward to [50, 10, 76, 26]
    assert blocks_2x[1]["bbox"] == [50, 10, 76, 26]

    blocks_aniso = _parse_paddle_result(
        [
            {
                "rec_texts": ["ANISO"],
                "rec_scores": [0.9],
                "rec_polys": [_rect_poly([200, 150, 300, 300])],
            }
        ],
        scale_x=2.0,
        scale_y=1.5,
        image_w=600,
        image_h=400,
    )
    assert blocks_aniso[0]["bbox"] == [100, 100, 150, 200]


@pytest.mark.parametrize("direction", ["cw", "ccw"])
def test_parse_crop_plus_scale_plus_cw_and_ccw_rotation(direction):
    full_w, full_h = 600, 410
    crop_x, crop_y = 420, 10
    pre_rot_w = (full_w - crop_x) * 2
    pre_rot_h = (full_h - crop_y) * 2
    orig_bbox = [455.0, 75.0, 505.0, 245.0]

    poly = _forward_strip_poly(
        orig_bbox,
        x_offset=crop_x,
        y_offset=crop_y,
        scale_x=2.0,
        scale_y=2.0,
        rotation_deg=90,
        direction=direction,
        pre_rot_w=pre_rot_w,
        pre_rot_h=pre_rot_h,
    )
    blocks = _parse_paddle_result(
        [{"rec_texts": ["STRIP"], "rec_scores": [0.96], "rec_polys": [poly]}],
        x_offset=crop_x,
        y_offset=crop_y,
        rotation_deg=90,
        orig_w=pre_rot_w,
        orig_h=pre_rot_h,
        scale_x=2.0,
        scale_y=2.0,
        direction=direction,
        image_w=full_w,
        image_h=full_h,
    )
    assert blocks == [
        {"text": "STRIP", "confidence": 0.96, "bbox": [455, 75, 505, 245]}
    ]


def test_parse_affine_and_rotation_combined():
    crop_x, crop_y = 30, 20
    pre_rot_w, pre_rot_h = 120, 80
    # Well-conditioned sheared & translated affine applied after 90 CW rotation
    affine = [
        [1.25, -0.5, 15.0],
        [0.25, 1.5, 20.0],
    ]
    orig_bbox = [42.0, 28.0, 74.0, 46.0]
    poly = _forward_strip_poly(
        orig_bbox,
        x_offset=crop_x,
        y_offset=crop_y,
        scale_x=2.0,
        scale_y=2.0,
        rotation_deg=90,
        direction="cw",
        pre_rot_w=pre_rot_w,
        pre_rot_h=pre_rot_h,
        affine_matrix=affine,
    )
    blocks = _parse_paddle_result(
        [{"rec_texts": ["COMBO"], "rec_scores": [0.93], "rec_polys": [poly]}],
        x_offset=crop_x,
        y_offset=crop_y,
        rotation_deg=90,
        orig_w=pre_rot_w,
        orig_h=pre_rot_h,
        scale_x=2.0,
        scale_y=2.0,
        direction="cw",
        affine_matrix=affine,
        image_w=200,
        image_h=200,
    )
    assert blocks == [
        {"text": "COMBO", "confidence": 0.93, "bbox": [42, 28, 74, 46]}
    ]


def test_parse_partial_oob_clamped_to_image_bounds():
    res = [
        {
            "rec_texts": ["LEFT_TOP", "RIGHT_BOTTOM"],
            "rec_scores": [0.9, 0.85],
            "rec_polys": [
                _rect_poly([-12.4, -3.2, 60.7, 25.1], allow_negative=True),
                _rect_poly([540.3, 360.8, 635.9, 430.2]),
            ],
        }
    ]
    blocks = _parse_paddle_result(res, image_w=600, image_h=400)
    assert blocks == [
        {"text": "LEFT_TOP", "confidence": 0.9, "bbox": [0, 0, 61, 26]},
        {"text": "RIGHT_BOTTOM", "confidence": 0.85, "bbox": [540, 360, 600, 400]},
    ]


def test_parse_fully_oob_rejected_safely_without_crashing_valid_blocks(caplog):
    res = [
        {
            "rec_texts": ["OOB_LEFT", "VALID", "OOB_RIGHT", "OOB_BOTTOM"],
            "rec_scores": [0.8, 0.95, 0.82, 0.81],
            "rec_polys": [
                _rect_poly([-80, 10, -5, 40], allow_negative=True),
                _rect_poly([20, 30, 120, 70]),
                _rect_poly([600, 10, 650, 40]),
                _rect_poly([10, 400, 50, 450]),
            ],
        }
    ]
    with caplog.at_level(logging.WARNING):
        blocks = _parse_paddle_result(res, image_w=600, image_h=400)

    assert blocks == [{"text": "VALID", "confidence": 0.95, "bbox": [20, 30, 120, 70]}]
    assert len(caplog.records) == 3


def test_parse_malformed_and_nonfinite_polygons_skipped_safely(caplog):
    bad_nan = [[float("nan"), 10], [50, 10], [50, 40], [10, 40]]
    bad_inf = [[10, float("inf")], [50, 10], [50, 40], [10, 40]]
    bad_2pt = [[10, 10], [50, 40]]
    bad_3d = [[10, 10, 1], [50, 10, 1], [50, 40, 1], [10, 40, 1]]
    bad_collinear_h = [[10, 20], [50, 20], [30, 20]]
    bad_collinear_diag = [[10, 10], [20, 20], [15, 15]]
    bad_bool_pt = [[True, 10], [50, 10], [50, 40], [10, 40]]
    valid_poly = _rect_poly([100, 100, 200, 140])

    res = [
        {
            "rec_texts": [
                "NAN",
                "INF",
                "TWO_PT",
                "THREE_D",
                "COLL_H",
                "COLL_D",
                "BOOL_PT",
                "NAN_SCORE",
                "BOOL_SCORE",
                "NONE_POLY",
                "OK",
            ],
            "rec_scores": [
                0.9,
                0.9,
                0.9,
                0.9,
                0.9,
                0.9,
                0.9,
                float("nan"),
                True,
                0.9,
                0.99,
            ],
            "rec_polys": [
                bad_nan,
                bad_inf,
                bad_2pt,
                bad_3d,
                bad_collinear_h,
                bad_collinear_diag,
                bad_bool_pt,
                valid_poly,
                valid_poly,
                None,
                valid_poly,
            ],
        }
    ]
    with caplog.at_level(logging.WARNING):
        blocks = _parse_paddle_result(res, image_w=600, image_h=400)

    assert blocks == [{"text": "OK", "confidence": 0.99, "bbox": [100, 100, 200, 140]}]
    assert len(caplog.records) == 10


def test_parse_tiny_valid_box_survives_and_rounds_outward():
    tiny_poly = [
        [10.2, 20.3],
        [10.2 + 5e-13, 20.3],
        [10.2 + 5e-13, 21.0],
        [10.2, 21.0],
    ]
    # Also verify a tiny positive box right against an integer boundary [10.0, 20.0]
    edge_poly = [
        [10.0, 20.0],
        [10.0 + 5e-13, 20.0],
        [10.0 + 5e-13, 21.0],
        [10.0, 21.0],
    ]
    res = [
        {
            "rec_texts": ["TINY_INTERIOR", "TINY_INT_EDGE"],
            "rec_scores": [0.91, 0.92],
            "rec_polys": [tiny_poly, edge_poly],
        }
    ]
    blocks = _parse_paddle_result(res, image_w=600, image_h=400)
    assert blocks == [
        {"text": "TINY_INTERIOR", "confidence": 0.91, "bbox": [10, 20, 11, 21]},
        {"text": "TINY_INT_EDGE", "confidence": 0.92, "bbox": [10, 20, 11, 21]},
    ]


def test_parse_outward_rounding_never_shrinks_continuous_box():
    cont_boxes = [
        [10.89, 20.75, 50.01, 80.12],
        [0.9, 0.9, 1.1, 1.1],
        [599.2, 399.1, 599.9, 399.8],
    ]
    res = [
        {
            "rec_texts": ["B0", "B1", "B2"],
            "rec_scores": [0.9, 0.9, 0.9],
            "rec_polys": [_rect_poly(b) for b in cont_boxes],
        }
    ]
    blocks = _parse_paddle_result(res, image_w=600, image_h=400)
    assert len(blocks) == 3
    for block, (cx1, cy1, cx2, cy2) in zip(blocks, cont_boxes):
        ix1, iy1, ix2, iy2 = block["bbox"]
        assert all(type(v) is int for v in block["bbox"])
        assert ix1 <= cx1 and iy1 <= cy1 and ix2 >= cx2 and iy2 >= cy2
        assert ix1 == math.floor(cx1)
        assert iy1 == math.floor(cy1)
        assert ix2 == math.ceil(cx2)
        assert iy2 == math.ceil(cy2)
        assert 0 <= ix1 < ix2 <= 600
        assert 0 <= iy1 < iy2 <= 400


# ---------------------------------------------------------------------------
# B. Recognition alignment tests
# ---------------------------------------------------------------------------


def test_rec_polys_aligns_1_to_1_with_texts_and_scores():
    p_a = _rect_poly([10, 10, 80, 30])
    p_b = _rect_poly([10, 50, 120, 80])
    # dt_polys intentionally reversed and differently sized; rec_polys must govern.
    res = [
        {
            "rec_texts": ["FIRST", "SECOND"],
            "rec_scores": [0.96, 0.89],
            "rec_polys": [p_a, p_b],
            "dt_polys": [p_b, _rect_poly([200, 200, 250, 250]), p_a],
        }
    ]
    blocks = _parse_paddle_result(res, image_w=600, image_h=400)
    assert blocks == [
        {"text": "FIRST", "confidence": 0.96, "bbox": [10, 10, 80, 30]},
        {"text": "SECOND", "confidence": 0.89, "bbox": [10, 50, 120, 80]},
    ]


def test_recognition_filtered_results_do_not_use_unmatched_dt_polys():
    # Simulate PaddleX dropping dt_polys[0] during recognition score filtering.
    p_dropped = _rect_poly([10, 10, 50, 30])
    p_kept_1 = _rect_poly([100, 40, 220, 75])
    p_kept_2 = _rect_poly([100, 100, 260, 135])
    res = [
        {
            "rec_texts": ["KEEP_1", "KEEP_2"],
            "rec_scores": [0.95, 0.88],
            "rec_polys": [p_kept_1, p_kept_2],
            "dt_polys": [p_dropped, p_kept_1, p_kept_2],
        }
    ]
    blocks = _parse_paddle_result(res, image_w=600, image_h=400)
    assert blocks == [
        {"text": "KEEP_1", "confidence": 0.95, "bbox": [100, 40, 220, 75]},
        {"text": "KEEP_2", "confidence": 0.88, "bbox": [100, 100, 260, 135]},
    ]


@pytest.mark.parametrize("rec_polys_present", [False, True])
def test_missing_rec_polys_falls_back_to_dt_polys(rec_polys_present):
    p0 = _rect_poly([20, 30, 140, 70])
    res_dict = {
        "rec_texts": ["LEGACY"],
        "rec_scores": [0.93],
        "dt_polys": [p0],
    }
    if rec_polys_present:
        res_dict["rec_polys"] = None

    blocks = _parse_paddle_result([res_dict], image_w=600, image_h=400)
    assert blocks == [{"text": "LEGACY", "confidence": 0.93, "bbox": [20, 30, 140, 70]}]


def test_explicit_empty_rec_polys_does_not_fallback_to_dt_polys(caplog):
    p0 = _rect_poly([20, 30, 140, 70])
    # All detections filtered out during recognition
    res_empty_all = [
        {
            "rec_texts": [],
            "rec_scores": [],
            "rec_polys": [],
            "dt_polys": [p0],
        }
    ]
    assert _parse_paddle_result(res_empty_all, image_w=600, image_h=400) == []

    # Even if rec_texts were non-empty, rec_polys=[] must NEVER pull dt_polys
    res_mismatched = [
        {
            "rec_texts": ["TEXT"],
            "rec_scores": [0.9],
            "rec_polys": [],
            "dt_polys": [p0],
        }
    ]
    with caplog.at_level(logging.WARNING):
        blocks = _parse_paddle_result(res_mismatched, image_w=600, image_h=400)
    assert blocks == []
    assert any("length mismatch" in r.message.lower() for r in caplog.records)


@pytest.mark.parametrize(
    "res_dict",
    [
        # Missing rec_polys + filtered dt_polys length > rec_texts
        {
            "rec_texts": ["SECOND"],
            "rec_scores": [0.95],
            "dt_polys": [_rect_poly([1, 1, 10, 10]), _rect_poly([50, 50, 90, 90])],
        },
        # Fewer rec_polys than rec_texts
        {
            "rec_texts": ["A", "B"],
            "rec_scores": [0.95, 0.9],
            "rec_polys": [_rect_poly([10, 10, 40, 30])],
        },
        # Fewer rec_scores than rec_texts
        {
            "rec_texts": ["A", "B"],
            "rec_scores": [0.95],
            "rec_polys": [_rect_poly([10, 10, 40, 30]), _rect_poly([10, 50, 40, 70])],
        },
        # More rec_scores than rec_texts
        {
            "rec_texts": ["A"],
            "rec_scores": [0.95, 0.8],
            "rec_polys": [_rect_poly([10, 10, 40, 30])],
        },
    ],
)
def test_length_mismatches_do_not_misassociate_text_and_boxes(res_dict, caplog):
    with caplog.at_level(logging.WARNING):
        blocks = _parse_paddle_result([res_dict], image_w=600, image_h=400)
    assert blocks == []
    assert any("length mismatch" in r.message.lower() for r in caplog.records)


# ---------------------------------------------------------------------------
# C. Extract-text invocation & DocOri metadata tests
# ---------------------------------------------------------------------------


def test_extract_text_exact_per_call_kwargs_all_three_passes():
    calls = []

    class FakeOCR:
        def ocr(self, image, **kwargs):
            calls.append((image.shape, dict(kwargs)))
            dpr = {"output_img": image}
            if kwargs.get("use_doc_orientation_classify"):
                dpr["angle"] = 0
                dpr["model_settings"] = {
                    "use_doc_orientation_classify": True,
                    "use_doc_unwarping": False,
                }
            return [
                {
                    "doc_preprocessor_res": dpr,
                    "rec_texts": [],
                    "rec_scores": [],
                    "rec_polys": [],
                }
            ]

    eng = _make_isolated_engine(FakeOCR())
    img = np.full((400, 600, 3), 255, dtype=np.uint8)
    blocks, _ = eng.extract_text(_encode_png(img))

    assert blocks == []
    assert len(calls) == 3

    # Pass 1: full image (H=400, W=600), DocOri=True, UVDoc=False
    assert calls[0][0] == (400, 600, 3)
    assert calls[0][1] == {
        "use_doc_orientation_classify": True,
        "use_doc_unwarping": False,
    }

    # Crop width = 600 - int(600 * 0.7) = 180; 2x -> (800, 360); rotated -> (360, 800)
    # Pass 2: right strip CW, DocOri=False, UVDoc=False
    assert calls[1][0] == (360, 800, 3)
    assert calls[1][1] == {
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
    }

    # Pass 3: right strip CCW, DocOri=False, UVDoc=False
    assert calls[2][0] == (360, 800, 3)
    assert calls[2][1] == {
        "use_doc_orientation_classify": False,
        "use_doc_unwarping": False,
    }


@pytest.mark.parametrize("doc_angle", [0, 90, 180, 270])
def test_extract_text_docori_angle_metadata_inverts_full_pass(doc_angle):
    w, h = 600, 400
    orig_bbox = [50.0, 60.0, 230.0, 100.0]

    # Exact PaddleX pixel-index warp matches DocPreprocessor output_img
    m_idx = np.array(build_paddlex_rotation_matrix(w, h, doc_angle), dtype=np.float64)
    new_w, new_h = paddlex_rotated_dimensions(w, h, doc_angle)
    m_bnd = build_paddlex_boundary_rotation_matrix(w, h, doc_angle)
    fwd_poly = apply_affine(bbox_to_corners(orig_bbox), m_bnd)

    class FakeOCR:
        def __init__(self):
            self.call_idx = 0

        def ocr(self, image, **kwargs):
            self.call_idx += 1
            if self.call_idx == 1:
                rot_img = cv2.warpAffine(image, m_idx, (new_w, new_h))
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": doc_angle,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": False,
                            },
                            "input_img": image,
                            "rot_img": rot_img,
                            "output_img": rot_img,
                        },
                        "rec_texts": ["MAIN LABEL"],
                        "rec_scores": [0.99],
                        "rec_polys": [[list(pt) for pt in fwd_poly]],
                    }
                ]
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": [],
                    "rec_scores": [],
                    "rec_polys": [],
                }
            ]

    eng = _make_isolated_engine(FakeOCR())
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    blocks, _ = eng.extract_text(_encode_png(img))
    assert len(blocks) == 1
    assert blocks[0]["text"] == "MAIN LABEL"
    assert blocks[0]["confidence"] == 0.99

    expected_cont = clamp_bbox(
        polygon_to_bbox(
            invert_polygon(fwd_poly, affine_matrix=m_bnd, allow_negative=True),
            allow_negative=True,
        ),
        w,
        h,
    )
    assert blocks[0]["bbox"] == [
        math.floor(expected_cont[0]),
        math.floor(expected_cont[1]),
        math.ceil(expected_cont[2]),
        math.ceil(expected_cont[3]),
    ]
    x1, y1, x2, y2 = blocks[0]["bbox"]
    assert 0 <= x1 <= orig_bbox[0] and orig_bbox[2] <= x2 <= w
    assert 0 <= y1 <= orig_bbox[1] and orig_bbox[3] <= y2 <= h
    assert abs(x1 - orig_bbox[0]) <= 1 and abs(x2 - orig_bbox[2]) <= 1
    assert abs(y1 - orig_bbox[1]) <= 1 and abs(y2 - orig_bbox[3]) <= 1


def test_extract_text_docori_angle_minus_one_verified_vs_unverified(caplog):
    w, h = 600, 400
    poly = _rect_poly([50, 60, 230, 100])

    class VerifiedMinusOneOCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            if self.idx == 1:
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": -1,
                            "model_settings": {
                                "use_doc_orientation_classify": False,
                                "use_doc_unwarping": False,
                            },
                            "input_img": image,
                            "rot_img": image,
                            "output_img": image,
                        },
                        "rec_texts": ["SAFE_IDENTITY"],
                        "rec_scores": [0.95],
                        "rec_polys": [poly],
                    }
                ]
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": [],
                    "rec_scores": [],
                    "rec_polys": [],
                }
            ]

    eng_ok = _make_isolated_engine(VerifiedMinusOneOCR())
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    # Put an asymmetric pattern in img so array_equal isn't trivially all-255
    img[10:20, 30:80] = 0
    png_bytes = _encode_png(img)

    blocks_ok, _ = eng_ok.extract_text(png_bytes)
    assert blocks_ok == [
        {"text": "SAFE_IDENTITY", "confidence": 0.95, "bbox": [50, 60, 230, 100]}
    ]

    # Unverified cases for angle == -1: missing output_img, silently rotated,
    # contradictory flag, missing/None/True use_doc_unwarping, or modified rot_img.
    for bad_case in (
        "missing_output",
        "silently_rotated_180",
        "contradictory_flag",
        "missing_unwarping",
        "none_unwarping",
        "true_unwarping",
        "modified_rot_img",
    ):

        class UnverifiedMinusOneOCR:
            def __init__(self, mode):
                self.idx = 0
                self.mode = mode

            def ocr(self, image, **kwargs):
                self.idx += 1
                if self.idx == 1:
                    if self.mode == "missing_unwarping":
                        settings = {"use_doc_orientation_classify": False}
                    elif self.mode == "none_unwarping":
                        settings = {
                            "use_doc_orientation_classify": False,
                            "use_doc_unwarping": None,
                        }
                    elif self.mode == "true_unwarping":
                        settings = {
                            "use_doc_orientation_classify": False,
                            "use_doc_unwarping": True,
                        }
                    else:
                        settings = {
                            "use_doc_orientation_classify": self.mode == "contradictory_flag",
                            "use_doc_unwarping": False,
                        }
                    dpr = {
                        "angle": -1,
                        "model_settings": settings,
                        "input_img": image,
                    }
                    if self.mode == "silently_rotated_180":
                        dpr["output_img"] = cv2.rotate(image, cv2.ROTATE_180)
                    elif self.mode != "missing_output":
                        dpr["output_img"] = image
                    if self.mode == "modified_rot_img":
                        dpr["rot_img"] = cv2.rotate(image, cv2.ROTATE_180)
                    return [
                        {
                            "doc_preprocessor_res": dpr,
                            "rec_texts": ["UNSAFE"],
                            "rec_scores": [0.95],
                            "rec_polys": [poly],
                        }
                    ]
                return [
                    {
                        "doc_preprocessor_res": {"output_img": image},
                        "rec_texts": [],
                        "rec_scores": [],
                        "rec_polys": [],
                    }
                ]

        caplog.clear()
        eng_bad = _make_isolated_engine(UnverifiedMinusOneOCR(bad_case))
        with caplog.at_level(logging.WARNING):
            blocks_bad, _ = eng_bad.extract_text(png_bytes)
        assert blocks_bad == []
        expected_msg = "use_doc_unwarping=True" if bad_case == "true_unwarping" else "angle=-1"
        assert any(expected_msg in r.message for r in caplog.records)


@pytest.mark.parametrize("angle", [0, 90, 180, 270])
@pytest.mark.parametrize(
    "bad_settings",
    [
        None,
        "invalid",
        {},
        {"use_doc_orientation_classify": True},
        {"use_doc_orientation_classify": True, "use_doc_unwarping": None},
        {"use_doc_orientation_classify": True, "use_doc_unwarping": True},
        {"use_doc_orientation_classify": False, "use_doc_unwarping": False},
        {"use_doc_orientation_classify": None, "use_doc_unwarping": False},
        {"use_doc_unwarping": False},
    ],
)
def test_resolve_doc_ori_affine_rejects_unverified_model_settings(angle, bad_settings, caplog):
    w, h = 600, 400
    exp_w, exp_h = paddlex_rotated_dimensions(w, h, angle) if angle != 0 else (w, h)
    out_img = np.full((exp_h, exp_w, 3), 255, dtype=np.uint8)
    dpr = {
        "angle": angle,
        "output_img": out_img,
    }
    if bad_settings is not None:
        dpr["model_settings"] = bad_settings

    # Also cover explicit model_settings=None vs omitted model_settings
    for use_explicit_none in ([False, True] if bad_settings is None else [False]):
        case_dpr = dict(dpr)
        if use_explicit_none:
            case_dpr["model_settings"] = None
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            ok, matrix = _resolve_doc_ori_affine({"doc_preprocessor_res": case_dpr}, w, h)
        assert (ok, matrix) == (False, None)
        assert len(caplog.records) == 1

    # End-to-end check via extract_text ensures Pass 1 blocks are dropped safely
    class BadSettingsPass1OCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            if self.idx == 1:
                case_dpr = dict(dpr)
                case_dpr["output_img"] = np.full((exp_h, exp_w, 3), 255, dtype=np.uint8)
                return [
                    {
                        "doc_preprocessor_res": case_dpr,
                        "rec_texts": ["REJECTED"],
                        "rec_scores": [0.95],
                        "rec_polys": [_rect_poly([20, 20, 120, 60])],
                    }
                ]
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": [],
                    "rec_scores": [],
                    "rec_polys": [],
                }
            ]

    eng = _make_isolated_engine(BadSettingsPass1OCR())
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    caplog.clear()
    with caplog.at_level(logging.WARNING):
        blocks, _ = eng.extract_text(_encode_png(img))
    assert blocks == []
    assert len(caplog.records) >= 1


def test_resolve_doc_ori_affine_angle_none_requires_verified_no_preprocessor_identity(caplog):
    w, h = 60, 40
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    img[5:15, 10:30] = 42

    # Valid no-preprocessor output_img exact pixel match
    ok, mat = _resolve_doc_ori_affine(
        {
            "model_settings": {"use_doc_preprocessor": False},
            "doc_preprocessor_res": {"output_img": img.copy()},
        },
        w,
        h,
        input_img=img,
    )
    assert (ok, mat) == (True, None)

    # Rejected if use_doc_preprocessor is not False, pixels modified, or model_settings present & contradictory
    bad_cases = [
        {"model_settings": {"use_doc_preprocessor": True}, "doc_preprocessor_res": {"output_img": img}},
        {"doc_preprocessor_res": {"output_img": img}},
        {"model_settings": {"use_doc_preprocessor": False}, "doc_preprocessor_res": {"output_img": cv2.rotate(img, cv2.ROTATE_180)}},
        {"model_settings": {"use_doc_preprocessor": False}, "doc_preprocessor_res": {"output_img": img, "model_settings": {"use_doc_orientation_classify": True, "use_doc_unwarping": False}}},
        {"model_settings": {"use_doc_preprocessor": False}, "doc_preprocessor_res": {"output_img": img, "rot_img": np.zeros_like(img)}},
    ]
    for res_dict in bad_cases:
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            ok, mat = _resolve_doc_ori_affine(res_dict, w, h, input_img=img)
        assert (ok, mat) == (False, None)
        assert len(caplog.records) == 1


def test_verify_strip_unmodified_accepts_only_pixel_identical_and_safe_metadata(caplog):
    strip = np.full((80, 120, 3), 255, dtype=np.uint8)
    strip[10:30, 15:60] = 0

    # 1. Valid minimal PaddleX use_doc_preprocessor=False response (copy with identical pixels)
    assert _verify_strip_unmodified(
        [{"doc_preprocessor_res": {"output_img": strip.copy()}}],
        expected_img=strip,
        pass_name="Pass 2",
    ) is True

    # 2. Valid explicit False model_settings + no-rotation angle
    for allowed_angle in (-1, 0):
        assert _verify_strip_unmodified(
            [
                {
                    "doc_preprocessor_res": {
                        "angle": allowed_angle,
                        "model_settings": {
                            "use_doc_orientation_classify": False,
                            "use_doc_unwarping": False,
                        },
                        "rot_img": strip.copy(),
                        "output_img": strip.copy(),
                    }
                }
            ],
            expected_img=strip,
            pass_name="Pass 2",
        ) is True

    # Modified pixels with identical shape
    flipped = cv2.rotate(strip, cv2.ROTATE_180)
    one_px_changed = strip.copy()
    one_px_changed[0, 0, 0] = 123

    invalid_results = [
        [],
        [{}],
        [None],
        [{"rec_texts": []}],  # missing doc_preprocessor_res
        [{"doc_preprocessor_res": None}],
        [{"doc_preprocessor_res": ["not_a_mapping"]}],
        [{"doc_preprocessor_res": {}}],  # missing output_img
        [{"doc_preprocessor_res": {"output_img": None}}],
        [{"doc_preprocessor_res": {"output_img": strip.tolist()}}],  # non-ndarray
        [{"doc_preprocessor_res": {"output_img": cv2.rotate(strip, cv2.ROTATE_90_CLOCKWISE)}}],  # wrong dims
        [{"doc_preprocessor_res": {"output_img": flipped}}],  # same shape, rotated pixels
        [{"doc_preprocessor_res": {"output_img": one_px_changed}}],  # same shape, 1 px altered
        [{"doc_preprocessor_res": {"output_img": strip, "rot_img": one_px_changed}}],
        [{"doc_preprocessor_res": {"output_img": strip, "angle": 90}}],
        [{"doc_preprocessor_res": {"output_img": strip, "angle": 180}}],
        [{"doc_preprocessor_res": {"output_img": strip, "angle": 270}}],
        [{"doc_preprocessor_res": {"output_img": strip, "angle": True}}],
        [{"doc_preprocessor_res": {"output_img": strip, "angle": "0"}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": {"use_doc_orientation_classify": False, "use_doc_unwarping": True}}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": {"use_doc_orientation_classify": True, "use_doc_unwarping": False}}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": {}}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": {"use_doc_orientation_classify": False}}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": {"use_doc_unwarping": False}}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": {"use_doc_orientation_classify": None, "use_doc_unwarping": False}}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": None}}],
        [{"doc_preprocessor_res": {"output_img": strip, "model_settings": "bad"}}],
    ]

    for bad_res in invalid_results:
        caplog.clear()
        with caplog.at_level(logging.WARNING):
            assert _verify_strip_unmodified(
                bad_res,
                expected_img=strip,
                pass_name="Pass 2",
            ) is False, f"Expected rejection for {bad_res!r}"
        assert len(caplog.records) == 1


def test_extract_text_rejects_strip_with_modified_pixels_or_missing_dpr(caplog):
    w, h = 600, 400
    strip_poly = _rect_poly([40, 110, 422, 196])

    class TamperedStripOCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            if self.idx == 1:
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": 0,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": False,
                            },
                            "output_img": image,
                        },
                        "rec_texts": [],
                        "rec_scores": [],
                        "rec_polys": [],
                    }
                ]
            if self.idx == 2:
                # Same shape, but pixels rotated 180 relative to strip input
                return [
                    {
                        "doc_preprocessor_res": {
                            "output_img": cv2.rotate(image, cv2.ROTATE_180),
                        },
                        "rec_texts": ["MODIFIED_PIXELS"],
                        "rec_scores": [0.99],
                        "rec_polys": [strip_poly],
                    }
                ]
            # Pass 3 omits doc_preprocessor_res entirely
            return [
                {
                    "rec_texts": ["MISSING_DPR"],
                    "rec_scores": [0.99],
                    "rec_polys": [strip_poly],
                }
            ]

    eng = _make_isolated_engine(TamperedStripOCR())
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    # Draw asymmetric marker inside right strip so ROTATE_180 changes pixels
    img[20:60, 450:520] = 0

    with caplog.at_level(logging.WARNING):
        blocks, _ = eng.extract_text(_encode_png(img))

    assert blocks == []
    assert any("pixels differ" in r.message for r in caplog.records)
    assert any("missing or invalid doc_preprocessor_res" in r.message for r in caplog.records)


def test_extract_text_skips_unexpected_uvdoc_or_invalid_angles(caplog):
    w, h = 600, 400
    poly = _rect_poly([50, 60, 230, 100])

    class BadPreprocOCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            if self.idx == 1:
                # Pass 1 claims UVDoc ran despite use_doc_unwarping=False
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": 0,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": True,
                            },
                            "output_img": image,
                        },
                        "rec_texts": ["WARPED"],
                        "rec_scores": [0.95],
                        "rec_polys": [poly],
                    }
                ]
            if self.idx == 2:
                # Pass 2 claims DocOri unexpectedly rotated the strip
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": 90,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": False,
                            },
                            "output_img": image,
                        },
                        "rec_texts": ["DOUBLE_ROT"],
                        "rec_scores": [0.92],
                        "rec_polys": [poly],
                    }
                ]
            # Pass 3 stays valid so strip recovery doesn't crash
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": ["CLEAN_CCW"],
                    "rec_scores": [0.94],
                    "rec_polys": [_rect_poly([120, 40, 320, 100])],
                }
            ]

    eng = _make_isolated_engine(BadPreprocOCR())
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    with caplog.at_level(logging.WARNING):
        blocks, _ = eng.extract_text(_encode_png(img))

    assert len(blocks) == 1
    assert blocks[0]["text"] == "CLEAN_CCW"
    assert any("use_doc_unwarping=True" in r.message for r in caplog.records)
    assert any("unexpectedly enabled doc preprocessor" in r.message for r in caplog.records)


def test_extract_text_exif_orientation_uses_decoded_frame():
    # Store 600x400 raw image with EXIF Orientation=6 (90 CW display -> decoded 400x600).
    raw_pil = Image.new("RGB", (600, 400), color="white")
    exif = Image.Exif()
    exif[0x0112] = 6
    buf = io.BytesIO()
    raw_pil.save(buf, format="JPEG", exif=exif)
    jpeg_bytes = buf.getvalue()

    decoded = cv2.imdecode(np.frombuffer(jpeg_bytes, np.uint8), cv2.IMREAD_COLOR)
    dec_h, dec_w = decoded.shape[:2]
    assert (dec_w, dec_h) == (400, 600)

    seen_shapes = []

    class ExifMockOCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            seen_shapes.append(image.shape[:2])
            if self.idx == 1:
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": 0,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": False,
                            },
                            "output_img": image,
                        },
                        "rec_texts": ["EXIF_OK"],
                        "rec_scores": [0.99],
                        "rec_polys": [_rect_poly([30, 450, 370, 580])],
                    }
                ]
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": [],
                    "rec_scores": [],
                    "rec_polys": [],
                }
            ]

    eng = _make_isolated_engine(ExifMockOCR())
    blocks, _ = eng.extract_text(jpeg_bytes)

    assert seen_shapes[0] == (600, 400)
    assert blocks == [{"text": "EXIF_OK", "confidence": 0.99, "bbox": [30, 450, 370, 580]}]
    x1, y1, x2, y2 = blocks[0]["bbox"]
    assert 0 <= x1 < x2 <= dec_w
    assert 0 <= y1 < y2 <= dec_h


# ---------------------------------------------------------------------------
# D. Regression tests (600 x 400 right-edge vertical text bug)
# ---------------------------------------------------------------------------


def test_regression_600x400_right_edge_audit_polygon_cw_and_ccw():
    """Reproduce and verify fix for the 600x400 right-edge vertical text OOB bug.

    Previously, a crop_90 polygon at [40, 110, 422, 196] returned [440, 55, 631, 98]
    (x_max = 631 > 600, axis-swapped and out-of-bounds). With full inverse
    geometry (crop_x=420, scale=2.0, pre_rot=(360, 800), 90 CW), it maps cleanly
    to [475, 189, 518, 380].
    """
    w, h = 600, 400
    crop_x = int(w * 0.7)  # 420
    crop_90_poly = _rect_poly([40, 110, 422, 196])

    # Asymmetric right-edge box recovered by Pass 3 (90 CCW): [535, 30, 570, 145]
    ccw_gt_box = [535.0, 30.0, 570.0, 145.0]
    crop_270_poly = _forward_strip_poly(
        ccw_gt_box,
        x_offset=crop_x,
        y_offset=0,
        scale_x=2.0,
        scale_y=2.0,
        rotation_deg=90,
        direction="ccw",
        pre_rot_w=(w - crop_x) * 2,
        pre_rot_h=h * 2,
    )

    class AuditRegressionOCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            if self.idx == 1:
                assert kwargs == {
                    "use_doc_orientation_classify": True,
                    "use_doc_unwarping": False,
                }
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": 0,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": False,
                            },
                            "output_img": image,
                        },
                        "rec_texts": ["PRODUCT NAME"],
                        "rec_scores": [0.99],
                        "rec_polys": [_rect_poly([40, 50, 350, 90])],
                    }
                ]
            if self.idx == 2:
                assert kwargs == {
                    "use_doc_orientation_classify": False,
                    "use_doc_unwarping": False,
                }
                return [
                    {
                        "doc_preprocessor_res": {"output_img": image},
                        "rec_texts": ["MRP 199"],
                        "rec_scores": [0.99],
                        "rec_polys": [crop_90_poly],
                    }
                ]
            assert kwargs == {
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
            }
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": ["MFG 2026"],
                    "rec_scores": [0.98],
                    "rec_polys": [crop_270_poly],
                }
            ]

    eng = _make_isolated_engine(AuditRegressionOCR())
    img = np.full((h, w, 3), 255, dtype=np.uint8)
    blocks, _ = eng.extract_text(_encode_png(img))

    assert blocks == [
        {"text": "PRODUCT NAME", "confidence": 0.99, "bbox": [40, 50, 350, 90]},
        {"text": "MRP 199", "confidence": 0.99, "bbox": [475, 189, 518, 380]},
        {"text": "MFG 2026", "confidence": 0.98, "bbox": [535, 30, 570, 145]},
    ]
    for block in blocks:
        x1, y1, x2, y2 = block["bbox"]
        assert 0 <= x1 < x2 <= w
        assert 0 <= y1 < y2 <= h
    # Right-edge strip detections stay within [crop_x, w]
    assert blocks[1]["bbox"][0] >= crop_x and blocks[1]["bbox"][2] <= w
    assert blocks[2]["bbox"][0] >= crop_x and blocks[2]["bbox"][2] <= w


def test_regression_600x400_pixel_level_opencv_strip_cw_and_ccw_roundtrip():
    """Verify real OpenCV crop/resize/unsharp/rotate pixels restore to drawn right-edge rects."""
    w, h = 600, 400
    crop_x = int(w * 0.7)  # 420
    img = np.full((h, w, 3), 255, dtype=np.uint8)

    # Draw asymmetric regions inside the right strip [420, 600] x [0, 400]
    cw_gt = [460, 210, 500, 360]   # tall bar in lower-middle right strip
    ccw_gt = [530, 35, 580, 140]   # separate bar in upper-far-right strip
    img[cw_gt[1]:cw_gt[3], cw_gt[0]:cw_gt[2]] = 0
    img[ccw_gt[1]:ccw_gt[3], ccw_gt[0]:ccw_gt[2]] = 0

    def _dark_poly_from_strip(strip_img, split_x_min=None, split_x_max=None):
        mask = np.all(strip_img < 80, axis=2)
        ys, xs = np.where(mask)
        if split_x_min is not None:
            keep = xs >= split_x_min
            xs, ys = xs[keep], ys[keep]
        if split_x_max is not None:
            keep = xs <= split_x_max
            xs, ys = xs[keep], ys[keep]
        # Convert pixel indices to continuous boundary box [min, min, max+1, max+1]
        box = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        return _rect_poly(box)

    class PixelInspectOCR:
        def __init__(self):
            self.idx = 0

        def ocr(self, image, **kwargs):
            self.idx += 1
            if self.idx == 1:
                return [
                    {
                        "doc_preprocessor_res": {
                            "angle": 0,
                            "model_settings": {
                                "use_doc_orientation_classify": True,
                                "use_doc_unwarping": False,
                            },
                            "output_img": image,
                        },
                        "rec_texts": [],
                        "rec_scores": [],
                        "rec_polys": [],
                    }
                ]
            if self.idx == 2:
                # In crop_90 (w'=800, h'=360): cw_gt has y in [210, 360] -> x' in [80, 380]
                poly_cw = _dark_poly_from_strip(image, split_x_max=450)
                return [
                    {
                        "doc_preprocessor_res": {"output_img": image},
                        "rec_texts": ["PIXEL_CW"],
                        "rec_scores": [0.99],
                        "rec_polys": [poly_cw],
                    }
                ]
            # In crop_270 (w'=800, h'=360): ccw_gt has y in [35, 140] -> x' in [70, 280]
            poly_ccw = _dark_poly_from_strip(image, split_x_max=350)
            return [
                {
                    "doc_preprocessor_res": {"output_img": image},
                    "rec_texts": ["PIXEL_CCW"],
                    "rec_scores": [0.99],
                    "rec_polys": [poly_ccw],
                }
            ]

    eng = _make_isolated_engine(PixelInspectOCR())
    blocks, _ = eng.extract_text(_encode_png(img))

    by_text = {b["text"]: b["bbox"] for b in blocks}
    assert set(by_text.keys()) == {"PIXEL_CW", "PIXEL_CCW"}

    for bbox, gt in ((by_text["PIXEL_CW"], cw_gt), (by_text["PIXEL_CCW"], ccw_gt)):
        x1, y1, x2, y2 = bbox
        assert 0 <= x1 < x2 <= w
        assert 0 <= y1 < y2 <= h
        assert x1 >= crop_x and x2 <= w
        # Unsharp + bicubic resize can introduce <= 2 px edge halo before thresholding
        assert abs(x1 - gt[0]) <= 2
        assert abs(y1 - gt[1]) <= 2
        assert abs(x2 - gt[2]) <= 2
        assert abs(y2 - gt[3]) <= 2
        assert bbox_iou(bbox, gt) >= 0.90

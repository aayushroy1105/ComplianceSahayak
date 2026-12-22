"""Deterministic unit tests for services/ai-ocr/ocr_service/ocr_api/geometry.py."""

import math
import pytest

from ocr_api.geometry import (
    affine_index_to_boundary_matrix,
    apply_affine,
    apply_crop_offset,
    apply_rotation,
    apply_scale,
    bbox_iou,
    bbox_to_corners,
    boundary_to_pixel_index,
    build_paddlex_boundary_rotation_matrix,
    build_paddlex_rotation_matrix,
    clamp_bbox,
    invert_affine,
    invert_affine_matrix,
    invert_bbox,
    invert_crop_offset,
    invert_polygon,
    invert_rotation,
    invert_scale,
    paddlex_rotated_dimensions,
    pixel_index_to_boundary,
    pixel_to_boundary_bbox,
    polygon_to_bbox,
    validate_bbox,
    validate_dimensions,
    validate_polygon,
    validate_scale,
)

TOL = 1e-6


def _assert_bbox_close(actual, expected, tol=TOL):
    assert len(actual) == 4
    for a, e in zip(actual, expected):
        assert math.isfinite(a)
        assert a == pytest.approx(e, abs=tol)


def _assert_polygon_close(actual, expected, tol=TOL):
    assert len(actual) == len(expected)
    for (ax, ay), (ex, ey) in zip(actual, expected):
        assert math.isfinite(ax) and math.isfinite(ay)
        assert ax == pytest.approx(ex, abs=tol)
        assert ay == pytest.approx(ey, abs=tol)


# =============================================================================
# A. Identity
# =============================================================================


def test_identity_transforms_non_square():
    """Identity transforms preserve asymmetric bbox and polygon within 1e-6."""
    orig_w, orig_h = 1000.0, 600.0
    bbox = [73.25, 41.5, 412.75, 189.125]
    corners = bbox_to_corners(bbox)

    _assert_bbox_close(invert_bbox(bbox), bbox)
    _assert_polygon_close(invert_polygon(corners), corners)
    _assert_bbox_close(invert_scale(apply_scale(bbox, 1.0, 1.0), 1.0, 1.0), bbox)
    _assert_bbox_close(invert_crop_offset(apply_crop_offset(bbox, 0.0, 0.0), 0.0, 0.0), bbox)
    _assert_bbox_close(
        invert_rotation(apply_rotation(bbox, 0, orig_w, orig_h), 0, orig_w, orig_h),
        bbox,
    )
    identity_affine = [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]
    _assert_bbox_close(
        invert_affine(apply_affine(bbox, identity_affine), identity_affine),
        bbox,
    )


# =============================================================================
# B. Resize
# =============================================================================


@pytest.mark.parametrize(
    "scale_x, scale_y, label",
    [
        (2.0, 2.0, "2x_upscale"),
        (1.375, 1.625, "fractional_anisotropic_upscale"),
        (2.5, 1.25, "mixed_upscale"),
        (1920.0 / 4032.0, 1440.0 / 3024.0, "fractional_downscale"),
        (0.375, 0.625, "anisotropic_downscale"),
    ],
)
def test_resize_round_trip(scale_x, scale_y, label):
    """2x upscaling, fractional scaling, and downscaling invert accurately."""
    orig_box = [117.125, 64.75, 843.5, 489.25]  # on non-square 1000x600
    corners = bbox_to_corners(orig_box)

    fwd_corners = apply_scale(corners, scale_x, scale_y)
    fwd_box = polygon_to_bbox(fwd_corners)

    assert fwd_box == pytest.approx(
        [
            orig_box[0] * scale_x,
            orig_box[1] * scale_y,
            orig_box[2] * scale_x,
            orig_box[3] * scale_y,
        ],
        abs=TOL,
    )

    rec_corners = invert_scale(fwd_corners, scale_x, scale_y)
    rec_box_from_corners = polygon_to_bbox(rec_corners)
    rec_box_direct = invert_bbox(fwd_box, scale_x=scale_x, scale_y=scale_y)

    _assert_polygon_close(rec_corners, corners)
    _assert_bbox_close(rec_box_from_corners, orig_box)
    _assert_bbox_close(rec_box_direct, orig_box)


# =============================================================================
# C. Crop
# =============================================================================


@pytest.mark.parametrize(
    "orig_box, x_off, y_off",
    [
        ([18.5, 42.25, 275.75, 198.5], 0.0, 0.0),          # left crop (offset 0)
        ([745.5, 82.25, 963.75, 241.5], 700.0, 0.0),       # right-edge 30% strip crop
        ([421.375, 210.625, 899.125, 512.75], 315.5, 142.25),  # non-zero x and y offsets
    ],
)
def test_crop_offset_round_trip(orig_box, x_off, y_off):
    """Left crop, right crop, and non-zero (x, y) crop offsets invert within 1e-6."""
    corners = bbox_to_corners(orig_box)
    fwd_corners = apply_crop_offset(corners, x_offset=x_off, y_offset=y_off)
    fwd_box = polygon_to_bbox(fwd_corners)

    expected_cropped = [
        orig_box[0] - x_off,
        orig_box[1] - y_off,
        orig_box[2] - x_off,
        orig_box[3] - y_off,
    ]
    _assert_bbox_close(fwd_box, expected_cropped)

    rec_corners = invert_crop_offset(fwd_corners, x_offset=x_off, y_offset=y_off)
    _assert_polygon_close(rec_corners, corners)
    _assert_bbox_close(polygon_to_bbox(rec_corners), orig_box)
    _assert_bbox_close(invert_bbox(fwd_box, x_offset=x_off, y_offset=y_off), orig_box)


# =============================================================================
# D. Rotation
# =============================================================================


def test_rotation_exact_coordinates_landscape_1000x600():
    """Verify 0, 90 CW, 90 CCW, and 180 rotations against analytical formulas."""
    w, h = 1000.0, 600.0
    orig_box = [73.25, 41.5, 412.75, 189.125]
    corners = bbox_to_corners(orig_box)

    # 0 deg
    rot0 = apply_rotation(corners, 0, w, h, direction="cw")
    _assert_bbox_close(polygon_to_bbox(rot0), orig_box)
    _assert_bbox_close(invert_bbox(polygon_to_bbox(rot0), rotation_deg=0, orig_w=w, orig_h=h), orig_box)

    # 90 deg clockwise: (x', y') = (H - y, x) -> new frame (600, 1000)
    rot90_cw_corners = apply_rotation(corners, 90, w, h, direction="cw")
    rot90_cw_box = polygon_to_bbox(rot90_cw_corners)
    _assert_bbox_close(
        rot90_cw_box,
        [600.0 - 189.125, 73.25, 600.0 - 41.5, 412.75],
    )
    _assert_bbox_close(
        polygon_to_bbox(invert_rotation(rot90_cw_corners, 90, w, h, direction="cw")),
        orig_box,
    )
    _assert_bbox_close(
        invert_bbox(rot90_cw_box, rotation_deg=90, orig_w=w, orig_h=h, direction="cw"),
        orig_box,
    )

    # 90 deg counterclockwise (= 270 CW): (x', y') = (y, W - x) -> new frame (600, 1000)
    for rot_kwargs in [
        {"rotation_deg": 90, "direction": "ccw"},
        {"rotation_deg": 270, "direction": "cw"},
        {"rotation_deg": -90, "direction": "cw"},
        {"rotation_deg": 90, "clockwise": False},
    ]:
        rot90_ccw_corners = apply_rotation(corners, orig_w=w, orig_h=h, **rot_kwargs)
        rot90_ccw_box = polygon_to_bbox(rot90_ccw_corners)
        _assert_bbox_close(
            rot90_ccw_box,
            [41.5, 1000.0 - 412.75, 189.125, 1000.0 - 73.25],
        )
        _assert_bbox_close(
            invert_bbox(rot90_ccw_box, orig_w=w, orig_h=h, **rot_kwargs),
            orig_box,
        )

    # 180 deg: (x', y') = (W - x, H - y)
    rot180_corners = apply_rotation(corners, 180, w, h)
    rot180_box = polygon_to_bbox(rot180_corners)
    _assert_bbox_close(
        rot180_box,
        [1000.0 - 412.75, 600.0 - 189.125, 1000.0 - 73.25, 600.0 - 41.5],
    )
    _assert_bbox_close(
        invert_bbox(rot180_box, rotation_deg=180, orig_w=w, orig_h=h),
        orig_box,
    )


@pytest.mark.parametrize("dims", [(1000.0, 600.0), (750.0, 1334.0), (1920.0, 1080.0)])
@pytest.mark.parametrize(
    "deg, direction",
    [(0, "cw"), (90, "cw"), (90, "ccw"), (180, "cw"), (270, "cw")],
)
def test_rotation_four_corner_round_trip_non_square(dims, deg, direction):
    """Test 4-corner rotation round-trip across landscape and portrait dimensions."""
    w, h = dims
    orig_box = [w * 0.13, h * 0.09, w * 0.67, h * 0.48]
    corners = bbox_to_corners(orig_box)

    fwd_corners = apply_rotation(corners, deg, w, h, direction=direction)
    fwd_box = polygon_to_bbox(fwd_corners)

    # Verify rotated box stays inside rotated canvas [0, rot_w] x [0, rot_h]
    cw_deg = (deg if direction == "cw" else -deg) % 360
    rot_w, rot_h = (h, w) if cw_deg in (90, 270) else (w, h)
    validate_bbox(fwd_box, width=rot_w, height=rot_h)

    rec_corners = invert_rotation(fwd_corners, deg, w, h, direction=direction)
    _assert_polygon_close(rec_corners, corners)
    _assert_bbox_close(polygon_to_bbox(rec_corners), orig_box)
    _assert_bbox_close(
        invert_bbox(fwd_box, rotation_deg=deg, orig_w=w, orig_h=h, direction=direction),
        orig_box,
    )


# =============================================================================
# E. Combined Transformation (Crop + Resize + Rotation + Affine Matrix)
# =============================================================================


@pytest.mark.parametrize(
    "rot_deg, rot_dir, paddlex_ccw_angle",
    [
        (90, "cw", 180.0),
        (90, "ccw", 90.0),
        (180, "cw", 270.0),
        (0, "cw", 90.0),
    ],
)
def test_combined_crop_resize_rotation_and_paddlex_affine(rot_deg, rot_dir, paddlex_ccw_angle):
    """End-to-end Crop -> Scale -> Rotate -> PaddleX Affine round-trip within 1e-6."""
    # Original image: 1000 x 600 (e.g. right-edge strip crop starting at x=700, y=25)
    orig_w, orig_h = 1000.0, 600.0
    x_offset, y_offset = 700.0, 25.0
    crop_w = orig_w - x_offset  # 300.0
    crop_h = orig_h - y_offset  # 575.0
    scale_x, scale_y = 2.0, 1.75

    # Pre-rotation (scaled crop) dimensions
    scaled_w = crop_w * scale_x  # 600.0
    scaled_h = crop_h * scale_y  # 1006.25

    # Post-rotation dimensions (input to PaddleX affine rotation)
    cw_deg = (rot_deg if rot_dir == "cw" else -rot_deg) % 360
    post_rot_w, post_rot_h = (scaled_h, scaled_w) if cw_deg in (90, 270) else (scaled_w, scaled_h)

    affine_m = build_paddlex_boundary_rotation_matrix(post_rot_w, post_rot_h, paddlex_ccw_angle)

    orig_box = [734.125, 88.5, 942.625, 417.375]
    orig_corners = bbox_to_corners(orig_box)

    # Forward pipeline: Crop -> Scale -> Rotate -> Affine
    step1 = apply_crop_offset(orig_corners, x_offset=x_offset, y_offset=y_offset)
    step2 = apply_scale(step1, scale_x=scale_x, scale_y=scale_y)
    step3 = apply_rotation(step2, rot_deg, scaled_w, scaled_h, direction=rot_dir)
    step4_corners = apply_affine(step3, affine_m, allow_negative=True)
    step4_bbox = polygon_to_bbox(step4_corners, allow_negative=True)

    # Full polygon inversion
    rec_corners = invert_polygon(
        step4_corners,
        scale_x=scale_x,
        scale_y=scale_y,
        rotation_deg=rot_deg,
        orig_w=scaled_w,
        orig_h=scaled_h,
        x_offset=x_offset,
        y_offset=y_offset,
        affine_matrix=affine_m,
        direction=rot_dir,
    )
    _assert_polygon_close(rec_corners, orig_corners)
    _assert_bbox_close(polygon_to_bbox(rec_corners), orig_box)

    # Because all steps (including orthogonal PaddleX angle) preserve axis alignment,
    # invert_bbox directly from detected XYXY also recovers exact orig_box.
    rec_box = invert_bbox(
        step4_bbox,
        scale_x=scale_x,
        scale_y=scale_y,
        rotation_deg=rot_deg,
        orig_w=scaled_w,
        orig_h=scaled_h,
        x_offset=x_offset,
        y_offset=y_offset,
        affine_matrix=affine_m,
        direction=rot_dir,
    )
    _assert_bbox_close(rec_box, orig_box)


def test_arbitrary_invertible_affine_with_rotation_shear_and_shift():
    """General 2x3 affine matrix (non-orthogonal rotation + shear + scale + shift)."""
    orig_box = [120.5, 75.25, 480.75, 290.125]
    orig_corners = bbox_to_corners(orig_box)

    theta = math.radians(28.0)
    sx, sy = 1.35, 0.85
    shear = 0.22
    # Linear = R(theta) * [[sx, shear], [0, sy]]
    cos_t, sin_t = math.cos(theta), math.sin(theta)
    a = cos_t * sx
    b = cos_t * shear - sin_t * sy
    c = sin_t * sx
    d = sin_t * shear + cos_t * sy
    matrix = [[a, b, 145.5], [c, d, -32.75]]

    # Forward on 4 corners, then invert through full pipeline (with scale+crop+affine)
    x_off, y_off = 50.0, 20.0
    fwd1 = apply_crop_offset(orig_corners, x_off, y_off)
    fwd2 = apply_scale(fwd1, 1.5, 2.25)
    fwd3 = apply_affine(fwd2, matrix, allow_negative=True)

    rec_corners = invert_polygon(
        fwd3,
        scale_x=1.5,
        scale_y=2.25,
        x_offset=x_off,
        y_offset=y_off,
        affine_matrix=matrix,
    )
    _assert_polygon_close(rec_corners, orig_corners)
    _assert_bbox_close(polygon_to_bbox(rec_corners), orig_box)


def test_shifted_center_affine_matrix_differs_from_exact_rotation_and_inverts_precisely():
    """Verify invert_affine handles +1px center offset matrices without approximating."""
    # Matrix rotated 90 deg CCW around ((w-1)/2, (h-1)/2) vs (w/2, h/2) introduces a shift
    matrix_with_shift = [
        [0.0, 1.0, 1.0],
        [-1.0, 0.0, 999.0],
    ]
    orig_box = [80.0, 45.0, 310.0, 190.0]
    fwd_box = apply_affine(orig_box, matrix_with_shift, allow_negative=True)
    _assert_bbox_close(fwd_box, [46.0, 689.0, 191.0, 919.0])

    rec_box = invert_bbox(fwd_box, affine_matrix=matrix_with_shift)
    _assert_bbox_close(rec_box, orig_box)


# =============================================================================
# F. Geometry Validation
# =============================================================================


def test_validation_out_of_bounds_clamping_and_rejection():
    """Partially out-of-bounds boxes clamp cleanly; fully outside boxes fail."""
    # Partially out of bounds
    _assert_bbox_close(
        clamp_bbox([-20.0, 50.0, 1050.0, 580.0], 1000.0, 600.0),
        [0.0, 50.0, 1000.0, 580.0],
    )
    # Clamping integrated into invert_bbox
    _assert_bbox_close(
        invert_bbox([0.0, 0.0, 1100.0, 650.0], scale_x=1.0, clamp_to=(1000.0, 600.0)),
        [0.0, 0.0, 1000.0, 600.0],
    )

    # Completely out of bounds after clamping -> degenerate -> ValueError
    for outside in [
        [1050.0, 50.0, 1200.0, 200.0],
        [1000.0, 50.0, 1200.0, 200.0],
        [-100.0, -50.0, -10.0, -5.0],
        [-50.0, 10.0, 0.0, 50.0],
        [10.0, 600.0, 50.0, 700.0],
    ]:
        with pytest.raises(ValueError):
            clamp_bbox(outside, 1000.0, 600.0)

    # Strict bounds validation
    with pytest.raises(ValueError):
        validate_bbox([10.0, 10.0, 1001.0, 200.0], width=1000.0, height=600.0)
    with pytest.raises(ValueError):
        validate_bbox([10.0, 10.0, 200.0, 601.0], width=1000.0, height=600.0)


@pytest.mark.parametrize(
    "bad_box",
    [
        [10.0, 10.0, 10.0, 50.0],   # zero width
        [10.0, 20.0, 50.0, 20.0],   # zero height
        [60.0, 10.0, 20.0, 50.0],   # x_min > x_max
        [10.0, 80.0, 50.0, 20.0],   # y_min > y_max
        [10.0, 20.0, 30.0],         # wrong length (3)
        [10.0, 20.0, 30.0, 40.0, 50.0],  # wrong length (5)
    ],
)
def test_validation_degenerate_or_malformed_boxes(bad_box):
    """Degenerate and malformed boxes raise ValueError."""
    with pytest.raises(ValueError):
        validate_bbox(bad_box)
    with pytest.raises(ValueError):
        invert_bbox(bad_box)
    with pytest.raises(ValueError):
        clamp_bbox(bad_box, 1000.0, 600.0)
    with pytest.raises(ValueError):
        bbox_iou(bad_box, [10.0, 10.0, 50.0, 50.0])


@pytest.mark.parametrize("neg_box", [[-1.0, 10.0, 50.0, 60.0], [10.0, -5.0, 50.0, 60.0]])
def test_validation_negative_coordinates_and_offsets(neg_box):
    """Negative box coordinates and negative crop offsets are rejected by default."""
    with pytest.raises(ValueError):
        invert_bbox(neg_box)
    with pytest.raises(ValueError):
        invert_scale(neg_box, 2.0)
    with pytest.raises(ValueError):
        invert_crop_offset(neg_box, 10.0, 10.0)
    with pytest.raises(ValueError):
        invert_rotation(neg_box, 90, 1000.0, 600.0)
    with pytest.raises(ValueError):
        invert_affine(neg_box, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
    with pytest.raises(ValueError):
        bbox_iou(neg_box, [10.0, 10.0, 50.0, 60.0])

    # Negative crop offsets rejected
    with pytest.raises(ValueError):
        invert_crop_offset([10.0, 20.0, 50.0, 60.0], x_offset=-5.0, y_offset=0.0)
    with pytest.raises(ValueError):
        invert_bbox([10.0, 20.0, 50.0, 60.0], x_offset=-5.0, clamp_to=(1000.0, 600.0))


@pytest.mark.parametrize("bad_scale", [(0.0, 1.0), (-2.0, 1.0), (1.0, 0.0), (1.0, -0.5), (True, 1.0)])
def test_validation_invalid_scale_factors(bad_scale):
    """Zero, negative, or boolean scale factors raise ValueError."""
    with pytest.raises(ValueError):
        validate_scale(*bad_scale)
    with pytest.raises(ValueError):
        invert_scale([10.0, 20.0, 50.0, 60.0], *bad_scale)
    with pytest.raises(ValueError):
        invert_bbox([10.0, 20.0, 50.0, 60.0], scale_x=bad_scale[0], scale_y=bad_scale[1])


def test_validation_invalid_dimensions_rotations_and_singular_matrices():
    """Invalid dimensions, non-orthogonal angles, and singular affine matrices fail cleanly."""
    for bad_w, bad_h in [(0.0, 600.0), (-10.0, 600.0), (1000.0, 0.0), (1000.0, -5.0)]:
        with pytest.raises(ValueError):
            validate_dimensions(bad_w, bad_h)
        with pytest.raises(ValueError):
            invert_rotation([10.0, 20.0, 50.0, 60.0], 90, bad_w, bad_h)

    with pytest.raises(ValueError):
        invert_rotation([10.0, 20.0, 50.0, 60.0], 45, 1000.0, 600.0)
    with pytest.raises(ValueError):
        invert_bbox([10.0, 20.0, 50.0, 60.0], rotation_deg=90, orig_w=1000.0)  # missing orig_h

    for singular in [
        [[1.0, 2.0, 3.0], [2.0, 4.0, 6.0]],
        [[0.0, 0.0, 10.0], [0.0, 0.0, 20.0]],
        [[1.0, 0.0, 0.0]],  # wrong shape
    ]:
        with pytest.raises(ValueError):
            invert_affine_matrix(singular)
        with pytest.raises(ValueError):
            invert_affine([10.0, 20.0, 50.0, 60.0], singular)

    with pytest.raises(ValueError):
        validate_polygon([(0.0, 0.0), (10.0, 0.0)])  # < 3 vertices


@pytest.mark.parametrize("bad_num", [float("nan"), float("inf"), float("-inf")])
def test_validation_non_finite_numbers(bad_num):
    """NaN and +/-inf never silently propagate through any geometry API."""
    with pytest.raises(ValueError):
        invert_bbox([bad_num, 10.0, 50.0, 60.0])
    with pytest.raises(ValueError):
        invert_bbox([10.0, 10.0, 50.0, bad_num])
    with pytest.raises(ValueError):
        invert_polygon([(10.0, 10.0), (50.0, 10.0), (50.0, bad_num)])
    with pytest.raises(ValueError):
        invert_scale([10.0, 10.0, 50.0, 60.0], bad_num)
    with pytest.raises(ValueError):
        invert_crop_offset([10.0, 10.0, 50.0, 60.0], x_offset=bad_num)
    with pytest.raises(ValueError):
        invert_rotation([10.0, 10.0, 50.0, 60.0], 90, bad_num, 600.0)
    with pytest.raises(ValueError):
        invert_rotation([10.0, 10.0, 50.0, 60.0], bad_num, 1000.0, 600.0)
    with pytest.raises(ValueError):
        invert_affine([10.0, 10.0, 50.0, 60.0], [[1.0, 0.0, bad_num], [0.0, 1.0, 0.0]])
    with pytest.raises(ValueError):
        clamp_bbox([10.0, 10.0, 50.0, 60.0], bad_num, 600.0)
    with pytest.raises(ValueError):
        bbox_iou([10.0, 10.0, 50.0, bad_num], [10.0, 10.0, 50.0, 60.0])


# =============================================================================
# G. IoU
# =============================================================================


def test_bbox_iou_cases():
    """Verify identical, disjoint, partial-overlap, and boundary-touching IoU."""
    # Identical boxes = 1.0
    box = [10.5, 20.25, 110.5, 70.25]
    assert bbox_iou(box, box) == pytest.approx(1.0, abs=TOL)

    # Non-overlapping boxes = 0.0
    assert bbox_iou([0.0, 0.0, 10.0, 10.0], [20.0, 20.0, 30.0, 30.0]) == 0.0
    assert bbox_iou([0.0, 0.0, 10.0, 10.0], [15.0, 0.0, 25.0, 10.0]) == 0.0

    # Partial overlap: [0,0,10,10] (100) & [5,5,15,15] (100) -> inter=25, union=175 -> 1/7
    assert bbox_iou([0.0, 0.0, 10.0, 10.0], [5.0, 5.0, 15.0, 15.0]) == pytest.approx(
        25.0 / 175.0, abs=TOL
    )
    # Fractional partial overlap
    assert bbox_iou([10.0, 10.0, 50.0, 50.0], [20.0, 20.0, 30.0, 30.0]) == pytest.approx(
        100.0 / 1600.0, abs=TOL
    )

    # Boundary-touching boxes = 0.0 (exclusive right/bottom edge convention)
    assert bbox_iou([0.0, 0.0, 10.0, 10.0], [10.0, 0.0, 20.0, 10.0]) == 0.0
    assert bbox_iou([0.0, 0.0, 10.0, 10.0], [0.0, 10.0, 10.0, 20.0]) == 0.0
    assert bbox_iou([0.0, 0.0, 10.0, 10.0], [10.0, 10.0, 20.0, 20.0]) == 0.0


# =============================================================================
# Task 1 — Affine Matrix Conditioning & Numerical Stability
# =============================================================================


@pytest.mark.parametrize(
    "singular_matrix",
    [
        [[0.0, 0.0, 0.0], [0.0, 0.0, 0.0]],
        [[0.0, 0.0, 12.0], [0.0, 0.0, -4.0]],
        [[1.0, 2.0, 3.0], [2.0, 4.0, 6.0]],
        [[1.0, 1.0, 0.0], [1.0, 1.0 + 5e-16, 0.0]],  # rcond <= 1e-15
    ],
)
def test_affine_conditioning_singular_matrices(singular_matrix):
    """Singular / rank-deficient affine matrices raise ValueError."""
    with pytest.raises(ValueError, match="singular"):
        invert_affine_matrix(singular_matrix)
    with pytest.raises(ValueError, match="singular"):
        invert_affine([10.0, 20.0, 50.0, 60.0], singular_matrix)


@pytest.mark.parametrize(
    "ill_cond_matrix",
    [
        [[1e-8, 0.0, 0.0], [0.0, 1e8, 0.0]],      # det == 1, rcond == 2e-16
        [[1e-4, 0.0, 0.0], [0.0, 1e4, 0.0]],      # det == 1, rcond == 2e-8 < 1e-6
        [[1.0, 1.0, 0.0], [1.0, 1.0 + 1e-8, 0.0]],  # nearly parallel rows, rcond ~ 5e-9
    ],
)
def test_affine_conditioning_ill_conditioned_matrices(ill_cond_matrix):
    """Severely ill-conditioned affine matrices are rejected even when det == 1."""
    with pytest.raises(ValueError):
        invert_affine_matrix(ill_cond_matrix)
    with pytest.raises(ValueError):
        invert_affine([10.0, 20.0, 50.0, 60.0], ill_cond_matrix)


@pytest.mark.parametrize(
    "small_matrix, orig_box",
    [
        ([[1e-8, 0.0, 0.5], [0.0, 1e-8, 0.25]], [10.0, 20.0, 50.0, 60.0]),   # raw det = 1e-16, rcond = 1.0
        ([[1e-100, 0.0, 0.0], [0.0, 1e-100, 0.0]], [12.5, 8.25, 45.75, 91.5]),
        ([[0.0, 1e-9, 1.0], [-1e-9, 0.0, 2.0]], [10.0, 20.0, 50.0, 60.0]),  # rotated uniform tiny scale
    ],
)
def test_affine_conditioning_uniformly_small_well_conditioned(small_matrix, orig_box):
    """Uniformly small, well-conditioned matrices (tiny raw det) invert accurately."""
    inv_m = invert_affine_matrix(small_matrix)
    assert all(math.isfinite(v) for row in inv_m for v in row)

    corners = bbox_to_corners(orig_box)
    fwd = apply_affine(corners, small_matrix, allow_negative=True)
    rec = invert_affine(fwd, small_matrix, allow_negative=True)
    _assert_polygon_close(rec, corners)
    _assert_bbox_close(polygon_to_bbox(rec), orig_box)


@pytest.mark.parametrize(
    "large_matrix, orig_box",
    [
        ([[1e8, 0.0, 100.0], [0.0, 1e8, -200.0]], [10.0, 20.0, 50.0, 60.0]),
        ([[1e200, 0.0, 0.0], [0.0, 1e200, 0.0]], [12.5, 8.25, 45.75, 91.5]),
        ([[0.0, -1e9, 500.0], [1e9, 0.0, 100.0]], [10.0, 20.0, 50.0, 60.0]),
    ],
)
def test_affine_conditioning_large_well_conditioned(large_matrix, orig_box):
    """Uniformly large, well-conditioned matrices invert cleanly without overflow."""
    inv_m = invert_affine_matrix(large_matrix)
    assert all(math.isfinite(v) for row in inv_m for v in row)

    corners = bbox_to_corners(orig_box)
    fwd = apply_affine(corners, large_matrix, allow_negative=True)
    rec = invert_affine(fwd, large_matrix, allow_negative=True)
    _assert_polygon_close(rec, corners)
    _assert_bbox_close(polygon_to_bbox(rec), orig_box)


@pytest.mark.parametrize(
    "overflow_matrix",
    [
        [[1e-300, 0.0, 1e20], [0.0, 1e-300, 1e20]],   # inverse translation overflows float64
        [[1e-200, 0.0, 1e150], [0.0, 1e-200, 1e150]],
        [[1e-310, 0.0, 0.0], [0.0, 1e-310, 0.0]],     # subnormal inverse coefficients overflow
    ],
)
def test_affine_conditioning_non_finite_inverse_results(overflow_matrix):
    """Well-conditioned matrices whose inverse coefficients overflow are rejected."""
    with pytest.raises(ValueError):
        invert_affine_matrix(overflow_matrix)


# =============================================================================
# Task 2 — invert_bbox Clamping Behaviour
# =============================================================================


def test_invert_bbox_clamp_accepts_negative_incoming_coords():
    """invert_bbox with clamp_to accepts partial negative coords and clamps to [0, W]x[0, H]."""
    assert invert_bbox([-2.0, 10.0, 20.0, 30.0], clamp_to=(100.0, 100.0)) == [
        0.0,
        10.0,
        20.0,
        30.0,
    ]
    assert invert_bbox([-10.0, -5.0, 120.0, 95.0], scale_x=1.0, clamp_to=(100.0, 80.0)) == [
        0.0,
        0.0,
        100.0,
        80.0,
    ]
    # Scaled negative incoming box that clamps cleanly inside target bounds
    assert invert_bbox([-4.0, 20.0, 40.0, 100.0], scale_x=2.0, clamp_to=(100.0, 100.0)) == [
        0.0,
        10.0,
        20.0,
        50.0,
    ]


def test_invert_bbox_clamp_preserves_strict_validations():
    """Strict rejection holds without clamp_to, and degenerate/outside/NaN/neg-offset fail."""
    # Strict rejection without clamp_to
    with pytest.raises(ValueError):
        invert_bbox([-2.0, 10.0, 20.0, 30.0])

    # Degenerate boxes still rejected even with clamp_to
    for deg in [[20.0, 10.0, 20.0, 30.0], [30.0, 10.0, 20.0, 30.0], [-5.0, 30.0, 20.0, 10.0]]:
        with pytest.raises(ValueError):
            invert_bbox(deg, clamp_to=(100.0, 100.0))

    # Fully outside boxes rejected after clamping
    for outside in [
        [-25.0, 10.0, -2.0, 30.0],
        [105.0, 10.0, 140.0, 30.0],
        [-50.0, 10.0, 0.0, 30.0],
        [10.0, 100.0, 30.0, 120.0],
    ]:
        with pytest.raises(ValueError):
            invert_bbox(outside, clamp_to=(100.0, 100.0))

    # Non-finite coordinates still rejected with clamp_to
    for non_finite in [float("nan"), float("inf"), float("-inf")]:
        with pytest.raises(ValueError):
            invert_bbox([non_finite, 10.0, 20.0, 30.0], clamp_to=(100.0, 100.0))

    # Negative crop offsets still rejected unless allow_negative=True
    with pytest.raises(ValueError):
        invert_bbox([-2.0, 10.0, 20.0, 30.0], x_offset=-5.0, clamp_to=(100.0, 100.0))
    assert invert_bbox(
        [-2.0, 10.0, 20.0, 30.0],
        x_offset=-5.0,
        clamp_to=(100.0, 100.0),
        allow_negative=True,
    ) == [0.0, 10.0, 15.0, 30.0]


# =============================================================================
# Task 3 — Independent Verification of PaddleX Affine Matrix Construction
# =============================================================================


@pytest.mark.parametrize("w, h", [(1000, 600), (750, 1334), (6, 4)])
def test_paddlex_rotation_matrix_exact_values_and_dimensions(w, h):
    """Independently assert exact PaddleX 2x3 matrix, shift, and dst dims for 90/180/270."""
    # 0 deg: identity, same dimensions
    assert paddlex_rotated_dimensions(w, h, 0) == (w, h)
    m0 = build_paddlex_rotation_matrix(w, h, 0)
    for row_a, row_e in zip(m0, [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]):
        assert row_a == pytest.approx(row_e, abs=1e-11)

    # 90 deg CCW (warp_image.rotate_image(img, 90)):
    # new_w = h, new_h = w; shift = ((h - w)/2, (w - h)/2)
    # getRotationMatrix2D((w/2, h/2), 90, 1.0) = [[0, 1, (w-h)/2], [-1, 0, (w+h)/2]]
    # + shift -> [[0, 1, 0], [-1, 0, w]]
    assert paddlex_rotated_dimensions(w, h, 90) == (h, w)
    m90 = build_paddlex_rotation_matrix(w, h, 90)
    expected_90 = [[0.0, 1.0, 0.0], [-1.0, 0.0, float(w)]]
    for row_a, row_e in zip(m90, expected_90):
        assert row_a == pytest.approx(row_e, abs=1e-11)

    # 180 deg (warp_image.rotate_image(img, 180)):
    # new_w = w, new_h = h; shift = (0, 0) -> [[-1, 0, w], [0, -1, h]]
    assert paddlex_rotated_dimensions(w, h, 180) == (w, h)
    m180 = build_paddlex_rotation_matrix(w, h, 180)
    expected_180 = [[-1.0, 0.0, float(w)], [0.0, -1.0, float(h)]]
    for row_a, row_e in zip(m180, expected_180):
        assert row_a == pytest.approx(row_e, abs=1e-11)

    # 270 deg CCW (warp_image.rotate_image(img, 270)):
    # new_w = h, new_h = w; shift = ((h - w)/2, (w - h)/2)
    # getRotationMatrix2D((w/2, h/2), 270, 1.0) = [[0, -1, (w+h)/2], [1, 0, (h-w)/2]]
    # + shift -> [[0, -1, h], [1, 0, 0]]
    assert paddlex_rotated_dimensions(w, h, 270) == (h, w)
    m270 = build_paddlex_rotation_matrix(w, h, 270)
    expected_270 = [[0.0, -1.0, float(h)], [1.0, 0.0, 0.0]]
    for row_a, row_e in zip(m270, expected_270):
        assert row_a == pytest.approx(row_e, abs=1e-11)

    # Out-of-range angles rejected matching warp_image.py [0, 360)
    for invalid_angle in (-90.0, 360.0):
        with pytest.raises(ValueError):
            paddlex_rotated_dimensions(w, h, invalid_angle)
        with pytest.raises(ValueError):
            build_paddlex_rotation_matrix(w, h, invalid_angle)


def test_paddlex_rotation_matrix_observed_one_pixel_offset_vs_discrete_rotation():
    """Verify the +1px offset of PaddleX rotate_image vs discrete cv2.rotate indices."""
    # From the Phase 1B warp_image probe on 4x6 (H=4, W=6):
    # pixel src(r=0, c=5) -> cv2 90_CCW dst(r'=0, c'=0), but PaddleX dst(r'=1, c'=0).
    # In warpAffine, destination integer index (c', r') samples src = M^-1(c', r').
    w, h = 6, 4
    src_col, src_row = 5.0, 0.0

    # Independent hand-computed expected PaddleX matrices (not via builder):
    expected_cases = [
        # angle, mat, cv2_dst_idx, observed_1px_offset
        (90.0, [[0.0, 1.0, 0.0], [-1.0, 0.0, 6.0]], (0.0, 0.0), (0.0, 1.0)),
        (180.0, [[-1.0, 0.0, 6.0], [0.0, -1.0, 4.0]], (0.0, 3.0), (1.0, 1.0)),
        (270.0, [[0.0, -1.0, 4.0], [1.0, 0.0, 0.0]], (3.0, 5.0), (1.0, 0.0)),
    ]

    for angle, exp_mat, (cv2_c, cv2_r), (off_x, off_y) in expected_cases:
        built = build_paddlex_rotation_matrix(w, h, angle)
        for row_b, row_e in zip(built, exp_mat):
            assert row_b == pytest.approx(row_e, abs=1e-12)

        # Forward point under PaddleX (w/2, h/2) matrix matches cv2_idx + 1px offset
        px_c, px_r = apply_affine((src_col, src_row), built)
        assert (px_c - cv2_c, px_r - cv2_r) == pytest.approx((off_x, off_y), abs=TOL)

        # Inverting destination index via M^-1 recovers exact source pixel (5.0, 0.0)
        inv_c, inv_r = invert_affine((cv2_c + off_x, cv2_r + off_y), built)
        assert (inv_c, inv_r) == pytest.approx((src_col, src_row), abs=TOL)

        # Confirm discrete cv2.rotate formula around ((w-1)/2, (h-1)/2) has the 1px diff
        if angle == 90.0:
            # Border destination (0, 0) samples src=(6, 0), outside [0, W-1]=[0, 5] -> zero border
            oob_x, oob_y = invert_affine((0.0, 0.0), built)
            assert oob_x == pytest.approx(float(w), abs=TOL)
            assert oob_y == pytest.approx(0.0, abs=TOL)


# =============================================================================
# Coordinate Convention Verification (Pixel-Index vs Continuous Boundary)
# =============================================================================


def test_pixel_index_and_boundary_conversion_helpers():
    """Verify explicit conversion helpers between pixel-index and [0, W]x[0, H] frames."""
    # Single pixel (5, 0) on 6x4 image
    assert pixel_to_boundary_bbox(5, 0, width=6, height=4) == [5.0, 0.0, 6.0, 1.0]
    assert pixel_index_to_boundary((5, 0)) == (5.5, 0.5)
    assert boundary_to_pixel_index((5.5, 0.5)) == (5.0, 0.0)

    # Unit square [5, 0, 6, 1] maps to pixel-centered extent [4.5, -0.5, 5.5, 0.5] and back
    idx_extent = boundary_to_pixel_index([5.0, 0.0, 6.0, 1.0])
    assert idx_extent == pytest.approx([4.5, -0.5, 5.5, 0.5], abs=TOL)
    assert pixel_index_to_boundary(idx_extent, allow_negative=True) == pytest.approx(
        [5.0, 0.0, 6.0, 1.0], abs=TOL
    )

    # Validation rejects non-integer, boolean, out-of-bounds, and negative inputs
    for bad_c, bad_r in [(-1, 0), (0, -1), (5.5, 0), (True, 0), (0, False)]:
        with pytest.raises(ValueError):
            pixel_to_boundary_bbox(bad_c, bad_r)
    with pytest.raises(ValueError):
        pixel_to_boundary_bbox(6, 0, width=6, height=4)
    with pytest.raises(ValueError):
        pixel_index_to_boundary((-1.0, 0.0))
    with pytest.raises(ValueError):
        boundary_to_pixel_index((-0.1, 0.0))


def test_6x4_90_ccw_index_vs_boundary_box_and_raw_matrix_mismatch():
    """Verify raw PaddleX M on 6x4 @ 90 CCW acts on indices, not boundary boxes."""
    w, h = 6, 4
    m_idx = build_paddlex_rotation_matrix(w, h, 90)
    m_bnd = build_paddlex_boundary_rotation_matrix(w, h, 90)

    for row_a, row_e in zip(m_idx, [[0.0, 1.0, 0.0], [-1.0, 0.0, 6.0]]):
        assert row_a == pytest.approx(row_e, abs=1e-12)
    for row_a, row_e in zip(m_bnd, [[0.0, 1.0, 0.0], [-1.0, 0.0, 7.0]]):
        assert row_a == pytest.approx(row_e, abs=1e-12)

    # 1. Pixel index (5, 0) under raw PaddleX M_idx -> index (0, 1)
    rot_idx = apply_affine((5.0, 0.0), m_idx)
    assert rot_idx == pytest.approx((0.0, 1.0), abs=TOL)
    assert pixel_index_to_boundary(rot_idx) == pytest.approx((0.5, 1.5), abs=TOL)

    # 2. Same pixel as continuous boundary box [5, 0, 6, 1]:
    pix_box = pixel_to_boundary_bbox(5, 0, width=w, height=h)
    assert pix_box == [5.0, 0.0, 6.0, 1.0]

    # Applying raw pixel-index matrix directly to [5, 0, 6, 1] gives [0, 0, 1, 1] — OFF by -1 in y!
    wrong_raw_box = apply_affine(pix_box, m_idx)
    _assert_bbox_close(wrong_raw_box, [0.0, 0.0, 1.0, 1.0])

    # Boundary-conjugated matrix M_bnd yields exact destination pixel (0, 1) -> [0, 1, 1, 2]
    rot_bnd_box = apply_affine(pix_box, m_bnd)
    _assert_bbox_close(rot_bnd_box, [0.0, 1.0, 1.0, 2.0])

    # Explicit index-space conjugation produces the identical result
    via_helpers = pixel_index_to_boundary(
        apply_affine(boundary_to_pixel_index(pix_box), m_idx, allow_negative=True),
        allow_negative=True,
    )
    _assert_bbox_close(via_helpers, [0.0, 1.0, 1.0, 2.0])

    # Round-trip back to original 6x4 frame recovers [5, 0, 6, 1]
    _assert_bbox_close(invert_bbox(rot_bnd_box, affine_matrix=m_bnd), [5.0, 0.0, 6.0, 1.0])
    roundtrip_via_helpers = pixel_index_to_boundary(
        invert_affine(boundary_to_pixel_index(rot_bnd_box), m_idx, allow_negative=True),
        allow_negative=True,
    )
    _assert_bbox_close(roundtrip_via_helpers, [5.0, 0.0, 6.0, 1.0])


def test_boundary_space_rotations_90cw_90ccw_180_and_paddlex_1px_offsets():
    """Verify explicit boundary matrices, 1px PaddleX offsets, and round-trips."""
    w, h = 6, 4

    # Check exact conjugated boundary matrices against analytical values and continuous rotations
    cases = [
        # paddlex_ccw, expected M_bnd, cont_dir, cont_deg, offset (dx, dy), src_idx, dst_idx, src_box, dst_box
        (
            90.0,
            [[0.0, 1.0, 0.0], [-1.0, 0.0, 7.0]],
            "ccw",
            90,
            (0.0, 1.0),
            (1, 1),
            (1.0, 5.0),
            [1.0, 1.0, 2.0, 2.0],
            [1.0, 5.0, 2.0, 6.0],
        ),
        (
            180.0,
            [[-1.0, 0.0, 7.0], [0.0, -1.0, 5.0]],
            "cw",
            180,
            (1.0, 1.0),
            (5, 3),
            (1.0, 1.0),
            [5.0, 3.0, 6.0, 4.0],
            [1.0, 1.0, 2.0, 2.0],
        ),
        (
            270.0,  # 90 deg clockwise
            [[0.0, -1.0, 5.0], [1.0, 0.0, 0.0]],
            "cw",
            90,
            (1.0, 0.0),
            (0, 3),
            (1.0, 0.0),
            [0.0, 3.0, 1.0, 4.0],
            [1.0, 0.0, 2.0, 1.0],
        ),
    ]

    for angle, exp_bnd_mat, cont_dir, cont_deg, (dx, dy), (sc, sr), exp_dst_idx, exp_src_box, exp_dst_box in cases:
        m_idx = build_paddlex_rotation_matrix(w, h, angle)
        m_bnd = build_paddlex_boundary_rotation_matrix(w, h, angle)

        # Verify affine_index_to_boundary_matrix matches build_paddlex_boundary_rotation_matrix
        assert affine_index_to_boundary_matrix(m_idx) == m_bnd
        for row_a, row_e in zip(m_bnd, exp_bnd_mat):
            assert row_a == pytest.approx(row_e, abs=1e-12)

        # 1. Pixel-index transformation
        assert apply_affine((float(sc), float(sr)), m_idx) == pytest.approx(exp_dst_idx, abs=TOL)

        # 2. Unit-square boundary transformation
        src_box = pixel_to_boundary_bbox(sc, sr, width=w, height=h)
        assert src_box == exp_src_box
        dst_box = apply_affine(src_box, m_bnd)
        _assert_bbox_close(dst_box, exp_dst_box)

        # 3. Observed +1px offset relative to centered continuous rotation (cv2.rotate frame)
        cont_box = apply_rotation(src_box, cont_deg, w, h, direction=cont_dir)
        _assert_bbox_close(
            dst_box,
            [cont_box[0] + dx, cont_box[1] + dy, cont_box[2] + dx, cont_box[3] + dy],
        )

        # 4. Inverse recovers original boundary box and pixel index within 1e-6
        _assert_bbox_close(invert_bbox(dst_box, affine_matrix=m_bnd), exp_src_box)
        assert invert_affine(exp_dst_idx, m_idx) == pytest.approx((float(sc), float(sr)), abs=TOL)


def test_image_edge_boundary_cases_under_paddlex_rotation():
    """Verify edge pixels that stay flush vs overflow [0, W']x[0, H'] under +1px shift."""
    w, h = 6, 4

    # 90 deg CCW -> dst (4, 6)
    m_bnd_90 = build_paddlex_boundary_rotation_matrix(w, h, 90.0)
    # Flush edge survivors: (5, 3)->[3, 1, 4, 2] (x'=4), (1, 0)->[0, 5, 1, 6] (x'=0, y'=6)
    assert clamp_bbox(apply_affine([5.0, 3.0, 6.0, 4.0], m_bnd_90), 4, 6) == pytest.approx(
        [3.0, 1.0, 4.0, 2.0], abs=TOL
    )
    assert clamp_bbox(apply_affine([1.0, 0.0, 2.0, 1.0], m_bnd_90), 4, 6) == pytest.approx(
        [0.0, 5.0, 1.0, 6.0], abs=TOL
    )
    # Top-left (0, 0) & bottom-left (0, 3) get shifted past y'=6 and dropped by warpAffine
    for dropped_edge in ([0.0, 0.0, 1.0, 1.0], [0.0, 3.0, 1.0, 4.0]):
        shifted_oob = apply_affine(dropped_edge, m_bnd_90, allow_negative=True)
        with pytest.raises(ValueError):
            clamp_bbox(shifted_oob, 4, 6)

    # 90 deg CW (270 deg CCW) -> dst (4, 6)
    m_bnd_270 = build_paddlex_boundary_rotation_matrix(w, h, 270.0)
    assert clamp_bbox(apply_affine([5.0, 3.0, 6.0, 4.0], m_bnd_270), 4, 6) == pytest.approx(
        [1.0, 5.0, 2.0, 6.0], abs=TOL
    )
    # Top row (0, 0) & (5, 0) get shifted past x'=4 and dropped
    for dropped_edge in ([0.0, 0.0, 1.0, 1.0], [5.0, 0.0, 6.0, 1.0]):
        shifted_oob = apply_affine(dropped_edge, m_bnd_270, allow_negative=True)
        with pytest.raises(ValueError):
            clamp_bbox(shifted_oob, 4, 6)

    # 180 deg -> dst (6, 4)
    m_bnd_180 = build_paddlex_boundary_rotation_matrix(w, h, 180.0)
    assert clamp_bbox(apply_affine([1.0, 1.0, 2.0, 2.0], m_bnd_180), 6, 4) == pytest.approx(
        [5.0, 3.0, 6.0, 4.0], abs=TOL
    )
    # Row 0 & Col 0 edges shifted past H'=4 / W'=6 and dropped
    for dropped_edge in ([5.0, 0.0, 6.0, 1.0], [0.0, 3.0, 1.0, 4.0], [0.0, 0.0, 1.0, 1.0]):
        shifted_oob = apply_affine(dropped_edge, m_bnd_180, allow_negative=True)
        with pytest.raises(ValueError):
            clamp_bbox(shifted_oob, 6, 4)


def test_observed_rotated_ocr_box_maps_back_to_original_frame():
    """Verify inverse mapping of a measured rotated OCR detection into the base frame.

    On a measured PP-OCRv6 run (800x300 upright box [79, 107, 654, 146] rotated
    90 deg CW to 300x800 then restored via DocOri 90 deg CCW), PaddleX shifted
    the bitmap +1 px vertically to y=[108, 147] and produced [79, 108, 655, 147].
    Inverting the PaddleX boundary affine removes the +1 px vertical shift
    (restoring y=[107, 146]), while the observed detector x_max retains its 1 px
    discrepancy (655 vs 654 in the upright run) after mapping back.
    """
    upright_box = [79.0, 107.0, 654.0, 146.0]
    pp_box = [79.0, 108.0, 655.0, 147.0]
    m_bnd = build_paddlex_boundary_rotation_matrix(300, 800, 90.0)

    # Step 1: invert DocOri affine in boundary space -> rot_in (300x800)
    rot_in_box = invert_bbox(pp_box, affine_matrix=m_bnd, clamp_to=(300.0, 800.0))
    _assert_bbox_close(rot_in_box, [154.0, 79.0, 193.0, 655.0])

    # Step 2: invert 90 deg CW upload rotation -> base frame (800x300)
    base_box = invert_bbox(rot_in_box, rotation_deg=90, orig_w=800, orig_h=300, direction="cw")
    _assert_bbox_close(base_box, [79.0, 107.0, 655.0, 146.0])
    assert base_box[1] == pytest.approx(upright_box[1], abs=TOL)
    assert base_box[3] == pytest.approx(upright_box[3], abs=TOL)
    assert base_box[2] - upright_box[2] == pytest.approx(1.0, abs=TOL)


def test_synthetic_rotated_ocr_exact_round_trip():
    """Verify exact forward + inverse round-trip for 90 CW + DocOri 90 CCW."""
    orig_w, orig_h = 800.0, 300.0
    original_box = [79.0, 107.0, 654.0, 146.0]

    # 1. Original 800x300 rotated 90 deg clockwise -> 300x800
    rot_in_box = apply_rotation(original_box, 90, orig_w, orig_h, direction="cw")
    _assert_bbox_close(rot_in_box, [154.0, 79.0, 193.0, 654.0])

    # 2. PaddleX DocOri 90 deg counterclockwise on 300x800 -> shifted +1 px in y
    m_bnd = build_paddlex_boundary_rotation_matrix(300.0, 800.0, 90.0)
    pp_box = apply_affine(rot_in_box, m_bnd)
    _assert_bbox_close(pp_box, [79.0, 108.0, 654.0, 147.0])

    # 3. Invert PaddleX boundary-space affine
    recovered_rot_in = invert_bbox(pp_box, affine_matrix=m_bnd, clamp_to=(300.0, 800.0))
    _assert_bbox_close(recovered_rot_in, rot_in_box)

    # 4. Invert original 90 deg CW upload rotation
    recovered_original = invert_bbox(
        recovered_rot_in, rotation_deg=90, orig_w=orig_w, orig_h=orig_h, direction="cw"
    )
    _assert_bbox_close(recovered_original, original_box)


def test_clamp_bbox_tiny_positive_spans_and_clipping_collapse():
    """Tiny strictly-positive boxes remain valid, while collapsed/OOB boxes fail."""
    tiny_w_box = [1.0, 1.0, 1.0 + 5e-13, 2.0]
    tiny_h_box = [1.0, 1.0, 2.0, 1.0 + 5e-13]
    edge_tiny_w = [0.0, 1.0, 5e-13, 2.0]
    edge_tiny_h = [1.0, 0.0, 2.0, 5e-13]

    # 1 & 2. Tiny positive-width and positive-height boxes pass both validate & clamp
    for valid_tiny in (tiny_w_box, tiny_h_box, edge_tiny_w, edge_tiny_h):
        validate_bbox(valid_tiny)
        assert clamp_bbox(valid_tiny, 100.0, 100.0) == pytest.approx(valid_tiny, abs=0.0)

    # 3. Wholly outside boxes rejected
    for wholly_outside in (
        [-20.0, 10.0, -2.0, 50.0],
        [110.0, 10.0, 130.0, 50.0],
        [10.0, -20.0, 50.0, -1.0],
        [10.0, 105.0, 50.0, 120.0],
    ):
        with pytest.raises(ValueError):
            clamp_bbox(wholly_outside, 100.0, 100.0)

    # 4. Collapse to zero width after clipping rejected
    for zero_w_clipped in ([-10.0, 1.0, 0.0, 2.0], [100.0, 1.0, 120.0, 2.0]):
        with pytest.raises(ValueError):
            clamp_bbox(zero_w_clipped, 100.0, 100.0)

    # 5. Collapse to zero height after clipping rejected
    for zero_h_clipped in ([1.0, -10.0, 2.0, 0.0], [1.0, 100.0, 2.0, 120.0]):
        with pytest.raises(ValueError):
            clamp_bbox(zero_h_clipped, 100.0, 100.0)

    # 6. Sub-epsilon trig drift crossing an edge from outside rejected
    with pytest.raises(ValueError):
        clamp_bbox([1.0, 4.0 - 7.35e-16, 2.0, 5.0], 6.0, 4.0)
    with pytest.raises(ValueError):
        clamp_bbox([-1.0, 1.0, 7.35e-16, 2.0], 100.0, 100.0)

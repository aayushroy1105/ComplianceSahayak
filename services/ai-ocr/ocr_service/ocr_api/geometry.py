"""Pure coordinate geometry transformations and validation for OCR bounding boxes.

Canonical conventions:
- Coordinates use continuous pixel boundaries; an image of size (W, H)
  occupies [0, W] x [0, H].
- A discrete pixel at zero-based index (col, row) occupies the continuous unit
  square [col, col + 1] x [row, row + 1] centered at (col + 0.5, row + 0.5).
- Bounding boxes use XYXY format: [x_min, y_min, x_max, y_max], with
  right (x_max) and bottom (y_max) boundaries exclusive so that
  width = x_max - x_min > 0 and height = y_max - y_min > 0.
- Box transformations convert a rectangle to all four corners
  [(x_min, y_min), (x_max, y_min), (x_max, y_max), (x_min, y_max)],
  transform every corner, and recompute the enclosing axis-aligned
  bounding box [min(xs), min(ys), max(xs), max(ys)].
- OpenCV/PaddleX pixel-index affine matrices (such as cv2.warpAffine /
  build_paddlex_rotation_matrix) operate in pixel-index space (c, r), NOT
  directly in continuous boundary space. Never apply a raw pixel-index affine
  matrix directly to boundary boxes; convert explicitly via
  boundary_to_pixel_index()/pixel_index_to_boundary() or conjugate the matrix
  with affine_index_to_boundary_matrix() / build_paddlex_boundary_rotation_matrix().
"""

from __future__ import annotations

import math
import numbers
from typing import Any, List, Optional, Sequence, Tuple, Union, overload

Point2D = Tuple[float, float]
BBoxXYXY = List[float]
Polygon2D = List[Point2D]
AffineMatrix2x3 = List[List[float]]

# Scale-invariant Frobenius reciprocal condition number thresholds for 2x2
# affine linear submatrices: rcond = 2 * |det(A_hat)| / ||A_hat||_F^2 in [0, 1].
# - <= 1e-15: indistinguishable from singular / rank-deficient at float64 precision.
# - <  1e-6 : severely ill-conditioned (spectral condition number ~ >= 2e6).
_SINGULAR_RCOND_EPS = 1e-15
_MIN_RCOND = 1e-6
_ANGLE_EPS = 1e-9
_NEG_ZERO_SNAP_EPS = 1e-12
# Relative tolerance (~18 * float64 ulp) for snapping sub-epsilon trig drift when
# a box overflows across an image boundary [0, bound] without penalizing small
# strictly-interior positive spans.
_BOUNDARY_CLIP_SNAP_REL_EPS = 4e-15


def _is_scalar_number(value: Any) -> bool:
    return isinstance(value, numbers.Real) and not isinstance(value, bool)


def _to_finite_float(value: Any, name: str = "value") -> float:
    if not _is_scalar_number(value):
        raise ValueError(f"{name} must be a finite real number, got {value!r}")
    val = float(value)
    if not math.isfinite(val):
        raise ValueError(f"{name} must be finite, got {value!r}")
    return val


def _to_sequence(obj: Any, name: str = "coords") -> list[Any]:
    if isinstance(obj, (str, bytes, bytearray, dict)) or _is_scalar_number(obj) or obj is None:
        raise ValueError(f"{name} must be a coordinate sequence, got {type(obj).__name__}")
    if hasattr(obj, "tolist") and callable(obj.tolist):
        obj = obj.tolist()
    if not isinstance(obj, Sequence) or isinstance(obj, (str, bytes, bytearray)):
        raise ValueError(f"{name} must be a sequence, got {type(obj).__name__}")
    return list(obj)


def _snap_near_zero(value: float) -> float:
    return 0.0 if -_NEG_ZERO_SNAP_EPS <= value < 0.0 else value


def validate_dimensions(width: Any, height: Any) -> Tuple[float, float]:
    """Validate that image width and height are finite and strictly positive."""
    w = _to_finite_float(width, "width")
    h = _to_finite_float(height, "height")
    if w <= 0.0 or h <= 0.0:
        raise ValueError(f"Image dimensions must be > 0, got ({w}, {h})")
    return w, h


def validate_scale(scale_x: Any, scale_y: Any = None) -> Tuple[float, float]:
    """Validate that scale factors are finite and strictly positive."""
    sx = _to_finite_float(scale_x, "scale_x")
    sy = sx if scale_y is None else _to_finite_float(scale_y, "scale_y")
    if sx <= 0.0 or sy <= 0.0:
        raise ValueError(f"Scale factors must be > 0, got ({sx}, {sy})")
    return sx, sy


def validate_point(point: Any, *, allow_negative: bool = False) -> Point2D:
    """Validate a 2D point (x, y) has finite coordinates."""
    seq = _to_sequence(point, "point")
    if len(seq) != 2:
        raise ValueError(f"Point must have length 2, got length {len(seq)}: {point!r}")
    x = _to_finite_float(seq[0], "x")
    y = _to_finite_float(seq[1], "y")
    if not allow_negative and (x < 0.0 or y < 0.0):
        raise ValueError(f"Point coordinates must be >= 0, got ({x}, {y})")
    return (x, y)


def validate_polygon(
    polygon: Any,
    *,
    min_vertices: int = 3,
    allow_negative: bool = False,
) -> Polygon2D:
    """Validate a polygon as a sequence of >= min_vertices finite 2D points."""
    if min_vertices < 1:
        raise ValueError(f"min_vertices must be >= 1, got {min_vertices}")
    seq = _to_sequence(polygon, "polygon")
    if len(seq) < min_vertices:
        raise ValueError(
            f"Polygon must have at least {min_vertices} vertices, got {len(seq)}"
        )
    return [validate_point(pt, allow_negative=allow_negative) for pt in seq]


def validate_bbox(
    bbox: Any,
    *,
    width: Any = None,
    height: Any = None,
    allow_negative: bool = False,
) -> Tuple[float, float, float, float]:
    """Validate an XYXY bounding box [x_min, y_min, x_max, y_max]."""
    seq = _to_sequence(bbox, "bbox")
    if len(seq) != 4:
        raise ValueError(f"Bounding box must have 4 elements [x_min, y_min, x_max, y_max], got {len(seq)}")
    x_min = _to_finite_float(seq[0], "x_min")
    y_min = _to_finite_float(seq[1], "y_min")
    x_max = _to_finite_float(seq[2], "x_max")
    y_max = _to_finite_float(seq[3], "y_max")

    if x_min >= x_max or y_min >= y_max:
        raise ValueError(
            f"Degenerate or inverted bounding box [{x_min}, {y_min}, {x_max}, {y_max}]"
        )
    if not allow_negative and (x_min < 0.0 or y_min < 0.0):
        raise ValueError(
            f"Bounding box coordinates must be >= 0, got [{x_min}, {y_min}, {x_max}, {y_max}]"
        )

    if width is not None or height is not None:
        w = _to_finite_float(width, "width") if width is not None else None
        h = _to_finite_float(height, "height") if height is not None else None
        if w is not None and w <= 0.0:
            raise ValueError(f"Image width must be > 0, got {w}")
        if h is not None and h <= 0.0:
            raise ValueError(f"Image height must be > 0, got {h}")
        if x_min < 0.0 or y_min < 0.0:
            raise ValueError(
                f"Bounding box out of bounds (< 0): [{x_min}, {y_min}, {x_max}, {y_max}]"
            )
        if w is not None and x_max > w:
            raise ValueError(
                f"Bounding box x_max={x_max} exceeds image width={w}"
            )
        if h is not None and y_max > h:
            raise ValueError(
                f"Bounding box y_max={y_max} exceeds image height={h}"
            )

    return (x_min, y_min, x_max, y_max)


def bbox_to_corners(bbox: Any, *, allow_negative: bool = False) -> Polygon2D:
    """Convert an XYXY bounding box to its four corners in clockwise order."""
    x_min, y_min, x_max, y_max = validate_bbox(bbox, allow_negative=allow_negative)
    return [
        (x_min, y_min),
        (x_max, y_min),
        (x_max, y_max),
        (x_min, y_max),
    ]


def polygon_to_bbox(polygon: Any, *, allow_negative: bool = False) -> BBoxXYXY:
    """Compute the enclosing XYXY bounding box from a polygon."""
    pts = validate_polygon(polygon, min_vertices=3, allow_negative=allow_negative)
    xs = [pt[0] for pt in pts]
    ys = [pt[1] for pt in pts]
    bbox = [min(xs), min(ys), max(xs), max(ys)]
    validate_bbox(bbox, allow_negative=allow_negative)
    return bbox


def _parse_rotation_cw_deg(
    rotation_deg: Any,
    *,
    direction: str = "cw",
    clockwise: Optional[bool] = None,
) -> int:
    deg = _to_finite_float(rotation_deg, "rotation_deg")
    if clockwise is not None:
        if not isinstance(clockwise, bool):
            raise ValueError(f"clockwise must be a bool or None, got {clockwise!r}")
        is_cw = clockwise
    else:
        if not isinstance(direction, str):
            raise ValueError(f"direction must be 'cw' or 'ccw', got {direction!r}")
        norm_dir = direction.strip().lower()
        if norm_dir not in ("cw", "ccw"):
            raise ValueError(f"direction must be 'cw' or 'ccw', got {direction!r}")
        is_cw = norm_dir == "cw"

    quarter_turns = round(deg / 90.0)
    if abs(deg - quarter_turns * 90.0) > _ANGLE_EPS:
        raise ValueError(
            f"Only orthogonal rotations (multiples of 90 degrees) are supported, got {rotation_deg!r}"
        )
    cw_turns = quarter_turns if is_cw else -quarter_turns
    return (int(cw_turns) * 90) % 360


def _validate_offset(
    x_offset: Any,
    y_offset: Any,
    *,
    allow_negative: bool = False,
) -> Tuple[float, float]:
    xo = _to_finite_float(x_offset, "x_offset")
    yo = _to_finite_float(y_offset, "y_offset")
    if not allow_negative and (xo < 0.0 or yo < 0.0):
        raise ValueError(f"Crop offsets must be >= 0, got ({xo}, {yo})")
    return xo, yo


def _dispatch_point_transform(
    coords: Any,
    point_fn,
    *,
    allow_negative_input: bool = False,
    allow_negative_output: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    seq = _to_sequence(coords, "coords")
    if len(seq) == 2 and _is_scalar_number(seq[0]) and _is_scalar_number(seq[1]):
        x, y = validate_point(seq, allow_negative=allow_negative_input)
        nx, ny = point_fn(x, y)
        return validate_point((nx, ny), allow_negative=allow_negative_output)

    if len(seq) == 4 and all(_is_scalar_number(v) for v in seq):
        corners = bbox_to_corners(seq, allow_negative=allow_negative_input)
        transformed = [point_fn(x, y) for x, y in corners]
        return polygon_to_bbox(transformed, allow_negative=allow_negative_output)

    # Otherwise interpret as a polygon (sequence of 2D points).
    pts = validate_polygon(seq, min_vertices=3, allow_negative=allow_negative_input)
    transformed_pts = [point_fn(x, y) for x, y in pts]
    return validate_polygon(transformed_pts, min_vertices=3, allow_negative=allow_negative_output)


@overload
def apply_scale(
    coords: Tuple[float, float],
    scale_x: float,
    scale_y: Optional[float] = None,
    *,
    allow_negative: bool = False,
) -> Point2D: ...


@overload
def apply_scale(
    coords: BBoxXYXY,
    scale_x: float,
    scale_y: Optional[float] = None,
    *,
    allow_negative: bool = False,
) -> BBoxXYXY: ...


@overload
def apply_scale(
    coords: Polygon2D,
    scale_x: float,
    scale_y: Optional[float] = None,
    *,
    allow_negative: bool = False,
) -> Polygon2D: ...


def apply_scale(
    coords: Any,
    scale_x: Any,
    scale_y: Any = None,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Scale coordinates forward by (scale_x, scale_y)."""
    sx, sy = validate_scale(scale_x, scale_y)
    return _dispatch_point_transform(
        coords,
        lambda x, y: (x * sx, y * sy),
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def invert_scale(
    coords: Any,
    scale_x: Any,
    scale_y: Any = None,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Invert scaling from scaled coordinates back to pre-scale coordinates."""
    sx, sy = validate_scale(scale_x, scale_y)
    return _dispatch_point_transform(
        coords,
        lambda x, y: (x / sx, y / sy),
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def apply_crop_offset(
    coords: Any,
    x_offset: Any = 0.0,
    y_offset: Any = 0.0,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Shift coordinates forward into a cropped sub-frame starting at (x_offset, y_offset)."""
    xo, yo = _validate_offset(x_offset, y_offset, allow_negative=allow_negative)
    return _dispatch_point_transform(
        coords,
        lambda x, y: (x - xo, y - yo),
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def invert_crop_offset(
    coords: Any,
    x_offset: Any = 0.0,
    y_offset: Any = 0.0,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Shift coordinates from a cropped sub-frame back to the parent frame."""
    xo, yo = _validate_offset(x_offset, y_offset, allow_negative=allow_negative)
    return _dispatch_point_transform(
        coords,
        lambda x, y: (x + xo, y + yo),
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def apply_rotation(
    coords: Any,
    rotation_deg: Any,
    orig_w: Any,
    orig_h: Any,
    *,
    direction: str = "cw",
    clockwise: Optional[bool] = None,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Apply an orthogonal rotation to coordinates originally on [0, orig_w] x [0, orig_h]."""
    w, h = validate_dimensions(orig_w, orig_h)
    cw_deg = _parse_rotation_cw_deg(rotation_deg, direction=direction, clockwise=clockwise)

    def _rot_pt(x: float, y: float) -> Point2D:
        if cw_deg == 0:
            return (x, y)
        if cw_deg == 90:
            return (h - y, x)
        if cw_deg == 180:
            return (w - x, h - y)
        return (y, w - x)  # 270° CW == 90° CCW

    return _dispatch_point_transform(
        coords,
        _rot_pt,
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def invert_rotation(
    coords: Any,
    rotation_deg: Any,
    orig_w: Any,
    orig_h: Any,
    *,
    direction: str = "cw",
    clockwise: Optional[bool] = None,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Invert an orthogonal rotation back into the pre-rotation frame [0, orig_w] x [0, orig_h]."""
    w, h = validate_dimensions(orig_w, orig_h)
    cw_deg = _parse_rotation_cw_deg(rotation_deg, direction=direction, clockwise=clockwise)

    def _inv_rot_pt(x: float, y: float) -> Point2D:
        if cw_deg == 0:
            return (x, y)
        if cw_deg == 90:
            return (y, h - x)
        if cw_deg == 180:
            return (w - x, h - y)
        return (w - y, x)  # inverse of 270° CW == 90° CCW

    return _dispatch_point_transform(
        coords,
        _inv_rot_pt,
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def validate_affine_matrix(matrix: Any) -> AffineMatrix2x3:
    """Validate a 2x3 affine transformation matrix with finite numeric entries."""
    rows = _to_sequence(matrix, "matrix")
    if len(rows) != 2:
        raise ValueError(f"Affine matrix must have 2 rows, got {len(rows)}")
    parsed: AffineMatrix2x3 = []
    for r_idx, row in enumerate(rows):
        row_seq = _to_sequence(row, f"matrix[{r_idx}]")
        if len(row_seq) != 3:
            raise ValueError(
                f"Affine matrix row {r_idx} must have 3 columns, got {len(row_seq)}"
            )
        parsed.append(
            [_to_finite_float(val, f"matrix[{r_idx}][{c_idx}]") for c_idx, val in enumerate(row_seq)]
        )
    return parsed


def invert_affine_matrix(matrix: Any) -> AffineMatrix2x3:
    """Compute the exact analytical inverse of a well-conditioned 2x3 affine matrix.

    Numerical policy:
    Uses a scale-normalized Frobenius reciprocal condition estimate on the
    2x2 linear submatrix A = [[a, b], [c, d]]:
        A_hat = A / s_max, where s_max = max(|a|, |b|, |c|, |d|)
        rcond = 2 * |det(A_hat)| / ||A_hat||_F^2 in [0, 1].
    Normalizing by s_max keeps rcond invariant under uniform scaling and avoids
    premature determinant underflow/overflow for uniformly tiny or huge matrices.
    Rejects rcond <= 1e-15 as singular and rcond < 1e-6 (kappa_2 >= ~2e6) as
    ill-conditioned, then verifies all inverse coefficients are finite.
    """
    (a, b, tx), (c, d, ty) = validate_affine_matrix(matrix)
    s_max = max(abs(a), abs(b), abs(c), abs(d))
    if s_max == 0.0:
        raise ValueError("Affine matrix is singular (zero linear submatrix)")

    ha, hb, hc, hd = a / s_max, b / s_max, c / s_max, d / s_max
    hat_det = ha * hd - hb * hc
    frob_sq = ha * ha + hb * hb + hc * hc + hd * hd
    if not math.isfinite(hat_det) or not math.isfinite(frob_sq) or frob_sq == 0.0:
        raise ValueError("Affine matrix conditioning check produced non-finite values")

    rcond = (2.0 * abs(hat_det)) / frob_sq
    if abs(hat_det) == 0.0 or rcond <= _SINGULAR_RCOND_EPS:
        raise ValueError(
            f"Affine matrix is singular or rank-deficient (rcond={rcond:.3e})"
        )
    if rcond < _MIN_RCOND:
        raise ValueError(
            f"Affine matrix is ill-conditioned (rcond={rcond:.3e} < {_MIN_RCOND:.1e})"
        )

    inv_hat_det = 1.0 / hat_det
    ia = (hd * inv_hat_det) / s_max
    ib = (-hb * inv_hat_det) / s_max
    ic = (-hc * inv_hat_det) / s_max
    id_ = (ha * inv_hat_det) / s_max
    itx = -(ia * tx + ib * ty)
    ity = -(ic * tx + id_ * ty)
    if not all(math.isfinite(v) for v in (ia, ib, itx, ic, id_, ity)):
        raise ValueError("Affine matrix inverse produced non-finite coefficients")

    return [
        [ia, ib, itx],
        [ic, id_, ity],
    ]


def paddlex_rotated_dimensions(
    orig_w: Any,
    orig_h: Any,
    angle_ccw_deg: Any,
) -> Tuple[int, int]:
    """Compute output (new_w, new_h) produced by PaddleX rotate_image.

    Matches paddlex/inference/pipelines/components/common/warp_image.py.
    """
    w, h = validate_dimensions(orig_w, orig_h)
    angle = _to_finite_float(angle_ccw_deg, "angle_ccw_deg")
    if angle < 0.0 or angle >= 360.0:
        raise ValueError(f"angle_ccw_deg must be in range [0, 360), got {angle_ccw_deg!r}")
    if angle < 1e-7:
        return (int(w), int(h))

    rad = math.radians(angle)
    alpha = math.cos(rad)
    beta = math.sin(rad)
    new_w = int(h * abs(beta) + w * abs(alpha))
    new_h = int(h * abs(alpha) + w * abs(beta))
    return (new_w, new_h)


def build_paddlex_rotation_matrix(
    orig_w: Any,
    orig_h: Any,
    angle_ccw_deg: Any,
) -> AffineMatrix2x3:
    """Construct the exact 2x3 pixel-index affine matrix used by PaddleX rotate_image.

    Matches cv2.getRotationMatrix2D((w / 2, h / 2), angle_ccw_deg, 1.0)
    with output canvas centering shift ((new_w - w) / 2, (new_h - h) / 2).
    Operates in OpenCV pixel-index coordinates (col, row), where cv2.warpAffine
    samples destination indices (c', r') from M^-1(c', r'). For continuous
    [0, W] x [0, H] bounding boxes, use build_paddlex_boundary_rotation_matrix().
    """
    w, h = validate_dimensions(orig_w, orig_h)
    angle = _to_finite_float(angle_ccw_deg, "angle_ccw_deg")
    new_w, new_h = paddlex_rotated_dimensions(w, h, angle)
    if angle < 1e-7:
        return [
            [1.0, 0.0, 0.0],
            [0.0, 1.0, 0.0],
        ]

    cx = w / 2.0
    cy = h / 2.0
    rad = math.radians(angle)
    alpha = math.cos(rad)
    beta = math.sin(rad)

    tx = (1.0 - alpha) * cx - beta * cy + (new_w - w) / 2.0
    ty = beta * cx + (1.0 - alpha) * cy + (new_h - h) / 2.0
    return [
        [alpha, beta, tx],
        [-beta, alpha, ty],
    ]


def pixel_to_boundary_bbox(
    col: Any,
    row: Any,
    *,
    width: Any = None,
    height: Any = None,
) -> BBoxXYXY:
    """Convert discrete pixel index (col, row) to unit-square boundary box [col, row, col+1, row+1]."""
    if isinstance(col, bool) or not isinstance(col, numbers.Integral):
        raise ValueError(f"Pixel column index must be an integer, got {col!r}")
    if isinstance(row, bool) or not isinstance(row, numbers.Integral):
        raise ValueError(f"Pixel row index must be an integer, got {row!r}")
    c_int = int(col)
    r_int = int(row)
    if c_int < 0 or r_int < 0:
        raise ValueError(f"Pixel indices must be >= 0, got ({c_int}, {r_int})")
    box = [float(c_int), float(r_int), float(c_int + 1), float(r_int + 1)]
    validate_bbox(box, width=width, height=height)
    return box


def pixel_index_to_boundary(
    coords: Any,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Convert OpenCV pixel-index coords (c, r) to boundary space [0, W] x [0, H] via +0.5 shift.

    A pixel index (c, r) maps to its continuous pixel center (c + 0.5, r + 0.5),
    and a pixel-centered extent [c - 0.5, r - 0.5, c + 0.5, r + 0.5] maps to
    the continuous boundary box [c, r, c + 1, r + 1].
    """
    return _dispatch_point_transform(
        coords,
        lambda u, v: (u + 0.5, v + 0.5),
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def boundary_to_pixel_index(
    coords: Any,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Convert continuous boundary coords [0, W] x [0, H] to OpenCV pixel-index space via -0.5 shift.

    Inputs < 0 require allow_negative=True. Because boundary edges on [0, 0.5)
    map to pixel-center offsets in [-0.5, 0), outputs are allowed down to -0.5.
    """
    return _dispatch_point_transform(
        coords,
        lambda x, y: (x - 0.5, y - 0.5),
        allow_negative_input=allow_negative,
        allow_negative_output=True,
    )


def affine_index_to_boundary_matrix(matrix: Any) -> AffineMatrix2x3:
    """Conjugate a 2x3 pixel-index affine matrix into continuous boundary space.

    Given M_idx acting on pixel-index points (c, r), returns
        M_bnd = T_{+0.5} o M_idx o T_{-0.5}
    acting directly on continuous boundary coordinates [0, W] x [0, H].
    """
    (a, b, tx), (c, d, ty) = validate_affine_matrix(matrix)
    tx_bnd = tx + 0.5 * (1.0 - a - b)
    ty_bnd = ty + 0.5 * (1.0 - c - d)
    if not (math.isfinite(tx_bnd) and math.isfinite(ty_bnd)):
        raise ValueError("Boundary affine translation produced non-finite values")
    return [
        [a, b, tx_bnd],
        [c, d, ty_bnd],
    ]


def build_paddlex_boundary_rotation_matrix(
    orig_w: Any,
    orig_h: Any,
    angle_ccw_deg: Any,
) -> AffineMatrix2x3:
    """Return the boundary-space 2x3 affine matrix equivalent to PaddleX rotate_image.

    Derived by conjugating build_paddlex_rotation_matrix() between pixel-index
    space and continuous boundary space [0, W] x [0, H] via T_{+0.5} o M_idx o T_{-0.5}.
    """
    return affine_index_to_boundary_matrix(
        build_paddlex_rotation_matrix(orig_w, orig_h, angle_ccw_deg)
    )


def apply_affine(
    coords: Any,
    matrix: Any,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Apply a forward 2x3 affine transformation matrix M to coordinates."""
    (a, b, tx), (c, d, ty) = validate_affine_matrix(matrix)

    def _affine_pt(x: float, y: float) -> Point2D:
        nx = a * x + b * y + tx
        ny = c * x + d * y + ty
        if not allow_negative:
            nx = _snap_near_zero(nx)
            ny = _snap_near_zero(ny)
        return (nx, ny)

    return _dispatch_point_transform(
        coords,
        _affine_pt,
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def invert_affine(
    coords: Any,
    matrix: Any,
    *,
    allow_negative: bool = False,
) -> Union[Point2D, BBoxXYXY, Polygon2D]:
    """Invert a forward 2x3 affine transformation matrix M by applying M^-1."""
    (ia, ib, itx), (ic, id_, ity) = invert_affine_matrix(matrix)

    def _inv_affine_pt(x: float, y: float) -> Point2D:
        nx = ia * x + ib * y + itx
        ny = ic * x + id_ * y + ity
        if not allow_negative:
            nx = _snap_near_zero(nx)
            ny = _snap_near_zero(ny)
        return (nx, ny)

    return _dispatch_point_transform(
        coords,
        _inv_affine_pt,
        allow_negative_input=allow_negative,
        allow_negative_output=allow_negative,
    )


def invert_polygon(
    polygon: Any,
    *,
    scale_x: Any = 1.0,
    scale_y: Any = None,
    rotation_deg: Any = 0,
    orig_w: Any = None,
    orig_h: Any = None,
    x_offset: Any = 0.0,
    y_offset: Any = 0.0,
    affine_matrix: Any = None,
    direction: str = "cw",
    clockwise: Optional[bool] = None,
    allow_negative: bool = False,
) -> Polygon2D:
    """Invert composite pipeline transforms on every vertex of a polygon.

    Forward pipeline order assumed:
        1. Crop by (x_offset, y_offset)
        2. Scale by (scale_x, scale_y)
        3. Orthogonal rotation by rotation_deg on (orig_w, orig_h)
        4. Optional 2x3 affine transform affine_matrix

    Inverse is applied in exact reverse order:
        affine_matrix^-1 -> rotation^-1 -> scale^-1 -> crop_offset^-1.
    """
    pts = validate_polygon(polygon, min_vertices=3, allow_negative=allow_negative)
    sx, sy = validate_scale(scale_x, scale_y)
    xo, yo = _validate_offset(x_offset, y_offset, allow_negative=allow_negative)
    cw_deg = _parse_rotation_cw_deg(rotation_deg, direction=direction, clockwise=clockwise)

    if orig_w is not None or orig_h is not None:
        if orig_w is None or orig_h is None:
            raise ValueError("Both orig_w and orig_h must be provided together")
        pre_rot_w, pre_rot_h = validate_dimensions(orig_w, orig_h)
    else:
        pre_rot_w, pre_rot_h = None, None

    if affine_matrix is not None:
        pts = invert_affine(pts, affine_matrix, allow_negative=True)

    if cw_deg != 0:
        if pre_rot_w is None or pre_rot_h is None:
            raise ValueError("orig_w and orig_h are required when rotation_deg != 0")
        pts = invert_rotation(
            pts,
            cw_deg,
            pre_rot_w,
            pre_rot_h,
            direction="cw",
            allow_negative=True,
        )

    if sx != 1.0 or sy != 1.0:
        pts = invert_scale(pts, sx, sy, allow_negative=True)

    if xo != 0.0 or yo != 0.0:
        pts = _dispatch_point_transform(
            pts,
            lambda x, y: (x + xo, y + yo),
            allow_negative_input=True,
            allow_negative_output=True,
        )

    if not allow_negative:
        pts = [(_snap_near_zero(x), _snap_near_zero(y)) for x, y in pts]

    return validate_polygon(pts, min_vertices=3, allow_negative=allow_negative)


def invert_bbox(
    bbox: Any,
    *,
    scale_x: Any = 1.0,
    scale_y: Any = None,
    rotation_deg: Any = 0,
    orig_w: Any = None,
    orig_h: Any = None,
    x_offset: Any = 0.0,
    y_offset: Any = 0.0,
    affine_matrix: Any = None,
    direction: str = "cw",
    clockwise: Optional[bool] = None,
    clamp_to: Optional[Tuple[Any, Any]] = None,
    allow_negative: bool = False,
) -> BBoxXYXY:
    """Invert composite transforms on all 4 rectangle corners and compute enclosing AABB."""
    _validate_offset(x_offset, y_offset, allow_negative=allow_negative)
    if clamp_to is not None:
        clamp_seq = _to_sequence(clamp_to, "clamp_to")
        if len(clamp_seq) != 2:
            raise ValueError(f"clamp_to must be (width, height), got {clamp_to!r}")
        clamp_w, clamp_h = validate_dimensions(clamp_seq[0], clamp_seq[1])
        allow_neg_before_clamp = True
    else:
        clamp_w = clamp_h = None
        allow_neg_before_clamp = allow_negative

    corners = bbox_to_corners(bbox, allow_negative=allow_neg_before_clamp)
    inv_corners = invert_polygon(
        corners,
        scale_x=scale_x,
        scale_y=scale_y,
        rotation_deg=rotation_deg,
        orig_w=orig_w,
        orig_h=orig_h,
        x_offset=x_offset,
        y_offset=y_offset,
        affine_matrix=affine_matrix,
        direction=direction,
        clockwise=clockwise,
        allow_negative=allow_neg_before_clamp,
    )
    inv_bbox = polygon_to_bbox(inv_corners, allow_negative=allow_neg_before_clamp)
    if clamp_w is not None and clamp_h is not None:
        return clamp_bbox(inv_bbox, clamp_w, clamp_h)
    return inv_bbox


def _clamp_axis(lo: float, hi: float, bound: float) -> Tuple[float, float]:
    """Clamp [lo, hi] to [0, bound] and snap trig-noise slivers that cross an edge."""
    clo = min(max(lo, 0.0), bound)
    chi = min(max(hi, 0.0), bound)
    snap_eps = _BOUNDARY_CLIP_SNAP_REL_EPS * max(1.0, bound)
    if lo < 0.0 and hi >= 0.0 and chi <= snap_eps:
        chi = 0.0
    if hi > bound and lo <= bound and (bound - clo) <= snap_eps:
        clo = bound
    return clo, chi


def clamp_bbox(bbox: Any, width: Any, height: Any) -> BBoxXYXY:
    """Clamp an XYXY bounding box to continuous image bounds [0, width] x [0, height]."""
    w, h = validate_dimensions(width, height)
    x_min, y_min, x_max, y_max = validate_bbox(bbox, allow_negative=True)

    cx_min, cx_max = _clamp_axis(x_min, x_max, w)
    cy_min, cy_max = _clamp_axis(y_min, y_max, h)

    if cx_min >= cx_max or cy_min >= cy_max:
        raise ValueError(
            f"Clamped bounding box is degenerate (lies outside [0, {w}] x [0, {h}]): "
            f"[{cx_min}, {cy_min}, {cx_max}, {cy_max}]"
        )
    return [cx_min, cy_min, cx_max, cy_max]


def bbox_iou(
    bbox_a: Any,
    bbox_b: Any,
    *,
    allow_negative: bool = False,
) -> float:
    """Compute Intersection-over-Union (IoU) for two continuous XYXY boxes."""
    ax1, ay1, ax2, ay2 = validate_bbox(bbox_a, allow_negative=allow_negative)
    bx1, by1, bx2, by2 = validate_bbox(bbox_b, allow_negative=allow_negative)

    inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
    inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
    inter_area = inter_w * inter_h
    if inter_area <= 0.0:
        return 0.0

    area_a = (ax2 - ax1) * (ay2 - ay1)
    area_b = (bx2 - bx1) * (by2 - by1)
    union_area = area_a + area_b - inter_area
    if union_area <= 0.0:
        return 0.0
    return min(1.0, max(0.0, inter_area / union_area))


__all__ = [
    "AffineMatrix2x3",
    "BBoxXYXY",
    "Point2D",
    "Polygon2D",
    "affine_index_to_boundary_matrix",
    "apply_affine",
    "apply_crop_offset",
    "apply_rotation",
    "apply_scale",
    "bbox_iou",
    "bbox_to_corners",
    "boundary_to_pixel_index",
    "build_paddlex_boundary_rotation_matrix",
    "build_paddlex_rotation_matrix",
    "clamp_bbox",
    "invert_affine",
    "invert_affine_matrix",
    "invert_bbox",
    "invert_crop_offset",
    "invert_polygon",
    "invert_rotation",
    "invert_scale",
    "paddlex_rotated_dimensions",
    "pixel_index_to_boundary",
    "pixel_to_boundary_bbox",
    "polygon_to_bbox",
    "validate_affine_matrix",
    "validate_bbox",
    "validate_dimensions",
    "validate_point",
    "validate_polygon",
    "validate_scale",
]

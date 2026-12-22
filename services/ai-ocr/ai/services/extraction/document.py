"""OCR document-structure reconstruction layer.

Transforms flat, noisy OCR blocks into an image-isolated, reading-order-sorted,
line- and section-grouped representation while preserving every original block,
bbox, and index reversibly for full provenance and traceability.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from services.extraction.lexicon import (
    detect_leading_label,
    has_field_label,
    is_consumer_sublabel,
    is_non_declaration_label,
)

NUTRITION_KEYWORD_RE = re.compile(
    r"\b(?:nutritional?\s*(?:information|in[ft]o\w*|facts|value|panel|table)|typical\s+values|tpical\w*\s+per|"
    r"valeurs?\s*(?:nutritionnelles?|[eé]nerg[eé]tiques?)|valeur\s+nutritive|information\s+nutritionnelle|"
    r"informaci[oó]n\s+nutricional|n[aä]hrwert\w*|valori\s+nutrizionali|voedingswaarde|"
    r"serving\s+size|servings?\s+per|serve\s+size|per\s+ser\b|(?:it|if)\s+a\s+serve|average\s+quantity|portion|"
    r"calories|energy|protein|prot[eé]ines?|carbohydrates?|glucides?|"
    r"total\s+fat|saturated\s+fat|trans\s+fat|lipides?|cholesterol|sodium|"
    r"dietary\s+fib(?:er|re)|added\s+sugars?|kcal|rda|%dv|(?:per|pour|pro|por|voor|par)\s+100\s*(?:g|ml|cl)|per\s*serve|"
    r"analyse\s*\(\s*mg\s*/\s*l\s*\)|composition\s+min[eé]rale|r[eé]sidu\s+sec)\b",
    re.IGNORECASE,
)

_CORP_OR_ADDRESS_BOUNDARY_RE = re.compile(
    r"\b(?:pvt\.?\s*ltd|private\s+limited|trading\s+llc|cosmetic\s+trading|l\.?l\.?c\.?|llc|gmbh|"
    r"sdn\.?\s*bhd\.?|sp\.?\s*z\s*o\.?o\.?|kgaa|s\.?a\.?s\.?|s\.?b\.?f\.?|pte\.?\s*ltd\.?)\b"
    r"|^(?:address|registered\s+address|office\s+address|m[ae][mn]u[fil]?actured|marketed|imported|di{1,2}mport|diedarkan|distributed|made\s+in|producer|general\s*agent)\b",
    re.IGNORECASE,
)


def _normalize_bbox(raw_bbox: Any) -> Optional[List[float]]:
    """Return [x1, y1, x2, y2] as floats or None if unavailable/degenerate."""
    if not raw_bbox or not isinstance(raw_bbox, (list, tuple)):
        return None
    try:
        if len(raw_bbox) == 4 and all(isinstance(v, (int, float)) for v in raw_bbox):
            x1, y1, x2, y2 = [float(v) for v in raw_bbox]
            return [min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)]
        if len(raw_bbox) >= 4 and isinstance(raw_bbox[0], (list, tuple)):
            xs = [float(p[0]) for p in raw_bbox]
            ys = [float(p[1]) for p in raw_bbox]
            return [min(xs), min(ys), max(xs), max(ys)]
    except (TypeError, ValueError, IndexError):
        return None
    return None


def union_bboxes(bboxes: Sequence[Optional[List[float]]]) -> Optional[List[float]]:
    """Compute the tight bounding box covering all valid bboxes."""
    valid = [b for b in bboxes if b and len(b) == 4]
    if not valid:
        return None
    return [
        min(b[0] for b in valid),
        min(b[1] for b in valid),
        max(b[2] for b in valid),
        max(b[3] for b in valid),
    ]


def bbox_intersection_area(b1: Optional[List[float]], b2: Optional[List[float]]) -> float:
    if not b1 or not b2:
        return 0.0
    ix1 = max(b1[0], b2[0])
    iy1 = max(b1[1], b2[1])
    ix2 = min(b1[2], b2[2])
    iy2 = min(b1[3], b2[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    return (ix2 - ix1) * (iy2 - iy1)


@dataclass
class OCRBlock:
    block_idx: int
    text: str
    norm_text: str
    confidence: float
    source_image_id: str
    bbox: Optional[List[float]]
    has_valid_bbox: bool
    x1: float = 0.0
    y1: float = 0.0
    x2: float = 0.0
    y2: float = 0.0
    width: float = 0.0
    height: float = 0.0
    cx: float = 0.0
    cy: float = 0.0
    area: float = 0.0
    is_vertical: bool = False
    is_nutrition: bool = False
    is_ingredients: bool = False
    is_non_title_section: bool = False
    is_noise: bool = False
    is_clipped_duplicate: bool = False
    noise_reason: Optional[str] = None
    raw_block: Dict[str, Any] = field(default_factory=dict)

    @property
    def is_clean(self) -> bool:
        return not self.is_noise and not self.is_clipped_duplicate


@dataclass
class TextLine:
    line_idx: int
    source_image_id: str
    blocks: List[OCRBlock]
    text: str
    norm_text: str
    bbox: Optional[List[float]]
    confidence: float
    is_vertical: bool = False
    is_nutrition: bool = False
    is_ingredients: bool = False
    is_non_title_section: bool = False

    @property
    def block_indices(self) -> List[int]:
        return [b.block_idx for b in self.blocks]

    @property
    def x1(self) -> float:
        return self.bbox[0] if self.bbox else 0.0

    @property
    def y1(self) -> float:
        return self.bbox[1] if self.bbox else 0.0

    @property
    def x2(self) -> float:
        return self.bbox[2] if self.bbox else 0.0

    @property
    def y2(self) -> float:
        return self.bbox[3] if self.bbox else 0.0

    @property
    def height(self) -> float:
        return max(1.0, self.y2 - self.y1) if self.bbox else 12.0


@dataclass
class TextParagraph:
    paragraph_idx: int
    source_image_id: str
    section_field: Optional[str]
    lines: List[TextLine]
    text: str
    norm_text: str
    bbox: Optional[List[float]]
    confidence: float
    is_nutrition: bool = False
    is_ingredients: bool = False

    @property
    def blocks(self) -> List[OCRBlock]:
        out: List[OCRBlock] = []
        for ln in self.lines:
            out.extend(ln.blocks)
        return out

    @property
    def block_indices(self) -> List[int]:
        return [b.block_idx for b in self.blocks]


@dataclass
class ImageDocument:
    source_image_id: str
    all_blocks: List[OCRBlock]
    clean_blocks: List[OCRBlock]
    noisy_blocks: List[OCRBlock]
    lines: List[TextLine]
    paragraphs: List[TextParagraph]
    nutrition_lines: List[TextLine]
    median_line_height: float
    estimated_width: float
    estimated_height: float


@dataclass
class StructuredDocument:
    all_blocks: List[OCRBlock]
    clean_blocks: List[OCRBlock]
    noisy_blocks: List[OCRBlock]
    lines: List[TextLine]
    paragraphs: List[TextParagraph]
    images: Dict[str, ImageDocument]

    def get_block(self, block_idx: int) -> Optional[OCRBlock]:
        if 0 <= block_idx < len(self.all_blocks):
            return self.all_blocks[block_idx]
        return None


def _normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _clean_alnum(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _make_ocr_block(idx: int, raw: Dict[str, Any], default_image_id: str) -> OCRBlock:
    text = str(raw.get("text") or "").strip()
    conf = raw.get("confidence", 0.5)
    try:
        conf_f = float(conf if conf is not None else 0.5)
    except (TypeError, ValueError):
        conf_f = 0.5
    conf_f = max(0.0, min(1.0, conf_f))

    img_id = str(raw.get("source_image_id") or default_image_id)
    bbox = _normalize_bbox(raw.get("bbox"))
    has_valid = bool(bbox and (bbox[2] - bbox[0]) > 0.0 and (bbox[3] - bbox[1]) > 0.0)
    if bbox and has_valid:
        x1, y1, x2, y2 = bbox
        w = x2 - x1
        h = y2 - y1
        cx = 0.5 * (x1 + x2)
        cy = 0.5 * (y1 + y2)
        area = w * h
        is_vert = (h > max(w * 1.35, 16.0)) and (len(text) >= 1)
    else:
        x1 = y1 = x2 = y2 = w = h = cx = cy = area = 0.0
        is_vert = False

    norm = _normalize_whitespace(text)
    is_nutr = bool(NUTRITION_KEYWORD_RE.search(text))

    # Reversible single-block noise classification (does not discard from all_blocks)
    noise_reason: Optional[str] = None
    alnum = _clean_alnum(text)
    if not text or not alnum:
        noise_reason = "empty_or_punct"
    elif len(alnum) == 1 and not alnum.isdigit():
        noise_reason = "single_char_fragment"
    elif len(alnum) == 1 and conf_f < 0.85 and is_vert:
        noise_reason = "vertical_single_digit_barcode"
    elif len(alnum) <= 3 and conf_f < 0.40:
        noise_reason = "low_confidence_short_fragment"

    return OCRBlock(
        block_idx=idx,
        text=text,
        norm_text=norm,
        confidence=conf_f,
        source_image_id=img_id,
        bbox=bbox,
        has_valid_bbox=has_valid,
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        width=w,
        height=h,
        cx=cx,
        cy=cy,
        area=area,
        is_vertical=is_vert,
        is_nutrition=is_nutr,
        is_noise=noise_reason is not None,
        noise_reason=noise_reason,
        raw_block=raw,
    )


def _flag_clipped_duplicates(blocks: List[OCRBlock]) -> None:
    """Flag spatially overlapped shorter/clipped duplicate blocks within one image."""
    valid_blocks = [b for b in blocks if b.has_valid_bbox and b.text]
    for b in valid_blocks:
        if b.is_noise or b.is_clipped_duplicate:
            continue
        b_alnum = _clean_alnum(b.text)
        if not b_alnum:
            continue

        for a in valid_blocks:
            if a.block_idx == b.block_idx or a.is_noise:
                continue
            a_alnum = _clean_alnum(a.text)
            if not a_alnum:
                continue

            # A must be strictly longer or higher-confidence duplicate of B
            if len(a_alnum) < len(b_alnum):
                continue
            if len(a_alnum) == len(b_alnum):
                if (a.confidence, -a.block_idx) <= (b.confidence, -b.block_idx):
                    continue

            inter = bbox_intersection_area(a.bbox, b.bbox)
            if inter <= 0.0:
                continue
            b_contain = inter / max(b.area, 1.0)
            y_ov = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
            x_ov = max(0.0, min(a.x2, b.x2) - max(a.x1, b.x1))
            y_ratio = y_ov / max(min(a.height, b.height), 1.0)
            x_ratio_b = x_ov / max(b.width, 1.0)

            if b_contain >= 0.60 and y_ratio >= 0.50 and x_ratio_b >= 0.65:
                # Direct substring containment or near-identical shorter duplicate
                if b_alnum in a_alnum:
                    b.is_clipped_duplicate = True
                    b.noise_reason = f"clipped_duplicate_of_{a.block_idx}"
                    break
                # Short distorted OCR sliver completely inside a cleaner longer block
                if len(b_alnum) <= 6 and b.area <= a.area * 0.65 and a.confidence >= b.confidence:
                    b.is_clipped_duplicate = True
                    b.noise_reason = f"overlapped_sliver_of_{a.block_idx}"
                    break
                # High-containment tiny distorted sliver (<4 chars) or 1-char-tail OCR glitch overlapping longer line
                if (
                    b_contain >= 0.70
                    and len(b_alnum) <= 4
                    and len(a_alnum) >= len(b_alnum) * 2
                    and b.area <= a.area * 0.70
                    and a.confidence >= 0.70
                ):
                    b.is_clipped_duplicate = True
                    b.noise_reason = f"overlapped_sliver_of_{a.block_idx}"
                    break
                if (
                    b_contain >= 0.80
                    and 4 <= len(b_alnum) <= 14
                    and len(a_alnum) >= len(b_alnum) * 2
                    and (b_alnum[:-1] in a_alnum or b_alnum[1:] in a_alnum)
                ):
                    b.is_clipped_duplicate = True
                    b.noise_reason = f"overlapped_sliver_of_{a.block_idx}"
                    break


def _same_baseline(a: OCRBlock, b: OCRBlock, max_gap_x: float) -> bool:
    if not (a.has_valid_bbox and b.has_valid_bbox):
        return False
    # Never mix horizontal lines with tall rotated vertical strips
    if a.is_vertical != b.is_vertical:
        return False
    avg_h = 0.5 * (a.height + b.height)
    min_h = max(1.0, min(a.height, b.height))
    is_num_unit_pair = bool(
        re.fullmatch(r"\d+(?:[.,]\d+)?", a.text.strip())
        and re.fullmatch(r"(?:mg|ml|cl|g|gm|gms|kg|l|lt|ltr|fl\.?\s*oz\.?|oz|pcs?|nos?|units?)\b\.?", b.text.strip(), re.IGNORECASE)
    )
    if max(a.height, b.height) > (2.6 if is_num_unit_pair else 2.2) * min_h and abs(a.cy - b.cy) > 0.6 * min_h:
        return False
    y_ov = max(0.0, min(a.y2, b.y2) - max(a.y1, b.y1))
    y_ov_ratio = y_ov / min_h
    if abs(a.cy - b.cy) > max(0.55 * avg_h, 6.0) and y_ov_ratio < 0.45:
        return False

    gap_x = b.x1 - a.x2
    min_neg_ratio = 0.60 if is_num_unit_pair else 0.35
    if gap_x < -min_neg_ratio * min(a.width, b.width):
        return False

    # Check if right-hand block opens a separate column field/section across a column gap
    if gap_x > max(0.2 * avg_h, 5.0):
        if detect_leading_label(b.text) is not None or is_non_declaration_label(b.text) is not None:
            return False
        if NUTRITION_KEYWORD_RE.search(b.text) and not NUTRITION_KEYWORD_RE.search(a.text):
            return False

    if gap_x > max(max_gap_x, 5.5 * avg_h):
        return False
    return True


def _build_lines_for_image(
    img_id: str,
    clean_blocks: List[OCRBlock],
    med_h: float,
    est_width: float,
    start_line_idx: int,
) -> List[TextLine]:
    if not clean_blocks:
        return []

    horizontal_with_box = [b for b in clean_blocks if b.has_valid_bbox and not b.is_vertical]
    vertical_with_box = [b for b in clean_blocks if b.has_valid_bbox and b.is_vertical]
    no_box = [b for b in clean_blocks if not b.has_valid_bbox]

    # Sort spatially: primary bucket by y1, then x1
    horizontal_with_box.sort(key=lambda b: (b.y1, b.x1, b.block_idx))

    # Row clustering by y-center proximity, then left-to-right sweep to break multi-column lines
    rows: List[List[OCRBlock]] = []
    for blk in horizontal_with_box:
        placed = False
        for row in reversed(rows):
            ref = row[-1]
            avg_h = 0.5 * (ref.height + blk.height)
            y_ov = max(0.0, min(ref.y2, blk.y2) - max(ref.y1, blk.y1))
            if abs(ref.cy - blk.cy) <= max(0.55 * avg_h, 6.0) or (y_ov / max(min(ref.height, blk.height), 1.0) >= 0.45):
                row.append(blk)
                placed = True
                break
        if not placed:
            rows.append([blk])

    grouped_clusters: List[List[OCRBlock]] = []
    max_gap_x = max(140.0, 0.18 * est_width) if est_width > 0 else 160.0

    for row in rows:
        row.sort(key=lambda b: (b.x1, b.block_idx))
        current: List[OCRBlock] = [row[0]]
        for blk in row[1:]:
            if _same_baseline(current[-1], blk, max_gap_x):
                current.append(blk)
            else:
                grouped_clusters.append(current)
                current = [blk]
        grouped_clusters.append(current)

    # Sort merged lines in natural reading order (top-to-bottom, left-to-right)
    grouped_clusters.sort(key=lambda grp: (min(b.y1 for b in grp), min(b.x1 for b in grp)))

    # Vertical blocks become their own single-block lines (sorted top-to-bottom / x)
    vertical_with_box.sort(key=lambda b: (b.x1, b.y1, b.block_idx))
    for v in vertical_with_box:
        grouped_clusters.append([v])

    # Unboxed blocks keep input order as individual lines
    no_box.sort(key=lambda b: b.block_idx)
    for nb in no_box:
        grouped_clusters.append([nb])

    lines: List[TextLine] = []
    idx = start_line_idx
    for grp in grouped_clusters:
        text = " ".join(b.text for b in grp if b.text).strip()
        if not text:
            continue
        conf = sum(b.confidence for b in grp) / len(grp)
        bbox = union_bboxes([b.bbox for b in grp])
        is_vert = all(b.is_vertical for b in grp)
        is_nutr = any(b.is_nutrition for b in grp)
        lines.append(
            TextLine(
                line_idx=idx,
                source_image_id=img_id,
                blocks=grp,
                text=text,
                norm_text=_normalize_whitespace(text),
                bbox=bbox,
                confidence=conf,
                is_vertical=is_vert,
                is_nutrition=is_nutr,
            )
        )
        idx += 1
    return lines


def _should_merge_paragraph_line(
    active_section: Optional[str],
    prev_line: TextLine,
    next_line: TextLine,
    anchor_x1: float,
    section_x2: float,
    has_section_value: bool,
    med_h: float,
    care_has_contact_channel: bool = False,
) -> bool:
    if prev_line.is_vertical or next_line.is_vertical:
        return False

    # Keep unboxed fallback blocks independent unless prev_line clearly ended with ":" expecting value
    if not (prev_line.bbox and next_line.bbox):
        next_lead = detect_leading_label(next_line.text)
        next_other = is_non_declaration_label(next_line.text)
        if next_lead or next_other:
            return False
        if prev_line.text.rstrip().endswith(":") and active_section in {
            "MANUFACTURER", "PACKED_BY_BOUNDARY", "IMPORTER", "CONSUMER_CARE"
        }:
            return True
        return False

    # Column separation check
    dy = next_line.y1 - prev_line.y2
    ref_h = max(med_h, 0.5 * (prev_line.height + next_line.height), 10.0)
    if dy > max(1.65 * ref_h, 24.0) or dy < -0.5 * ref_h:
        return False

    horiz_overlap = min(section_x2, next_line.x2) - max(anchor_x1, next_line.x1)
    if abs(next_line.x1 - anchor_x1) > max(4.0 * ref_h, 80.0) and horiz_overlap <= 0.0:
        return False

    next_lead = detect_leading_label(next_line.text)
    next_other = is_non_declaration_label(next_line.text)
    sub_care = is_consumer_sublabel(next_line.text)

    if active_section == "CONSUMER_CARE":
        # Stop immediately at registration/EPR/batch-with-code/nutrition/%RDA/MRP/quantity boundaries
        if next_line.is_nutrition or next_line.is_ingredients:
            return False
        if next_other in {"REGN_EPR", "COSMREC", "RDA_NUTR", "PLASTIC_WASTE", "UNIT_SALE_PRICE", "NUTRITION", "INGREDIENTS", "WARNINGS", "STORAGE"}:
            return False
        if next_other == "BATCH_LOT" and re.search(r"\b(?:batch|lot)\s*(?:no\.?|code)?\s*[:.\-]?\s*[A-Z0-9\-]*\d", next_line.text, re.IGNORECASE):
            return False
        # Allow Phone / Email / Website / Address / Manager Customer Care continuations (inline trailing Regn/COSMREC trimmed by parser)
        if sub_care is not None:
            return True
        if next_lead and next_lead.field == "CONSUMER_CARE":
            return True
        if next_lead is not None or next_other is not None:
            return False
        has_inline_contact = bool(
            re.search(r"(?:@|www\.|https?://|\+?\d[\d\s\-]{6,}\d|\bp\.?\s*o\.?\s*box\b)", next_line.text, re.IGNORECASE)
        )
        if re.search(
            r"(?:\bmfg\.?\s*lic|\bminimum\s+thickness\b|\bmaximum\s+retail|\bm\.?\s*r\.?\s*p\.?|\bnet\s*(?:wt|weight|qty|quantity)|%|\b(?:rda|kcal|mcg)\b)",
            next_line.text,
            re.IGNORECASE,
        ):
            return False
        if not has_inline_contact and re.search(
            r"(?:\b(?:h[iu]l\s+)?regn\.?\s*n[o0]\.?|\beda\s+nn\b|\bcosmrec|\b(?:batch|lot)\s*(?:no\.?|code)?\s*[:.\-]?\s*[A-Z0-9\-]*\d)",
            next_line.text,
            re.IGNORECASE,
        ):
            return False
        # Once a terminal contact channel (Phone/Email/Website) has appeared, merge subsequent contact/sublabel/PO-Box lines
        if care_has_contact_channel:
            return has_inline_contact
        return True

    if next_lead is not None or next_other is not None or sub_care is not None:
        return False

    if active_section in {"MANUFACTURER", "PACKED_BY_BOUNDARY", "IMPORTER"}:
        # Stop if next line looks like a pure numeric / barcode / standalone heading unrelated to entity
        return True

    # Scalar fields only absorb continuation if prev line had no value yet (e.g. label ending in ':')
    if active_section in {"MRP", "NET_QUANTITY", "MANUFACTURING_DATE", "EXPIRY_DATE", "COUNTRY_OF_ORIGIN", "PRODUCT_NAME"}:
        return not has_section_value

    # Nutrition panel stays grouped together
    if prev_line.is_nutrition and next_line.is_nutrition:
        return True

    return False


def _propagate_column_context(
    lines: List[TextLine],
    attr_name: str,
    header_fn,
) -> None:
    """Propagate table/section context strictly within matching horizontal column bounds.

    Maintains independent column windows so interleaved blocks from adjacent columns
    neither receive false context flags nor terminate an active table column early.
    """
    active_cols: List[Dict[str, float]] = []
    unboxed_active = False

    def _horiz_matches(col: Dict[str, float], ln: TextLine) -> bool:
        pad = min(18.0, max(10.0, 1.0 * col["last_h"]))
        # Must overlap horizontally with the original table column band (do not drift across column gaps)
        overlap = min(col["orig_x2"] + pad, ln.x2) - max(col["orig_x1"] - pad, ln.x1)
        return overlap > 0.0

    for ln in lines:
        if ln.is_vertical:
            continue

        lead_other = is_non_declaration_label(ln.text)
        lead_decl = detect_leading_label(ln.text)
        opens, closes = header_fn(ln, lead_other, lead_decl)

        if not ln.bbox:
            if opens:
                unboxed_active = True
                setattr(ln, attr_name, True)
                for b in ln.blocks:
                    setattr(b, attr_name, True)
            elif closes:
                unboxed_active = False
            elif unboxed_active:
                setattr(ln, attr_name, True)
                for b in ln.blocks:
                    setattr(b, attr_name, True)
            continue

        # Prune vertically expired columns (nutrition tables allow wider vertical row spacing)
        still_open: List[Dict[str, float]] = []
        dy_mult = 7.5 if attr_name == "is_nutrition" else 2.6
        dy_floor = 95.0 if attr_name == "is_nutrition" else 38.0
        for col in active_cols:
            max_dy = max(dy_mult * col["last_h"], dy_floor)
            if (ln.y1 - col["last_y2"]) <= max_dy:
                still_open.append(col)
        active_cols = still_open

        if opens:
            setattr(ln, attr_name, True)
            for b in ln.blocks:
                setattr(b, attr_name, True)
            # Anchor column x-bounds to the block(s) that triggered opens when multi-block line
            trig_boxes = [
                b.bbox for b in ln.blocks
                if b.bbox and (
                    is_non_declaration_label(b.text) == "NUTRITION"
                    or (attr_name == "is_nutrition" and NUTRITION_KEYWORD_RE.search(b.text))
                    or is_non_declaration_label(b.text) in {"INGREDIENTS", "COMPOSITION", "DIRECTIONS", "STORAGE", "WARNINGS", "PLASTIC_WASTE"}
                )
            ]
            anchor_bbox = union_bboxes(trig_boxes) if trig_boxes else ln.bbox
            ox1, _, ox2, _ = anchor_bbox or ln.bbox
            matched_col = next(
                (
                    c for c in active_cols
                    if (min(c["orig_x2"] + 15.0, ox2) - max(c["orig_x1"] - 15.0, ox1)) > 0.0
                ),
                None,
            )
            if matched_col is not None:
                matched_col["orig_x1"] = min(matched_col["orig_x1"], ox1)
                matched_col["orig_x2"] = max(matched_col["orig_x2"], ox2)
                matched_col["last_y2"] = max(matched_col["last_y2"], ln.y2)
                matched_col["last_h"] = max(matched_col["last_h"], ln.height)
            else:
                active_cols.append(
                    {
                        "orig_x1": ox1,
                        "orig_x2": ox2,
                        "last_y2": ln.y2,
                        "last_h": ln.height,
                    }
                )
            continue

        matching_cols = [c for c in active_cols if _horiz_matches(c, ln)]
        if not matching_cols:
            # Interleaved line in another column: leave active table columns intact
            continue

        if closes:
            to_remove = [
                c for c in matching_cols
                if (min(c["orig_x2"], ln.x2) - max(c["orig_x1"], ln.x1)) >= 0.45 * min(c["orig_x2"] - c["orig_x1"], ln.x2 - ln.x1)
                or abs(ln.x1 - c["orig_x1"]) <= 35.0
            ]
            if not to_remove:
                continue
            for c in to_remove:
                active_cols.remove(c)
            continue

        setattr(ln, attr_name, True)
        for b in ln.blocks:
            setattr(b, attr_name, True)
        best_col = min(matching_cols, key=lambda c: abs(ln.y1 - c["last_y2"]))
        best_col["last_y2"] = max(best_col["last_y2"], ln.y2)


def _propagate_nutrition_context(lines: List[TextLine]) -> None:
    def _hdr(ln: TextLine, lead_other: Optional[str], lead_decl: Any) -> Tuple[bool, bool]:
        opens = (
            lead_other == "NUTRITION"
            or ln.is_nutrition
            or bool(NUTRITION_KEYWORD_RE.search(ln.text))
            or ("nutrition" in ln.norm_text and ("fact" in ln.norm_text or "info" in ln.norm_text or "into" in ln.norm_text))
        )
        closes = (lead_decl is not None) or (lead_other is not None and lead_other not in {"NUTRITION", "RDA_NUTR"})
        return opens, closes

    _propagate_column_context(lines, "is_nutrition", _hdr)
    # Horizontal same-row propagation from nutrient rows (excluding Serving Size beside a taller pack-weight callout)
    nutr_rows = [
        ln for ln in lines
        if ln.is_nutrition and ln.bbox and not ln.is_vertical
        and not re.search(r"\b(?:serving|serve)\s*size\b", ln.text, re.IGNORECASE)
    ]
    for ln in lines:
        if ln.is_nutrition or ln.is_vertical or not ln.bbox:
            continue
        if detect_leading_label(ln.text) is not None or is_non_declaration_label(ln.text) not in {None, "RDA_NUTR"}:
            continue
        if re.search(r"(?:^|\s)e\s*\d", ln.text, re.IGNORECASE) or "℮" in ln.text:
            continue
        for src_ln in nutr_rows:
            if not src_ln.bbox:
                continue
            lh = max(src_ln.height, ln.height, 12.0)
            y_ov = min(src_ln.y2, ln.y2) - max(src_ln.y1, ln.y1)
            if y_ov >= 0.35 * min(src_ln.height, ln.height) or abs(
                0.5 * (src_ln.y1 + src_ln.y2) - 0.5 * (ln.y1 + ln.y2)
            ) <= 0.65 * lh:
                if 0.0 <= (ln.x1 - src_ln.x2) <= max(18.0 * lh, 480.0):
                    ln.is_nutrition = True
                    for b in ln.blocks:
                        b.is_nutrition = True
                    break


def _propagate_ingredients_context(lines: List[TextLine]) -> None:
    def _hdr(ln: TextLine, lead_other: Optional[str], lead_decl: Any) -> Tuple[bool, bool]:
        opens = lead_other in {"INGREDIENTS", "COMPOSITION"}
        closes = (
            (lead_decl is not None)
            or (lead_other is not None and lead_other not in {"INGREDIENTS", "COMPOSITION"})
            or (is_consumer_sublabel(ln.text) is not None)
            or bool(_CORP_OR_ADDRESS_BOUNDARY_RE.search(ln.text))
        )
        return opens, closes

    _propagate_column_context(lines, "is_ingredients", _hdr)
    # Horizontal & rotated-vertical same-row propagation inside active ingredient/composition tables
    vert_ing = [ln for ln in lines if ln.is_vertical and is_non_declaration_label(ln.text) in {"INGREDIENTS", "COMPOSITION"}]
    for vl in vert_ing:
        vl.is_ingredients = True
        for b in vl.blocks:
            b.is_ingredients = True
    ing_rows = [ln for ln in lines if ln.is_ingredients and ln.bbox and not ln.is_vertical]
    for ln in lines:
        if ln.is_ingredients or not ln.bbox:
            continue
        if detect_leading_label(ln.text) is not None or is_non_declaration_label(ln.text) is not None:
            continue
        if re.search(r"(?:^|\s)e\s*\d", ln.text, re.IGNORECASE) or "℮" in ln.text:
            continue
        if ln.is_vertical:
            for src_vl in vert_ing:
                if not src_vl.bbox:
                    continue
                vw = max(src_vl.x2 - src_vl.x1, ln.x2 - ln.x1, 14.0)
                if abs(0.5 * (src_vl.x1 + src_vl.x2) - 0.5 * (ln.x1 + ln.x2)) <= 2.2 * vw:
                    ln.is_ingredients = True
                    for b in ln.blocks:
                        b.is_ingredients = True
                    break
            continue
        for src_ln in ing_rows:
            if not src_ln.bbox:
                continue
            lh = max(src_ln.height, ln.height, 12.0)
            y_ov = min(src_ln.y2, ln.y2) - max(src_ln.y1, ln.y1)
            if y_ov >= 0.4 * min(src_ln.height, ln.height) or abs(
                0.5 * (src_ln.y1 + src_ln.y2) - 0.5 * (ln.y1 + ln.y2)
            ) <= 0.65 * lh:
                if 0.0 <= (ln.x1 - src_ln.x2) <= max(18.0 * lh, 420.0):
                    ln.is_ingredients = True
                    for b in ln.blocks:
                        b.is_ingredients = True
                    break


def _propagate_non_title_context(lines: List[TextLine]) -> None:
    _NON_TITLE_SECTIONS = {"DIRECTIONS", "STORAGE", "WARNINGS", "PLASTIC_WASTE", "LICENSE"}

    def _hdr(ln: TextLine, lead_other: Optional[str], lead_decl: Any) -> Tuple[bool, bool]:
        opens = lead_other in _NON_TITLE_SECTIONS
        closes = (
            (lead_decl is not None)
            or (lead_other is not None and lead_other not in _NON_TITLE_SECTIONS)
            or bool(_CORP_OR_ADDRESS_BOUNDARY_RE.search(ln.text))
        )
        return opens, closes

    _propagate_column_context(lines, "is_non_title_section", _hdr)


def _line_has_contact_channel(ln: TextLine) -> bool:
    sub = is_consumer_sublabel(ln.text)
    if sub in {"PHONE", "EMAIL", "WEBSITE"}:
        return True
    return bool(re.search(r"(?:@|www\.|https?://)", ln.text, re.IGNORECASE))


def _build_paragraphs_for_image(
    img_id: str,
    lines: List[TextLine],
    med_h: float,
    start_para_idx: int,
) -> List[TextParagraph]:
    if not lines:
        return []

    raw_groups: List[Tuple[Tuple[float, float, int], List[TextLine], Optional[str]]] = []
    seq = 0

    def _new_track(ln: TextLine) -> Dict[str, Any]:
        nonlocal seq
        seq += 1
        lead = detect_leading_label(ln.text)
        sec_field = lead.field if lead else ("CONSUMER_CARE" if has_field_label(ln.text, "CONSUMER_CARE") else None)
        has_val = bool(lead and len(lead.value_text.strip()) > 0) or (sec_field == "CONSUMER_CARE")
        return {
            "order": seq,
            "lines": [ln],
            "section": sec_field,
            "has_val": has_val,
            "care_has_contact": _line_has_contact_channel(ln) if sec_field == "CONSUMER_CARE" else False,
            "anchor_x1": ln.x1,
            "x2": ln.x2,
            "boxed": bool(ln.bbox) and not ln.is_vertical,
        }

    def _finalize_track(tr: Dict[str, Any]) -> None:
        grp: List[TextLine] = tr["lines"]
        first = grp[0]
        key = (
            (first.y1, first.x1, tr["order"])
            if (first.bbox and not first.is_vertical)
            else (1e9 if first.bbox else 2e9, float(tr["order"]), tr["order"])
        )
        raw_groups.append((key, grp, tr["section"]))

    active_tracks: List[Dict[str, Any]] = []
    active_unboxed: Optional[Dict[str, Any]] = None
    col_tol = max(4.0 * med_h, 80.0)
    expire_dy = max(2.5 * med_h, 45.0)

    for ln in lines:
        if ln.is_vertical:
            if active_unboxed is not None:
                _finalize_track(active_unboxed)
                active_unboxed = None
            seq += 1
            raw_groups.append(((1e9, ln.x1, seq), [ln], None))
            continue

        if not ln.bbox:
            # Flush horizontal tracks before processing trailing unboxed blocks
            for tr in active_tracks:
                _finalize_track(tr)
            active_tracks.clear()

            if active_unboxed is not None and _should_merge_paragraph_line(
                active_section=active_unboxed["section"],
                prev_line=active_unboxed["lines"][-1],
                next_line=ln,
                anchor_x1=0.0,
                section_x2=0.0,
                has_section_value=active_unboxed["has_val"],
                med_h=med_h,
                care_has_contact_channel=active_unboxed["care_has_contact"],
            ):
                active_unboxed["lines"].append(ln)
                active_unboxed["has_val"] = active_unboxed["has_val"] or bool(ln.text.strip())
                if _line_has_contact_channel(ln):
                    active_unboxed["care_has_contact"] = True
            else:
                if active_unboxed is not None:
                    _finalize_track(active_unboxed)
                active_unboxed = _new_track(ln)
            continue

        # Flush tracks far above in y so unrelated old sections do not linger
        still_open: List[Dict[str, Any]] = []
        for tr in active_tracks:
            if ln.y1 - tr["lines"][-1].y2 > expire_dy:
                _finalize_track(tr)
            else:
                still_open.append(tr)
        active_tracks = still_open

        # Find column-compatible open tracks (closest in y first)
        matching = [
            tr for tr in active_tracks
            if (min(tr["x2"], ln.x2) - max(tr["anchor_x1"], ln.x1) > 0.0)
            or abs(ln.x1 - tr["anchor_x1"]) <= col_tol
        ]
        matching.sort(key=lambda tr: abs(ln.y1 - tr["lines"][-1].y2))

        merged = False
        for tr in matching:
            if _should_merge_paragraph_line(
                active_section=tr["section"],
                prev_line=tr["lines"][-1],
                next_line=ln,
                anchor_x1=tr["anchor_x1"],
                section_x2=tr["x2"],
                has_section_value=tr["has_val"],
                med_h=med_h,
                care_has_contact_channel=tr["care_has_contact"],
            ):
                tr["lines"].append(ln)
                tr["anchor_x1"] = min(tr["anchor_x1"], ln.x1)
                tr["x2"] = max(tr["x2"], ln.x2)
                tr["has_val"] = tr["has_val"] or bool(ln.text.strip())
                if _line_has_contact_channel(ln):
                    tr["care_has_contact"] = True
                merged = True
                break

        if not merged:
            # Close column-overlapping tracks before starting a new section in the same column
            for tr in matching:
                if tr in active_tracks:
                    _finalize_track(tr)
                    active_tracks.remove(tr)
            active_tracks.append(_new_track(ln))

    for tr in active_tracks:
        _finalize_track(tr)
    if active_unboxed is not None:
        _finalize_track(active_unboxed)

    raw_groups.sort(key=lambda item: item[0])

    paragraphs: List[TextParagraph] = []
    idx = start_para_idx
    for _, group, sec_field in raw_groups:
        text = "\n".join(ln.text for ln in group if ln.text).strip()
        if not text:
            continue
        conf = sum(ln.confidence for ln in group) / len(group)
        paragraphs.append(
            TextParagraph(
                paragraph_idx=idx,
                source_image_id=img_id,
                section_field=sec_field,
                lines=list(group),
                text=text,
                norm_text=_normalize_whitespace(text),
                bbox=union_bboxes([ln.bbox for ln in group]),
                confidence=conf,
                is_nutrition=any(ln.is_nutrition for ln in group),
            )
        )
        idx += 1
    return paragraphs


def build_structured_document(
    blocks: Sequence[Dict[str, Any]],
    default_image_id: str = "img1",
) -> StructuredDocument:
    """Build an image-isolated StructuredDocument from raw OCR block dicts."""
    all_blocks: List[OCRBlock] = [
        _make_ocr_block(i, raw, default_image_id) for i, raw in enumerate(blocks)
    ]

    # Partition strictly by source_image_id while preserving image encounter order
    by_image: Dict[str, List[OCRBlock]] = {}
    for b in all_blocks:
        by_image.setdefault(b.source_image_id, []).append(b)

    images: Dict[str, ImageDocument] = {}
    all_clean: List[OCRBlock] = []
    all_noisy: List[OCRBlock] = []
    all_lines: List[TextLine] = []
    all_paragraphs: List[TextParagraph] = []

    line_idx = 0
    para_idx = 0

    for img_id, img_blocks in by_image.items():
        _flag_clipped_duplicates(img_blocks)
        clean = [b for b in img_blocks if b.is_clean]
        noisy = [b for b in img_blocks if not b.is_clean]

        horiz_heights = sorted(b.height for b in clean if b.has_valid_bbox and not b.is_vertical)
        if not horiz_heights:
            med_h = 14.0
        elif len(horiz_heights) == 2:
            # Sparse 2-block hero image (e.g. brand wordmark + small stamp): avoid picking max height as median
            med_h = horiz_heights[0] if horiz_heights[1] >= 1.5 * horiz_heights[0] else 0.5 * (horiz_heights[0] + horiz_heights[1])
        elif len(horiz_heights) % 2 == 0:
            mid = len(horiz_heights) // 2
            med_h = 0.5 * (horiz_heights[mid - 1] + horiz_heights[mid])
        else:
            med_h = horiz_heights[len(horiz_heights) // 2]
        est_w = max((b.x2 for b in clean if b.has_valid_bbox), default=0.0)
        est_h = max((b.y2 for b in clean if b.has_valid_bbox), default=0.0)

        lines = _build_lines_for_image(img_id, clean, med_h, est_w, line_idx)
        line_idx += len(lines)
        _propagate_nutrition_context(lines)
        _propagate_ingredients_context(lines)
        _propagate_non_title_context(lines)

        paragraphs = _build_paragraphs_for_image(img_id, lines, med_h, para_idx)
        para_idx += len(paragraphs)

        nutrition_lines = [ln for ln in lines if ln.is_nutrition]

        images[img_id] = ImageDocument(
            source_image_id=img_id,
            all_blocks=img_blocks,
            clean_blocks=clean,
            noisy_blocks=noisy,
            lines=lines,
            paragraphs=paragraphs,
            nutrition_lines=nutrition_lines,
            median_line_height=med_h,
            estimated_width=est_w,
            estimated_height=est_h,
        )
        all_clean.extend(clean)
        all_noisy.extend(noisy)
        all_lines.extend(lines)
        all_paragraphs.extend(paragraphs)

    return StructuredDocument(
        all_blocks=all_blocks,
        clean_blocks=all_clean,
        noisy_blocks=all_noisy,
        lines=all_lines,
        paragraphs=all_paragraphs,
        images=images,
    )

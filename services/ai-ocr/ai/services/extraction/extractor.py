from typing import List, Dict, Any, Optional, Tuple
import re

from schemas.base import Declaration
from services.extraction.arbitration import Candidate, arbitrate_candidates
from services.extraction.document import (
    NUTRITION_KEYWORD_RE,
    ImageDocument,
    OCRBlock,
    TextLine,
    TextParagraph,
    build_structured_document,
    union_bboxes,
)
from services.extraction.lexicon import (
    detect_leading_label,
    get_field_label_matches,
    has_field_label,
    is_consumer_sublabel,
    is_non_declaration_label,
)
from services.extraction.normalizer import normalize_ocr_text
from services.extraction.parsers.date_parser import (
    _extract_date_tokens,
    date_label_meaning,
    has_valid_date_token,
    is_contact_or_phone_context,
    is_date_reliable,
    is_referential_date_prose,
    joined_stamp_dates,
    parse_date_detailed,
)
from services.extraction.column_table import holds_amount, read_table
from services.extraction.parsers.entity_parser import (
    ENTITY_ALIASES,
    _DOMESTIC_INDIA_RE,
    can_continue_entity_name,
    ends_with_corporate_suffix,
    extract_entity_address,
    extract_postal_address,
    has_corporate_indicator,
    has_entity_alias,
    is_valid_entity_value,
    parse_entity_detailed,
)
from services.extraction.parsers.general_parser import (
    extract_contacts_from_text,
    format_canonical_consumer_care,
    parse_general_detailed,
    parse_structured_consumer_care,
)
from services.extraction.parsers.mrp_parser import parse_mrp_detailed, price_contexts
from services.extraction.parsers.product_name_parser import (
    find_generic_name_below,
    find_generic_name_title,
    has_product_noun,
    _PRODUCT_CATEGORY_NOUN_RE,
    _clean_product_title,
    _is_short_hero_logo_token,
    extract_product_name_candidates,
)
from services.extraction.parsers.quantity_parser import quantity_for_comparison
from services.extraction.parsers.quantity_parser import parse_quantity_detailed

_STANDALONE_DATE_RE = re.compile(
    r"(?:\b\d{1,2}[-/]\d{2,4}\b|^\s*(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*[\s.\-/]*\d{2,4}\s*$)",
    re.IGNORECASE,
)

_POSTAL_OR_POBOX_RE = re.compile(
    r"\b(?:p\.?\s*o\.?\s*box|postal(?:\s+code)?|pin\s*code|zip\s*code|"
    r"road|rd\.?|street|st\.?|avenue|ave\.?|lane|sector|block|plot|park|plaza|tower|floor|"
    r"nagar|india|u\.?a\.?e\.?|dubai|uk|london|sweden|germany|france)\b|\b(?:se|nl|de|fr)-\s*\d{3,6}\b|\b\d{5,6}\b",
    re.IGNORECASE,
)

_CODING_POINTER_RE = re.compile(
    r"\b(?:see|refer|printed|stamped|check|look|indicated|mentioned)\b.{0,40}\b"
    r"(?:top|bottom|base|cap|lid|neck|crimp|flap|panel|side|pack|coding\s*area|hereon|below|above|tube|bottle|jar|sachet|pouch)\b"
    r"|\bsee\s+o[np]\b|\bcoding\s*area\b",
    re.IGNORECASE,
)

_DATE_PROSE_EXCLUDE_RE = re.compile(
    r"\b(?:complaints?|queries|feedback|grievances|quote|mention|write\s+to|contact\s+us|call\s+us)\b",
    re.IGNORECASE,
)

_CODED_UNIT_PTR_RE = re.compile(
    r"\b(?:mfg\.?|manufacturing|packed|pkg\.?)\s+unit\s+(?:address|code|name)\b"
    r"|\b(?:first|last|1st)\s+(?:letter|character|alphabet)\s+of\s+(?:batch|lot|coding)\b"
    r"|\bcharacters?\s+(?:preceding|following)\s+(?:date\s+of\s+manufacture|mfd|mfg|batch|lot)\b"
    r"|\bread\s+(?:the\s+)?(?:first|last\s+|1st\s+)?character\(s\)",
    re.IGNORECASE,
)

_UNIT_ENTRY_RE = re.compile(
    r"^\s*(?:(?:and\s+)?refer\s+here\s*[:\-]?\s*|following\s+\S+\s*[:\-]\s*|"
    r"(?:manufactured|mfd\.?|packed|pkd\.?)(?:\s+and\s+packed)?\s+by\s*[:\-]?\s*)?"
    r"(?:\(([A-Za-z0-9]{1,4})\)|([A-Za-z0-9]{1,3})\s*(?:[):\]\-]|\.(?=\s)))\s*(.+)$",
    re.IGNORECASE,
)

_CODED_ENTRY_PREFIX_RE = re.compile(
    r"^\s*(?:following\s+\S+\s*[:\-]\s*)?(?:\([A-Za-z0-9]{1,4}\)|[A-Za-z0-9]{1,2}\s*[):\]\-])\s*",
    re.IGNORECASE,
)

_SYMBOL_DATE_PTR_RE = re.compile(
    r"(?:\(\s*[#*@MU]+\s*\)\s*(?:mfd|mfg|pkd|exp(?:iry)?)\b|"
    r"\b(?:mfd|mfg|pkd|exp(?:iry)?)\b\s*\.?(?:\s*(?:date|dt\.?))?\s*(?:\(\s*[#*@() ]*\s*\)|\*|(?<=\.)\s*[#@*]))",
    re.IGNORECASE,
)

_NUTRITION_LINE_UNIT_RE = re.compile(
    r"\b(?:mg|mcg|µg|kcal|kj|protein|fat|carb\w*|sugar|sodium|calcium|fiber|fibre)\b",
    re.IGNORECASE,
)

_REGIONAL_CONTACT_PREFIX_RE = re.compile(
    r"^\s*\((?:UK|ROI|US|USA|EU|AU|NZ|CA|IE|FR|DE|UAE|GCC)\)\s*[A-Za-z]",
)

_TOLL_FREE_PREFIX_RE = re.compile(
    r"^(?:0?800\d{6,8}|1800\d{6,8}|1860\d{6,8}|(?:0?800|1[\s-]?8(?:00|88|77|66|55|44)|1800|1860|0808|1300)\b)",
)

_USP_RATE_LINE_RE = re.compile(
    r"(?:unit\s+sale(?:\s+price)?|usp|price\s*(?:\([^)]*\))?\s*per\s+\S+)\s*[:.\-]?\s*(?:₹|rs\.?|r\.?\s*s\.?|inr)?\s*(\d+(?:\.\d{1,3})?)\s*(?:/|\s*per\s*)(mg|ml|g|gm|gms|kg|l|ltr)\b",
    re.IGNORECASE,
)

_CARE_WINDOW_NOISE_RE = re.compile(
    r"(?:\b(?:h[iu]l\s+)?regn\.?\s*n[o0]\.?|\beda\s+nn\b|\bcosmrec|\b(?:batch|lot)\s*(?:no\.?)?|\brda\b|\bkcal\b|\bmcg\b|\bminimum\s+thickness\b|\d+(?:\.\d+)?%)",
    re.IGNORECASE,
)

_UNLABELED_CORP_SUFFIX_RE = re.compile(
    r"\b(?:AB|KGaA|SAS|SBF|Sdn\.?\s*Bhd\.?|Sp\.?\s*z\.?\s*o\.?o\.?|GmbH|LLC|L\.L\.C\.|"
    r"Pvt\.?\s*Ltd\.?|Pyt\.?\s*Ltd\.?|Private\s+Limited|Pte\.?\s*Ltd\.?|"
    r"Pty\.?\s*Ltd\.?|Ltd\.?|Limited|Inc\.?|Corp\.?|Corporation|B\.?V\.?|S\.?A\.?S?|S\.?B\.?F\.?)\b"
)

_UNLABELED_CORP_SUFFIX_CI_RE = re.compile(
    r"\b(?:Sdn\.?\s*Bhd\.?|Sp\.?\s*z\.?\s*o\.?o\.?|GmbH|LLC|L\.L\.C\.|"
    r"Pvt\.?\s*Ltd\.?|Pyt\.?\s*Ltd\.?|Private\s+Limited|Pte\.?\s*Ltd\.?|"
    r"Pty\.?\s*Ltd\.?|Ltd\.?|Limited|Inc\.?|Corp\.?|Corporation|B\.?V\.?|S\.?A\.?)\b",
    re.IGNORECASE,
)

_PKG_PRINTER_RE = re.compile(
    r"\b(?:pkg|packaging|pouch|laminate|carton|box|wrapper|label)\s*\.?\s*(?:mtrl|material|matl)\.?\s*(?:mfd|manufactured|printed)\b",
    re.IGNORECASE,
)

_BRAND_NON_TITLE_WORDS = frozenset({
    "new", "best", "free", "pack", "value", "with", "for", "the", "and",
    "save", "off", "extra", "more", "plus", "only", "net", "mrp", "buy",
})


def is_spatially_close(bbox1, bbox2):
    if not bbox1 or not bbox2:
        return True

    x1_min, y1_min, x1_max, y1_max = bbox1
    x2_min, y2_min, x2_max, y2_max = bbox2
    w1, h1 = max(1.0, x1_max - x1_min), max(1.0, y1_max - y1_min)
    w2, h2 = max(1.0, x2_max - x2_min), max(1.0, y2_max - y2_min)

    # Rotated vertical text pairing (both blocks tall & narrow, e.g. 90-degree rotated tables)
    if h1 > 1.3 * w1 and h2 > 1.3 * w2:
        cx1, cx2 = 0.5 * (x1_min + x1_max), 0.5 * (x2_min + x2_max)
        col_w = max(w1, w2, 20.0)
        same_vert_line = (
            abs(cx1 - cx2) <= 1.5 * col_w
            and (-0.35 * min(w1, w2) <= (y2_min - y1_max) <= 450.0 or -0.35 * min(w1, w2) <= (y1_min - y2_max) <= 450.0)
        )
        next_vert_line = (
            (min(y1_max, y2_max) - max(y1_min, y2_min) > 0 or abs(y1_min - y2_min) <= 90.0)
            and -2.2 * col_w <= (x2_min - x1_min) <= 2.2 * col_w
        )
        if same_vert_line or next_vert_line:
            return True

    min_h = min(h1, h2)
    max_h = max(h1, h2)
    vertical_diff = y2_min - y1_max
    neg_tol = -max(15.0, 0.48 * min_h)
    pos_tol = max(80.0, 0.9 * max_h)
    is_below = neg_tol <= vertical_diff <= pos_tol

    cy1 = 0.5 * (y1_min + y1_max)
    cy2 = 0.5 * (y2_min + y2_max)
    y_overlap = min(y1_max, y2_max) - max(y1_min, y2_min)
    same_row_overlap = y_overlap >= 0.35 * min_h and abs(cy1 - cy2) <= max(30.0, 0.45 * max_h)
    is_same_line = (abs(y1_min - y2_min) < max(30.0, 0.4 * max_h) or same_row_overlap) and -15 < (x2_min - x1_max) < 350
    is_next_line_aligned = is_below and -60 < (x2_min - x1_min) < 380

    return is_same_line or is_next_line_aligned


def _blocks_can_pair(block1: Dict[str, Any], block2: Dict[str, Any]) -> bool:
    """Only allow spatial pairing between blocks from the same source image."""
    img1 = block1.get("source_image_id") or None
    img2 = block2.get("source_image_id") or None
    if (img1 is not None or img2 is not None) and img1 != img2:
        return False
    return is_spatially_close(block1.get("bbox"), block2.get("bbox"))


def _spatial_pair_distance(bbox1, bbox2) -> float:
    """Measure deterministic reading-order distance between label and candidate boxes."""
    if not bbox1 or not bbox2:
        return 0.0
    x1_min, y1_min, x1_max, y1_max = bbox1
    x2_min, y2_min, _, y2_max = bbox2

    vertical_overlap = min(y1_max, y2_max) - max(y1_min, y2_min)
    is_same_line = vertical_overlap > 4 and abs(y1_min - y2_min) < 30 and -15 < (x2_min - x1_max) < 300
    if is_same_line:
        return max(0.0, float(x2_min - x1_max)) + 2.0 * abs(float(y1_min - y2_min))
    return 2.0 * max(0.0, float(y2_min - y1_max)) + abs(float(x2_min - x1_min))


def _block_char_spans_in_line(line: TextLine) -> List[Tuple[OCRBlock, int, int]]:
    spans: List[Tuple[OCRBlock, int, int]] = []
    pos = 0
    for blk in line.blocks:
        t = blk.text or ""
        if not t:
            continue
        start = line.text.find(t, pos)
        if start == -1:
            start = pos
        end = start + len(t)
        spans.append((blk, start, end))
        pos = end
    return spans


def _block_char_spans_in_paragraph(para: TextParagraph) -> List[Tuple[OCRBlock, int, int]]:
    spans: List[Tuple[OCRBlock, int, int]] = []
    pos = 0
    for ln in para.lines:
        for blk in ln.blocks:
            t = blk.text or ""
            if not t:
                continue
            start = para.text.find(t, pos)
            if start == -1:
                start = pos
            end = start + len(t)
            spans.append((blk, start, end))
            pos = end
    return spans


def _attribute_blocks_by_offset(
    spans: List[Tuple[OCRBlock, int, int]],
    val_start: int,
    val_end: int,
) -> Tuple[List[OCRBlock], Optional[List[float]], float]:
    """Return overlapping constituent blocks, merged bbox, and min confidence for a char span."""
    matched: List[OCRBlock] = [
        blk for blk, bs, be in spans
        if not (be <= val_start or bs >= val_end)
    ]
    if not matched:
        all_blks = [blk for blk, _, _ in spans]
        matched = all_blks
    bbox = union_bboxes([b.bbox for b in matched])
    conf = min((b.confidence for b in matched), default=0.0)
    return matched, bbox, conf


def _find_value_span_in_text(
    full_text: str,
    raw_value: Optional[str],
    after_pos: int = 0,
) -> Optional[Tuple[int, int]]:
    """Locate *raw_value* (even across newlines/spaces) inside *full_text* after *after_pos*."""
    if not full_text or not raw_value:
        return None
    direct = full_text.find(raw_value, after_pos)
    if direct != -1:
        return direct, direct + len(raw_value)
    tokens = [re.escape(tok) for tok in raw_value.split() if tok]
    if not tokens:
        return None
    flex_re = re.compile(r"\s+".join(tokens), re.IGNORECASE)
    m = flex_re.search(full_text, after_pos)
    if m:
        return m.start(), m.end()
    return None


def _can_follow_multiline_block(
    prev_blk: OCRBlock,
    cand_blk: OCRBlock,
) -> bool:
    if prev_blk.source_image_id != cand_blk.source_image_id:
        return False
    pb = prev_blk.bbox
    cb = cand_blk.bbox
    if not pb or not cb:
        return False
    pb_w, pb_h = max(1.0, pb[2] - pb[0]), max(1.0, pb[3] - pb[1])
    cb_w, cb_h = max(1.0, cb[2] - cb[0]), max(1.0, cb[3] - cb[1])
    min_h = min(pb_h, cb_h)
    max_h = max(pb_h, cb_h)
    vertical_diff = cb[1] - pb[3]
    horiz_diff = cb[0] - pb[0]
    x_ov = min(pb[2], cb[2]) - max(pb[0], cb[0])
    pb_cx = 0.5 * (pb[0] + pb[2])
    cb_cx = 0.5 * (cb[0] + cb[2])
    same_col_centered = x_ov >= 0.5 * min(pb_w, cb_w) and abs(cb_cx - pb_cx) <= 0.6 * max(pb_w, cb_w)
    next_line_ok = (
        -max(12.0, 0.50 * min_h) <= vertical_diff <= max(40.0, 1.4 * max_h)
        and (-45 < horiz_diff < 120 or same_col_centered)
    )
    same_row_cont_ok = (
        abs(cb[1] - pb[1]) <= 0.45 * min_h
        and cb[0] > pb[0]
        and -0.5 * min_h <= (cb[0] - pb[2]) <= 180.0
    )
    return next_line_ok or same_row_cont_ok


def _collect_same_image_entity_pairs(
    img_doc: ImageDocument,
    ent_type: str,
    explicit_seen: List[bool],
) -> List[Candidate]:
    candidates: List[Candidate] = []
    blocks = img_doc.clean_blocks

    for label_blk in blocks:
        if not has_entity_alias(label_blk.norm_text, ent_type):
            continue
        if _CODED_UNIT_PTR_RE.search(label_blk.text):
            explicit_seen[0] = True
            continue
        inline_res = parse_entity_detailed(label_blk.text, label_blk.norm_text, ent_type)
        if inline_res.get("reason") == "domestic_distributor_excluded":
            continue
        explicit_seen[0] = True
        tier = "medium" if any(
            t in label_blk.norm_text for t in ("marketed by", "mktd by", "mktd. by", "distributed by")
        ) else "strong"

        # Standalone label block -> pair with nearby value block(s) in SAME image
        if inline_res["status"] != "FOUND":
            best_pair: Optional[Tuple[Tuple[int, int, float, int], str, str, List[OCRBlock], float]] = None
            for cand in blocks:
                if cand.block_idx == label_blk.block_idx:
                    continue
                if not _blocks_can_pair(label_blk.raw_block, cand.raw_block):
                    continue
                if any(has_entity_alias(cand.norm_text, other) for other in ENTITY_ALIASES):
                    continue
                if detect_leading_label(cand.text) is not None or is_non_declaration_label(cand.text) is not None:
                    continue
                if not is_valid_entity_value(cand.text):
                    continue

                synthetic = f"{label_blk.text.strip()} {cand.text.strip()}"
                res = parse_entity_detailed(synthetic, normalize_ocr_text(synthetic), ent_type)
                if res.get("reason") == "domestic_distributor_excluded":
                    continue
                if res["status"] != "FOUND" or not res["normalized_value"]:
                    continue

                # Accumulate aligned continuation lines within SAME image
                used_blks = [cand]
                acc_raw = res["raw_value"] or cand.text.strip()
                prev = cand
                while not ends_with_corporate_suffix(acc_raw):
                    nxt_best: Optional[Tuple[float, OCRBlock, str]] = None
                    for nxt in blocks:
                        if nxt.block_idx == label_blk.block_idx or nxt in used_blks:
                            continue
                        if not _can_follow_multiline_block(prev, nxt):
                            continue
                        if can_continue_entity_name(acc_raw, nxt.text):
                            joined = f"{acc_raw}, {nxt.text.strip()}" if acc_raw.rstrip().endswith(",") else f"{acc_raw} {nxt.text.strip()}"
                            cand_norm_syn = f"{label_blk.text.strip()} {joined}"
                            nxt_res = parse_entity_detailed(cand_norm_syn, normalize_ocr_text(cand_norm_syn), ent_type)
                            if nxt_res["status"] == "FOUND" and nxt_res["raw_value"]:
                                d_step = _spatial_pair_distance(prev.bbox, nxt.bbox)
                                if nxt_best is None or d_step < nxt_best[0]:
                                    nxt_best = (d_step, nxt, nxt_res["raw_value"])
                    if nxt_best is None:
                        break
                    _, nxt_blk, new_val = nxt_best
                    used_blks.append(nxt_blk)
                    acc_raw = new_val
                    prev = nxt_blk

                val_norm = acc_raw.title() if acc_raw.islower() or acc_raw.isupper() else acc_raw
                dist = _spatial_pair_distance(label_blk.bbox, cand.bbox)
                # Keep full ranking parity (suffix > corp indicator > closer distance)
                rank_key = (
                    1 if ends_with_corporate_suffix(val_norm) else 0,
                    1 if has_corporate_indicator(val_norm) else 0,
                    -round(dist, 2),
                    -cand.block_idx,
                )
                if best_pair is None or rank_key > best_pair[0]:
                    best_pair = (rank_key, acc_raw, val_norm, used_blks, dist)

            if best_pair is not None:
                _, raw_v, norm_v, val_blks, dist = best_pair
                comp = 1.9 if ends_with_corporate_suffix(norm_v) else (1.5 if has_corporate_indicator(norm_v) else 1.0)
                candidates.append(
                    Candidate(
                        field_name=ent_type,
                        raw_value=raw_v,
                        normalized_value=norm_v,
                        confidence=min(b.confidence for b in val_blks),
                        source_image_id=img_doc.source_image_id,
                        bounding_box=union_bboxes([b.bbox for b in val_blks]),
                        source_text=f"{label_blk.text} | {' '.join(b.text for b in val_blks)}",
                        source_block_indices=[b.block_idx for b in val_blks],
                        label_tier=tier,
                        semantic_role="paired",
                        completeness_score=comp,
                        spatial_distance=dist,
                        source_kind="pair",
                        reason=f"spatial_entity_pair({ent_type})",
                    )
                )
            else:
                # Preserve provenance on label block when entity has no valid value in same image
                candidates.append(
                    Candidate(
                        field_name=ent_type,
                        raw_value=None,
                        normalized_value=None,
                        confidence=label_blk.confidence,
                        source_image_id=img_doc.source_image_id,
                        bounding_box=label_blk.bbox,
                        source_text=label_blk.text,
                        source_block_indices=[label_blk.block_idx],
                        label_tier=tier,
                        semantic_role="primary",
                        status_hint="UNCERTAIN",
                        reason=f"dangling_entity_label({ent_type})",
                    )
                )
        elif not ends_with_corporate_suffix(inline_res["normalized_value"] or ""):
            # Partial inline company name + vertical or horizontal continuation block (same image)
            acc = str(inline_res["raw_value"])
            if "," not in label_blk.text.split(":")[-1]:
                used = [label_blk]
                prev = label_blk
                ordered_cands = sorted(
                    blocks,
                    key=lambda c: (0 if (c.bbox and prev.bbox and c.bbox[1] >= prev.bbox[1] + 0.3 * prev.height) else 1, c.block_idx),
                )
                best_cont: Optional[Tuple[float, int, Candidate]] = None
                for cand in ordered_cands:
                    if cand.block_idx == label_blk.block_idx or cand in used:
                        continue
                    if not _can_follow_multiline_block(prev, cand):
                        continue
                    if detect_leading_label(cand.text) or any(has_entity_alias(cand.norm_text, o) for o in ENTITY_ALIASES):
                        continue
                    is_horiz_step = (
                        cand.bbox and prev.bbox
                        and abs(cand.bbox[1] - prev.bbox[1]) <= 0.45 * min(prev.height, cand.height)
                        and cand.bbox[0] > prev.bbox[0]
                    )
                    if is_horiz_step and cand.bbox:
                        has_col_owner = any(
                            other.block_idx != label_blk.block_idx
                            and other.bbox
                            and any(has_entity_alias(other.norm_text, o) for o in ENTITY_ALIASES)
                            and (min(other.bbox[2], cand.bbox[2]) - max(other.bbox[0], cand.bbox[0])) >= 0.3 * min(other.width, cand.width)
                            and -15 <= (cand.bbox[1] - other.bbox[3]) <= max(35.0, 1.5 * other.height)
                            for other in blocks
                        )
                        if has_col_owner:
                            continue
                    if can_continue_entity_name(acc, cand.text):
                        lbl_base = label_blk.text.strip()
                        cand_str = cand.text.strip()
                        if is_horiz_step and prev.bbox and cand.bbox and cand.bbox[0] < prev.bbox[2]:
                            ov_m = re.search(r"\s([A-Za-z])$", lbl_base)
                            if ov_m and cand_str.lower().startswith(ov_m.group(1).lower()) and len(cand_str) >= 2:
                                lbl_base = lbl_base[:-2].rstrip()
                        combined = f"{lbl_base}, {cand_str}" if lbl_base.rstrip().endswith(",") else f"{lbl_base} {cand_str}"
                        cont_res = parse_entity_detailed(combined, normalize_ocr_text(combined), ent_type)
                        if cont_res["status"] == "FOUND" and cont_res["normalized_value"]:
                            norm_v = str(cont_res["normalized_value"])
                            comp = 1.9 if ends_with_corporate_suffix(norm_v) else (1.5 if has_corporate_indicator(norm_v) else 1.0)
                            rank = (comp, 1 if not is_horiz_step else 0)
                            cand_obj = Candidate(
                                field_name=ent_type,
                                raw_value=cont_res["raw_value"],
                                normalized_value=norm_v,
                                confidence=min(label_blk.confidence, cand.confidence),
                                source_image_id=img_doc.source_image_id,
                                bounding_box=union_bboxes([label_blk.bbox, cand.bbox]),
                                source_text=f"{label_blk.text} | {cand.text}",
                                source_block_indices=[label_blk.block_idx, cand.block_idx],
                                label_tier=cont_res["label_tier"],
                                semantic_role="primary",
                                completeness_score=comp,
                                source_kind="pair",
                                reason=f"inline_plus_continuation({ent_type})",
                            )
                            if best_cont is None or rank > best_cont[:2]:
                                best_cont = (comp, 1 if not is_horiz_step else 0, cand_obj)
                if best_cont is not None:
                    candidates.append(best_cont[2])

    return candidates


def _estimate_value_sub_bbox(
    blk: OCRBlock,
    val_text: Optional[str],
    after_pos: int = 0,
) -> Optional[List[float]]:
    """Estimate character-proportional value sub-bbox within a single horizontal OCR block."""
    if not blk.bbox or not blk.text or not val_text or blk.is_vertical:
        return blk.bbox
    full = blk.text
    pos = full.find(val_text, after_pos)
    if pos == -1:
        m = re.search(re.escape(val_text), full[after_pos:], re.IGNORECASE)
        if not m:
            return blk.bbox
        pos = after_pos + m.start()
    end = pos + len(val_text)
    total_len = max(len(full), 1)
    x1, y1, x2, y2 = blk.bbox
    width = x2 - x1
    if width <= 0:
        return blk.bbox
    sub_x1 = round(x1 + (pos / total_len) * width, 2)
    sub_x2 = round(x1 + (end / total_len) * width, 2)
    return [sub_x1, y1, max(sub_x1 + 1.0, sub_x2), y2]


def _trim_entity_trailing_address_bbox(
    matched_blks: List[OCRBlock],
    raw_value: Optional[str],
) -> Tuple[Optional[List[float]], Optional[List[float]]]:
    """Return (display_bbox, tight_value_bbox); trims trailing address on single-block entity spans."""
    full_bbox = union_bboxes([b.bbox for b in matched_blks])
    if len(matched_blks) != 1 or not raw_value or not matched_blks[0].bbox or matched_blks[0].is_vertical:
        return full_bbox, full_bbox

    blk = matched_blks[0]
    val_sub = _estimate_value_sub_bbox(blk, raw_value)
    pos = blk.text.lower().find(raw_value.lower())
    if pos == -1:
        return full_bbox, val_sub
    trailing_chars = len(blk.text) - (pos + len(raw_value))
    # Trim unrelated trailing address text (e.g. ", F-2109, RIICO Ind" or " #019, 9th Floor")
    if trailing_chars >= 8 and val_sub is not None:
        display_bbox = [blk.bbox[0], blk.bbox[1], val_sub[2], blk.bbox[3]]
        return display_bbox, val_sub
    return full_bbox, val_sub


def _effective_label_y_band(
    label_blk: OCRBlock,
    blocks: List[OCRBlock],
) -> Tuple[float, float]:
    """Extend a label's vertical band across small caption lines directly below it (e.g. '(incl. of all taxes)')."""
    if not label_blk.bbox:
        return (0.0, 0.0)
    y1, y2 = label_blk.y1, label_blk.y2
    lbl_h = max(label_blk.height, 8.0)
    # Sort blocks top-to-bottom below label in same narrow label column
    below = sorted(
        (b for b in blocks if b.block_idx != label_blk.block_idx and b.bbox and not b.is_vertical and b.y1 >= y1),
        key=lambda b: b.y1,
    )
    for b in below:
        if b.y1 - y2 > max(1.8 * lbl_h, 24.0):
            break
        if abs(b.x1 - label_blk.x1) > max(3.5 * lbl_h, 60.0):
            continue
        if b.height > 1.15 * lbl_h:
            continue
        if detect_leading_label(b.text) is not None and "taxes" not in b.text.lower():
            break
        if is_non_declaration_label(b.text) is not None:
            break
        if re.search(r"\d{2,}", b.text):
            break
        bt = b.text.strip()
        if not (bt.startswith("(") or "tax" in bt.lower() or "rs" in bt.lower() or len(bt) <= 20):
            break
        y2 = max(y2, b.y2)
    return (y1, y2)


def _belongs_to_closer_other_label(
    label_blk: OCRBlock,
    cand_blk: OCRBlock,
    field_name: str,
    blocks: List[OCRBlock],
    eff_y1: float,
    eff_y2: float,
) -> bool:
    """Return True if another label in the same column sits closer vertically to *cand_blk*."""
    if not (label_blk.bbox and cand_blk.bbox):
        return False
    lbl_cy = 0.5 * (eff_y1 + eff_y2)
    dist_to_self = abs(cand_blk.cy - lbl_cy)
    col_tol = max(3.0 * max(label_blk.height, 10.0), 45.0)

    for other in blocks:
        if other.block_idx in {label_blk.block_idx, cand_blk.block_idx} or not other.bbox or other.is_vertical:
            continue
        if abs(other.x1 - label_blk.x1) > col_tol:
            continue
        # Other must lie vertically between label_blk and cand_blk (or right alongside cand_blk)
        if not (min(eff_y1, cand_blk.y1) - 4.0 <= other.cy <= max(eff_y2, cand_blk.y2) + 8.0):
            continue
        other_lead = detect_leading_label(other.text)
        other_non = is_non_declaration_label(other.text)
        other_low = other.text.strip().lower().rstrip(":")
        is_decimal_price_cand = bool(
            field_name == "MRP"
            and re.fullmatch(r"\s*(?:₹|rs\.?|inr)?\s*\d{2,5}\.\d{2}\s*(?:/-|\*)?\s*", cand_blk.text.strip(), re.IGNORECASE)
        )
        is_competing_label = (
            (
                other_lead is not None
                and other_lead.field != field_name
                and not (is_decimal_price_cand and other_lead.field in {"MANUFACTURING_DATE", "EXPIRY_DATE"})
            )
            or (
                other_non in {"UNIT_SALE_PRICE", "BATCH_LOT", "LICENSE", "PRODUCT_MODEL", "SERIAL_SKU"}
                and not (is_decimal_price_cand and other_non == "BATCH_LOT")
            )
            or (field_name == "MRP" and other_low in {"price", "unit sale", "unit price"})
        )
        if not is_competing_label:
            continue
        dist_to_other = abs(cand_blk.cy - other.cy)
        if dist_to_other + 2.0 < dist_to_self:
            return True
    return False


_SPLIT_DATE_LABEL_TOKENS = {
    "MANUFACTURING_DATE": {("mfg", "date"), ("mfd", "date"), ("pkd", "date"), ("prod", "date"), ("production", "date")},
    "EXPIRY_DATE": {("use", "before"), ("use", "by"), ("best", "before"), ("exp", "date"), ("expiry", "date")},
}


def _collect_scalar_spatial_pairs(
    img_doc: ImageDocument,
    field_name: str,
    parser_fn,
    *,
    non_mrp_amounts: Optional[set[Tuple[int, float]]] = None,
) -> List[Candidate]:
    candidates: List[Candidate] = []
    blocks = img_doc.clean_blocks

    # Synthetic label descriptors: (pseudo_text, bbox, block_idx, raw_block, height, cy, x1, x2)
    label_specs: List[Tuple[str, Any, int, Dict[str, Any], float, float, float, float]] = []
    for label_blk in blocks:
        norm_lbl_txt = re.sub(r"\bexpry\b", "Expiry", label_blk.text, flags=re.IGNORECASE)
        if has_field_label(norm_lbl_txt, field_name) and label_blk.bbox:
            label_specs.append((
                norm_lbl_txt,
                label_blk.bbox,
                label_blk.block_idx,
                label_blk.raw_block,
                label_blk.height,
                label_blk.cy,
                label_blk.x1,
                label_blk.x2,
            ))

    # Merge vertically stacked split date labels ("USE" + "BEFORE", "BEST" + "BEFORE", "EXP" + "DATE")
    if field_name in _SPLIT_DATE_LABEL_TOKENS:
        split_pairs = _SPLIT_DATE_LABEL_TOKENS[field_name]
        for bi in range(len(blocks) - 1):
            b1 = blocks[bi]
            if not b1.bbox or b1.is_vertical:
                continue
            w1 = re.sub(r"[^a-z]", "", b1.text.lower())
            if not any(w1 == a for a, _ in split_pairs):
                continue
            for bj in range(bi + 1, min(len(blocks), bi + 5)):
                b2 = blocks[bj]
                if not b2.bbox or b2.is_vertical:
                    continue
                w2 = re.sub(r"[^a-z]", "", b2.text.lower())
                if (w1, w2) not in split_pairs:
                    continue
                lh_s = max(b1.height, b2.height, 12.0)
                dy_s = b2.y1 - b1.y2
                if -0.2 * lh_s <= dy_s <= 1.2 * lh_s and abs(b2.x1 - b1.x1) <= max(2.5 * lh_s, 45.0):
                    u_box = union_bboxes([b1.bbox, b2.bbox])
                    merged_txt = f"{b1.text.strip()} {b2.text.strip()}"
                    if u_box:
                        label_specs.append((
                            merged_txt,
                            u_box,
                            b2.block_idx,
                            {"source_image_id": img_doc.source_image_id, "bbox": u_box},
                            u_box[3] - u_box[1],
                            0.5 * (u_box[1] + u_box[3]),
                            u_box[0],
                            u_box[2],
                        ))
                    break

    for lbl_txt, lbl_bbox, lbl_idx, lbl_raw, lbl_h, lbl_cy, lbl_x1, lbl_x2 in label_specs:
        # Construct lightweight wrapper matching expected attributes for _effective_label_y_band / _belongs_to_closer_other_label
        label_blk = OCRBlock(
            block_idx=lbl_idx,
            text=lbl_txt,
            norm_text=normalize_ocr_text(lbl_txt),
            confidence=1.0,
            source_image_id=img_doc.source_image_id,
            bbox=lbl_bbox,
            has_valid_bbox=True,
            x1=lbl_bbox[0],
            y1=lbl_bbox[1],
            x2=lbl_bbox[2],
            y2=lbl_bbox[3],
            width=lbl_bbox[2] - lbl_bbox[0],
            height=lbl_h,
            cx=0.5 * (lbl_bbox[0] + lbl_bbox[2]),
            cy=lbl_cy,
            is_vertical=False,
            raw_block=lbl_raw,
        )
        if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"} and (
            is_referential_date_prose(label_blk.text)
            or has_field_label(label_blk.text, "CONSUMER_CARE")
            or is_contact_or_phone_context(label_blk.text)
        ):
            continue

        own_res = (
            parser_fn(label_blk.text, label_blk.norm_text, field_name)
            if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE", "COUNTRY_OF_ORIGIN", "CONSUMER_CARE"}
            else parser_fn(label_blk.text, label_blk.norm_text)
        )
        if own_res["status"] == "FOUND":
            continue

        if field_name == "MRP":
            if detect_leading_label(label_blk.text) and detect_leading_label(label_blk.text).field != "MRP":
                continue

        eff_y1, eff_y2 = _effective_label_y_band(label_blk, blocks)
        is_dual_date_lbl = (
            field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"}
            and has_field_label(label_blk.text, "MANUFACTURING_DATE")
            and has_field_label(label_blk.text, "EXPIRY_DATE")
        )
        dual_date_hits: List[Tuple[Candidate, str]] = []

        for cand in blocks:
            if cand.block_idx == label_blk.block_idx:
                continue
            cross_col_date_ok = False
            if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"} and label_blk.bbox and cand.bbox:
                lh_d = max(lbl_h, cand.height, 14.0)
                y_ov = min(lbl_bbox[3], cand.y2) - max(lbl_bbox[1], cand.y1)
                min_h_d = max(1.0, min(lbl_h, cand.height))
                x_gap_d = cand.x1 - lbl_x2
                x_dir_ok = (-15.0 <= x_gap_d <= 450.0) or (cand.cx > label_blk.cx and -220.0 <= x_gap_d <= 450.0)
                if (y_ov >= 0.30 * min_h_d or abs(cand.cy - lbl_cy) <= 1.2 * lh_d) and x_dir_ok:
                    cross_col_date_ok = True
            cross_row_mrp_ok = False
            if field_name == "MRP" and label_blk.bbox and cand.bbox and not cand.is_vertical:
                dy_m = cand.y1 - lbl_bbox[3]
                if -max(15.0, 0.35 * lbl_h) <= dy_m <= max(120.0, 1.8 * lbl_h):
                    if cand.x1 - lbl_x1 >= -40.0 and cand.x1 - lbl_x2 <= 450.0:
                        cross_row_mrp_ok = True
            if not cross_col_date_ok and not cross_row_mrp_ok and not _blocks_can_pair(label_blk.raw_block, cand.raw_block):
                continue

            # Do not steal a value row owned by a closer label (e.g. Unit Sale Price / Batch No.)
            if _belongs_to_closer_other_label(label_blk, cand, field_name, blocks, eff_y1, eff_y2):
                continue

            # Guard cross-contamination and fragmented bare digits during MRP pairing
            if field_name == "MRP":
                if parse_mrp_detailed(cand.text, cand.norm_text)["status"] != "MISSING":
                    continue
                if parse_quantity_detailed(cand.text, cand.norm_text)["status"] != "MISSING":
                    continue
                if (
                    parse_date_detailed(cand.text, cand.norm_text, "MANUFACTURING_DATE")["status"] != "MISSING"
                    or parse_date_detailed(cand.text, cand.norm_text, "EXPIRY_DATE")["status"] != "MISSING"
                ):
                    continue
                if _STANDALONE_DATE_RE.search(cand.text.strip()) or has_valid_date_token(cand.text.strip(), allow_relative=False):
                    continue
                if detect_leading_label(cand.text) is not None or is_non_declaration_label(cand.text) is not None:
                    continue
                cand_strip = cand.text.strip()
                cand_clean = cand_strip.rstrip(":.-/ ")
                # Reject isolated single-digit / bare currency-corrupt OCR fragments (e.g. '1', '2:' from '₹:')
                if re.fullmatch(r"\d", cand_clean) or (cand_strip.endswith(":") and re.fullmatch(r"\d{1,2}", cand_clean)):
                    continue
                has_curr_or_dec = ("." in cand_clean) or bool(re.search(r"(?:₹|rs\.?|r\.?\s*s\.?|inr|/-)", cand_strip, re.IGNORECASE))
                # Reject bare integers without currency/decimal when vertical, low-confidence, 4+ digits (e.g. lot/model codes '6001'), or poorly row-aligned
                if re.fullmatch(r"\d+", cand_clean) and not has_curr_or_dec:
                    if cand.is_vertical or cand.confidence < 0.85 or (len(cand_clean) >= 4 and cand.confidence < 0.90):
                        continue
                    if len(cand_clean) == 2 and cand.bbox and label_blk.bbox and not (eff_y1 - 4.0 <= cand.cy <= eff_y2 + 4.0):
                        continue
                    if len(cand_clean) >= 4 and cand.bbox and label_blk.bbox and not (eff_y1 - 6.0 <= cand.cy <= eff_y2 + 6.0):
                        continue
                # Require stronger row alignment for bare 2-digit integers with no currency/decimal
                if re.fullmatch(r"\d{2}", cand_strip) and cand.bbox and label_blk.bbox:
                    if not (eff_y1 - 4.0 <= cand.cy <= eff_y2 + 4.0):
                        continue

            if field_name == "NET_QUANTITY" and re.fullmatch(
                r"\s*\([^)]*\+[^)]*\b(?:free|extra)\b[^)]*\)\s*", cand.text.strip(), re.IGNORECASE
            ):
                continue

            if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE", "NET_QUANTITY", "COUNTRY_OF_ORIGIN", "CONSUMER_CARE"}:
                lead_cand = detect_leading_label(cand.text)
                if lead_cand is not None and lead_cand.field != field_name:
                    continue

            if field_name == "CONSUMER_CARE":
                if is_non_declaration_label(cand.text) is not None:
                    continue
                cand_contacts = extract_contacts_from_text(cand.text)
                has_contact = bool(
                    cand_contacts["phones"]
                    or cand_contacts["emails"]
                    or cand_contacts["urls"]
                    or is_consumer_sublabel(cand.text) is not None
                    or _POSTAL_OR_POBOX_RE.search(cand.text)
                    or has_corporate_indicator(cand.text)
                )
                if not has_contact:
                    continue

            cand_text_for_parse = cand.text.strip()
            if field_name == "EXPIRY_DATE":
                cand_text_for_parse = re.sub(r"\bmonth[uy]\b", "months", cand_text_for_parse, flags=re.IGNORECASE)

            if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"}:
                if (
                    is_consumer_sublabel(cand_text_for_parse) is not None
                    or has_field_label(cand_text_for_parse, "CONSUMER_CARE")
                    or is_contact_or_phone_context(cand_text_for_parse)
                    or not has_valid_date_token(cand_text_for_parse, allow_relative=(field_name == "EXPIRY_DATE"))
                ):
                    continue

            lbl_text_for_parse = label_blk.text.strip()
            if field_name == "EXPIRY_DATE":
                lbl_text_for_parse = re.sub(r"\bexpry\b", "Expiry", lbl_text_for_parse, flags=re.IGNORECASE)
            combined = f"{lbl_text_for_parse} {cand_text_for_parse}"
            comb_norm = normalize_ocr_text(combined)
            res = (
                parser_fn(combined, comb_norm, field_name)
                if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE", "COUNTRY_OF_ORIGIN", "CONSUMER_CARE"}
                else parser_fn(combined, comb_norm)
            )
            if field_name == "MRP" and (res["status"] != "FOUND" or res["normalized_value"] is None):
                syn_val: Optional[str] = None
                m_clean_p = re.match(
                    r"^\s*(?:₹|rs\.?|r\.?\s*s\.?|inr|@|[^\x00-\x7F])?\s*(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d{2,5}(?:\.\d{1,2})?)\s*(?:/-|\*)?\s*$",
                    cand_text_for_parse,
                    re.IGNORECASE,
                )
                if m_clean_p:
                    raw_n = re.sub(r"[\s,]+", "", m_clean_p.group(1))
                    has_curr_tok = bool(re.search(r"(?:₹|rs\.?|inr|/-)", cand_text_for_parse, re.IGNORECASE))
                    if "." in raw_n or has_curr_tok or (not raw_n.startswith("0") and len(raw_n) >= 2):
                        syn_val = m_clean_p.group(1)
                else:
                    m_wm_p = re.match(r"^[A-Z0-9]{3,}[A-Z](\d{2,5}\.\d{2})\s*(?:/-|\*)?\s*$", cand_text_for_parse)
                    if m_wm_p and cand.bbox and (eff_y1 - 4.0 <= cand.cy <= eff_y2 + max(90.0, 2.2 * lbl_h)):
                        syn_val = m_wm_p.group(1)
                if syn_val:
                    syn_txt = f"MRP: {syn_val}"
                    syn_res = parse_mrp_detailed(syn_txt, normalize_ocr_text(syn_txt))
                    if syn_res["status"] == "FOUND" and syn_res["normalized_value"] is not None:
                        res = dict(syn_res)
                        res["raw_value"] = syn_val
                        res["reason"] = "spatial_pair_synthetic(MRP)"

            if res["status"] != "FOUND" or res["normalized_value"] is None:
                continue

            if field_name == "MRP":
                if non_mrp_amounts and (cand.block_idx, res["normalized_value"]) in non_mrp_amounts:
                    continue
                num_m = re.search(r"(\d+(?:\.\d+)?)", str(res["raw_value"] or cand.text))
                if num_m:
                    tok = re.escape(num_m.group(1))
                    if re.search(
                        rf"(?<!\d){tok}\s*(?:/\d|-\d|mg|ml|g|gm|gms|kg|l|ltr|oz|tablets|capsules|tabs|caps|pack|pcs|unit|units|%|kcal)\b",
                        cand.text,
                        re.IGNORECASE,
                    ):
                        continue

            # Date reliability gating for paired dot-matrix/low-confidence dates
            status_hint = "FOUND"
            rev_status: Optional[str] = None
            reason = str(res.get("reason") or f"spatial_pair({field_name})") if str(res.get("reason", "")).startswith("spatial_pair") else f"spatial_pair({field_name})"
            if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"}:
                is_dm = bool(cand.raw_block.get("is_dot_matrix_recovery"))
                agree = int(cand.raw_block.get("variant_agreement", 1) or 1)
                ok_date, bad_reason = is_date_reliable(
                    str(res["normalized_value"]),
                    cand.confidence,
                    is_dot_matrix=is_dm,
                    variant_agreement=agree,
                )
                if not ok_date:
                    status_hint = "UNCERTAIN"
                    rev_status = "NEEDS_REVIEW"
                    reason = f"unreliable_date:{bad_reason}"

            dist = _spatial_pair_distance(label_blk.bbox, cand.bbox)
            if field_name in {"MANUFACTURING_DATE", "EXPIRY_DATE"} and cross_col_date_ok and cand.bbox:
                dist = 0.25 * max(0.0, float(cand.x1 - lbl_x2)) + 8.0 * abs(float(cand.cy - lbl_cy))
            # Caption-band aligned values (e.g. MRP + incl. of all taxes -> 于549.00) get zero vertical penalty
            elif cand.bbox and (eff_y1 - 4.0 <= cand.cy <= eff_y2 + 4.0):
                dist = max(0.0, float(cand.x1 - label_blk.x2))

            cand_obj = Candidate(
                field_name=field_name,
                raw_value=res["raw_value"],
                normalized_value=res["normalized_value"],
                normalized_unit=res.get("normalized_unit"),
                confidence=cand.confidence,
                source_image_id=img_doc.source_image_id,
                bounding_box=cand.bbox,
                source_text=f"{label_blk.text} | {cand.text}",
                source_block_indices=[cand.block_idx],
                label_tier=res.get("label_tier", "strong"),
                semantic_role="paired",
                completeness_score=float(res.get("completeness", 1.2)),
                spatial_distance=dist,
                source_kind="pair",
                is_vertical=cand.is_vertical,
                reason=reason,
                status_hint=status_hint,
                structured_value=res.get("structured_value"),
                review_status=rev_status,
                value_bounding_box=cand.bbox,
            )
            if is_dual_date_lbl:
                dual_date_hits.append((cand_obj, str(res["normalized_value"])))
            else:
                candidates.append(cand_obj)

        # If a combined "MRP ... USP ..." label pairs vertically with both high MRP above and lower unit price below, drop the lower USP price
        if field_name == "MRP" and re.search(r"\busp\b", label_blk.norm_text):
            lbl_mrp_cands = [c for c in candidates if c.source_text.startswith(f"{label_blk.text} |") and c.bounding_box]
            if len(lbl_mrp_cands) >= 2:
                to_drop = set()
                for c_hi in lbl_mrp_cands:
                    for c_lo in candidates:
                        if c_lo not in lbl_mrp_cands or c_lo is c_hi or not c_lo.bounding_box or not c_hi.bounding_box:
                            continue
                        if (
                            float(c_hi.normalized_value or 0) >= 5.0 * float(c_lo.normalized_value or 0) > 0
                            and c_hi.bounding_box[1] < c_lo.bounding_box[1]
                            and abs(c_hi.bounding_box[0] - c_lo.bounding_box[0]) < 120.0
                        ):
                            to_drop.add(id(c_lo))
                if to_drop:
                    candidates = [c for c in candidates if id(c) not in to_drop]

        if is_dual_date_lbl and dual_date_hits:
            iso_hits = [(c_obj, dv) for c_obj, dv in dual_date_hits if re.match(r"^\d{4}-\d{2}", dv)]
            distinct_iso = sorted({dv for _, dv in iso_hits})
            added_dual = False
            if len(distinct_iso) >= 2:
                early_d, late_d = distinct_iso[0], distinct_iso[-1]
                try:
                    yr_gap = int(late_d[:4]) - int(early_d[:4])
                except ValueError:
                    yr_gap = -1
                if 0 <= yr_gap <= 12 and late_d > early_d:
                    target_d = early_d if field_name == "MANUFACTURING_DATE" else late_d
                    candidates.extend(c_obj for c_obj, dv in iso_hits if dv == target_d)
                    added_dual = True
            if not added_dual:
                candidates.extend(c_obj for c_obj, _ in dual_date_hits)

    return candidates


def _collect_joined_stamp_candidates(img_doc: ImageDocument) -> List[Candidate]:
    """Associate a fused stamp only when two standalone headers support its columns."""
    headings = []
    for block in img_doc.clean_blocks:
        if not block.has_valid_bbox or block.is_vertical:
            continue
        for field in ("MANUFACTURING_DATE", "EXPIRY_DATE"):
            for label in get_field_label_matches(block.text, field):
                if not (block.text[:label.start] + block.text[label.end:]).strip(" .:-"):
                    headings.append((block, field))
                    break

    candidates = []
    for stamp in img_doc.clean_blocks:
        if not stamp.has_valid_bbox or stamp.is_vertical:
            continue
        raw = stamp.text.strip()
        tokens = joined_stamp_dates(raw)
        if not tokens:
            continue
        nearby = [
            (heading, field) for heading, field in headings
            if -0.25 * heading.height <= stamp.y1 - heading.y2 <= 2.0 * heading.height
            and heading.x1 < stamp.x2 and stamp.x1 < heading.x2
        ]
        if len(nearby) != 2 or nearby[0][1] == nearby[1][1]:
            continue
        columns = sorted(nearby, key=lambda item: item[0].cx)
        (left, _), (right, _) = columns
        if left.x2 > right.x1 or min(left.y2, right.y2) <= max(left.y1, right.y1):
            continue
        scale = stamp.width / len(raw)
        # Character offsets test column alignment. They are not measured value boxes.
        spans = [(stamp.x1 + start * scale, stamp.x1 + end * scale) for _, _, start, end, _ in tokens]
        if any(
            min(x2, heading.x2) <= max(x1, heading.x1)
            or abs((x1 + x2) / 2 - other.cx) - abs((x1 + x2) / 2 - heading.cx)
            <= 0.05 * (right.cx - left.cx)
            for (heading, _), (other, _), (x1, x2) in zip(columns, reversed(columns), spans)
        ):
            continue
        for (heading, field), (iso, value, _, _, completeness) in zip(columns, tokens):
            is_dot_matrix = (stamp.raw_block.get("is_dot_matrix_recovery")
                             or stamp.raw_block.get("ocr_pass") == "dot_matrix_roi")
            reliable, _ = is_date_reliable(
                iso, stamp.confidence, is_dot_matrix=bool(is_dot_matrix),
                variant_agreement=int(stamp.raw_block.get("variant_agreement", 1) or 1),
            )
            candidates.append(Candidate(
                field_name=field, raw_value=value, normalized_value=iso,
                confidence=min(heading.confidence, stamp.confidence),
                source_image_id=stamp.source_image_id, bounding_box=stamp.bbox,
                source_text=stamp.text, source_block_indices=[heading.block_idx, stamp.block_idx],
                label_tier="strong", semantic_role="paired", source_kind="pair",
                completeness_score=completeness, reason="joined_stamp_labeled_columns",
                status_hint="FOUND" if reliable else "UNCERTAIN",
                review_status=None if reliable else "NEEDS_REVIEW",
                structured_value={"date_type": "absolute_date",
                                  "label_meaning": date_label_meaning(heading.text, field),
                                  "label_text": heading.text},
            ))
    return candidates


def _collect_coding_area_date_candidates(doc) -> Tuple[List[Candidate], List[Candidate]]:
    """Resolve pointer-directed coding/crimp dates and paired P/EXP coding stamps across images."""
    needs_mfg = False
    needs_exp = False
    p_code_mfg_cands: List[Candidate] = []
    exp_sym_cands: List[Candidate] = []
    for img_doc in doc.images.values():
        # Handle inline dual M/U stamp blocks (e.g. "M 06/24 U 11/26") directly
        for container in list(img_doc.clean_blocks) + list(img_doc.lines):
            ct = container.text.strip()
            if not ct or len(ct) > 48 or _DATE_PROSE_EXCLUDE_RE.search(ct) or has_field_label(ct, "CONSUMER_CARE"):
                continue
            mu_m = re.search(
                r"(?:^|\s)M\s*[:.]?\s*(\d{1,2}[-/.]\d{2,4}(?:[-/.]\d{2,4})?)\b"
                r"[^A-Za-z0-9]{1,8}"
                r"U\s*[:.]?\s*(\d{1,2}[-/.]\d{2,4}(?:[-/.]\d{2,4})?)\b",
                ct,
                re.IGNORECASE,
            )
            if mu_m and not re.search(r"\d\s*m\b", ct[:mu_m.start()], re.IGNORECASE):
                m_toks = _extract_date_tokens(mu_m.group(1))
                u_toks = _extract_date_tokens(mu_m.group(2))
                if m_toks and u_toks and m_toks[0][0] < u_toks[0][0]:
                    is_dm = bool(getattr(container, "raw_block", {}).get("is_dot_matrix_recovery")) if hasattr(container, "raw_block") else False
                    ok_m, _ = is_date_reliable(m_toks[0][0], container.confidence, is_dot_matrix=is_dm)
                    ok_u, _ = is_date_reliable(u_toks[0][0], container.confidence, is_dot_matrix=is_dm)
                    if ok_m and ok_u:
                        b_idxs = [container.block_idx] if hasattr(container, "block_idx") else container.block_indices
                        for fld_n, tok_v, rsn in (("MANUFACTURING_DATE", m_toks[0], "coding_area_m_u_pair"), ("EXPIRY_DATE", u_toks[0], "coding_area_m_u_pair")):
                            c_obj = Candidate(
                                field_name=fld_n,
                                raw_value=tok_v[1],
                                normalized_value=tok_v[0],
                                confidence=container.confidence,
                                source_image_id=img_doc.source_image_id,
                                bounding_box=container.bbox,
                                source_text=ct,
                                source_block_indices=b_idxs,
                                label_tier="strong",
                                semantic_role="paired",
                                completeness_score=tok_v[4],
                                source_kind="pair",
                                is_vertical=container.is_vertical,
                                reason=rsn,
                                structured_value={"date_type": "absolute_date"},
                                value_bounding_box=container.bbox,
                            )
                            if fld_n == "MANUFACTURING_DATE":
                                p_code_mfg_cands.append(c_obj)
                            else:
                                exp_sym_cands.append(c_obj)
        for container in list(img_doc.paragraphs) + list(img_doc.lines):
            txt = container.text
            if _DATE_PROSE_EXCLUDE_RE.search(txt) or has_field_label(txt, "CONSUMER_CARE"):
                continue
            if re.search(r"\bexp\b", txt, re.IGNORECASE) and re.search(r"(?:^|\s)p\s*[:.]?\s*\d{1,2}[-/.]\d{2,4}\b", txt, re.IGNORECASE):
                exp_res = parse_date_detailed(txt, container.norm_text, "EXPIRY_DATE")
                p_m = re.search(r"(?:^|\s)p\s*[:.]?\s*(\d{1,2}[-/.]\d{2,4})\b", txt, re.IGNORECASE)
                if p_m and exp_res["status"] == "FOUND" and exp_res["normalized_value"]:
                    p_toks = _extract_date_tokens(p_m.group(1))
                    if p_toks and p_toks[0][0] < str(exp_res["normalized_value"]):
                        p_code_mfg_cands.append(
                            Candidate(
                                field_name="MANUFACTURING_DATE",
                                raw_value=p_toks[0][1],
                                normalized_value=p_toks[0][0],
                                confidence=container.confidence,
                                source_image_id=img_doc.source_image_id,
                                bounding_box=container.bbox,
                                source_text=txt,
                                source_block_indices=container.block_indices,
                                label_tier="strong",
                                semantic_role="paired",
                                completeness_score=p_toks[0][4],
                                source_kind="pair",
                                is_vertical=getattr(container, "is_vertical", False),
                                reason="coding_area_exp_p_pair",
                                structured_value={"date_type": "absolute_date"},
                                value_bounding_box=container.bbox,
                            )
                        )
            has_ptr = bool(_CODING_POINTER_RE.search(txt) or _SYMBOL_DATE_PTR_RE.search(txt))
            if not has_ptr:
                continue
            if has_field_label(txt, "MANUFACTURING_DATE") or re.search(r"\(\s*[#m]\s*\)\s*(?:mfd|mfg|pkd)|\b(?:mfd|mfg|pkd)\.?\s*\(", txt, re.IGNORECASE):
                res_m = parse_date_detailed(txt, container.norm_text, "MANUFACTURING_DATE")
                if res_m["status"] != "FOUND":
                    needs_mfg = True
            if has_field_label(txt, "EXPIRY_DATE") or re.search(r"\(\s*[@u]\s*\)\s*(?:exp|use)", txt, re.IGNORECASE):
                res_e = parse_date_detailed(txt, container.norm_text, "EXPIRY_DATE")
                if res_e["status"] != "FOUND":
                    needs_exp = True

    if not (needs_mfg or needs_exp):
        return p_code_mfg_cands, exp_sym_cands

    # Collect standalone short coding/crimp date stamps (preserving provenance and orientation)
    stamp_hits: List[Tuple[str, str, OCRBlock, float, bool, bool]] = []
    seen_stamp_keys = set()
    for img_doc in doc.images.values():
        for blk in img_doc.clean_blocks:
            txt = blk.text.strip()
            if not txt or len(txt) > 42 or len(txt.split()) > 5:
                continue
            if is_contact_or_phone_context(txt) or _DATE_PROSE_EXCLUDE_RE.search(txt):
                continue
            if is_non_declaration_label(txt) is not None:
                continue
            lead = detect_leading_label(txt)
            if lead is not None and lead.field not in {"MANUFACTURING_DATE", "EXPIRY_DATE"}:
                continue
            if has_corporate_indicator(txt):
                continue

            tokens = _extract_date_tokens(txt)
            if not tokens:
                continue
            is_dm = bool(blk.raw_block.get("is_dot_matrix_recovery"))
            agree = int(blk.raw_block.get("variant_agreement", 1) or 1)
            has_hash = "#" in txt
            for norm_v, raw_v, _, _, comp in tokens:
                # Require coding-stamp full date (YYYY-MM-DD) or short stamp with no prose words
                if len(norm_v) < 10 and len(re.findall(r"[A-Za-z]{4,}", txt)) > 1:
                    continue
                ok, _ = is_date_reliable(norm_v, blk.confidence, is_dot_matrix=is_dm, variant_agreement=agree)
                if not ok:
                    continue
                key = (img_doc.source_image_id, blk.block_idx, norm_v)
                if key in seen_stamp_keys:
                    continue
                seen_stamp_keys.add(key)
                stamp_hits.append((norm_v, raw_v, blk, comp, blk.is_vertical, has_hash))

    if not stamp_hits:
        return p_code_mfg_cands, exp_sym_cands

    mfg_cands: List[Candidate] = []
    exp_cands: List[Candidate] = list(exp_sym_cands)

    distinct_dates = sorted({h[0] for h in stamp_hits})

    def _make_stamp_cand(
        field_name: str,
        norm_v: str,
        raw_v: str,
        blk: OCRBlock,
        comp: float,
        has_hash: bool,
        reason: str,
    ) -> Candidate:
        extra = 0.25 if (has_hash and not blk.is_vertical) else (0.10 if not blk.is_vertical else 0.0)
        return Candidate(
            field_name=field_name,
            raw_value=raw_v,
            normalized_value=norm_v,
            confidence=blk.confidence,
            source_image_id=blk.source_image_id,
            bounding_box=blk.bbox,
            source_text=blk.text,
            source_block_indices=[blk.block_idx],
            label_tier="pair",
            semantic_role="paired",
            completeness_score=comp,
            source_kind="pair",
            is_vertical=blk.is_vertical,
            extra_score=extra,
            reason=reason,
            structured_value={"date_type": "absolute_date"},
            value_bounding_box=blk.bbox,
        )

    mfg_cands.extend(p_code_mfg_cands)
    if needs_mfg and needs_exp and len(distinct_dates) >= 2:
        # Pair earliest & latest stamp dates only when both pointer labels exist and spread is plausible
        early_d, late_d = distinct_dates[0], distinct_dates[-1]
        try:
            yr_gap = int(late_d[:4]) - int(early_d[:4])
        except ValueError:
            yr_gap = -1
        if 0 <= yr_gap <= 12 and late_d > early_d:
            for norm_v, raw_v, blk, comp, _, has_hash in stamp_hits:
                if norm_v == early_d:
                    mfg_cands.append(_make_stamp_cand("MANUFACTURING_DATE", norm_v, raw_v, blk, comp, has_hash, "coding_area_dual_early"))
                elif norm_v == late_d:
                    exp_cands.append(_make_stamp_cand("EXPIRY_DATE", norm_v, raw_v, blk, comp, has_hash, "coding_area_dual_late"))
            return mfg_cands, exp_cands

    if needs_mfg:
        for norm_v, raw_v, blk, comp, _, has_hash in stamp_hits:
            mfg_cands.append(_make_stamp_cand("MANUFACTURING_DATE", norm_v, raw_v, blk, comp, has_hash, "coding_area_pointer"))
    if needs_exp and not needs_mfg:
        for norm_v, raw_v, blk, comp, _, has_hash in stamp_hits:
            exp_cands.append(_make_stamp_cand("EXPIRY_DATE", norm_v, raw_v, blk, comp, has_hash, "coding_area_pointer"))

    return mfg_cands, exp_cands


def _collect_coded_mfg_unit_candidates(doc) -> Tuple[List[Candidate], Dict[str, str]]:
    """Resolve coded manufacturing units (e.g. 'FOR MFG. UNIT ADDRESS...' + 'K) NAGA LTD.')."""
    ptr_mode: Optional[str] = None
    has_char_read_ptr = False
    for img_doc in doc.images.values():
        for ln in img_doc.lines:
            if _CODED_UNIT_PTR_RE.search(ln.text):
                low = ln.text.lower()
                if "character" in low and any(k in low for k in ("read", "preceding", "following", "see")):
                    has_char_read_ptr = True
                if "last" in low or "following" in low:
                    ptr_mode = "last"
                elif "first" in low or "1st" in low or "preceding" in low:
                    ptr_mode = "first"
                else:
                    ptr_mode = ptr_mode or "any"

    if not ptr_mode:
        return [], {}

    # Collect unit entries ("K) NAGA LTD." / "(M) MAXCURE..." / "FOLLOWING ©: K) NAGA LTD."), deduplicating para vs line
    entries: List[Tuple[str, Any, str, Dict[str, Any], str]] = []
    seen_coded_entries: set = set()
    _CODED_NON_ENTITY_RE = re.compile(
        r"\b(?:minimum\s+thickness|microns?|virgin\s+plastic|recycl\w*|thickness)\b",
        re.IGNORECASE,
    )
    for img_doc in doc.images.values():
        for container, c_kind in [(p, "paragraph") for p in img_doc.paragraphs] + [(ln, "line") for ln in img_doc.lines]:
            m = _UNIT_ENTRY_RE.match(container.text.strip())
            if not m:
                continue
            code_letter = (m.group(1) or m.group(2) or "").upper()
            rhs = m.group(3).strip()
            if _CODED_NON_ENTITY_RE.search(rhs):
                continue
            syn = f"Manufactured by: {rhs}"
            res = parse_entity_detailed(syn, normalize_ocr_text(syn), "MANUFACTURER")
            if res["status"] == "FOUND" and res["normalized_value"]:
                dedup_key = (code_letter, re.sub(r"[^a-z0-9]+", "", str(res["normalized_value"]).lower()))
                if dedup_key in seen_coded_entries:
                    continue
                seen_coded_entries.add(dedup_key)
                entries.append((code_letter, container, c_kind, res, rhs))

    if not entries:
        return [], {}

    # Inspect coding/batch tokens for matching unit code letter
    matched_letters: set = set()
    for img_doc in doc.images.values():
        for blk in img_doc.clean_blocks:
            txt = blk.text.strip()
            if not txt or len(txt) > 48:
                continue
            has_date_shape = bool(re.search(r"\d{1,2}[-/.]\d{1,2}(?:[-/.]\d{2,4})?", txt))
            has_hash = "#" in txt
            has_alnum_stamp = bool(re.search(r"\b[A-Za-z]{1,4}\d+[A-Za-z0-9]*\b", txt)) and len(txt.split()) <= 3
            if has_date_shape or has_hash or has_alnum_stamp:
                for tok in re.findall(r"[A-Za-z0-9]+", txt):
                    has_d = any(ch.isdigit() for ch in tok)
                    has_a = any(ch.isalpha() for ch in tok)
                    if has_d and has_a:
                        alpha_chars = [ch.upper() for ch in tok if ch.isalpha()]
                        lead_alpha = re.match(r"^([A-Za-z]{1,3})", tok)
                        tail_alpha = re.search(r"([A-Za-z]{1,3})$", tok)
                        if alpha_chars:
                            if ptr_mode == "last":
                                matched_letters.add(alpha_chars[-1])
                                if tail_alpha:
                                    matched_letters.add(tail_alpha.group(1).upper())
                            elif ptr_mode == "first":
                                matched_letters.add(alpha_chars[0])
                                if lead_alpha:
                                    matched_letters.add(lead_alpha.group(1).upper())
                            else:
                                matched_letters.update(alpha_chars)
                                if lead_alpha:
                                    matched_letters.add(lead_alpha.group(1).upper())
                                if tail_alpha:
                                    matched_letters.add(tail_alpha.group(1).upper())
                            matched_letters.add(tok[-1].upper() if tok[-1].isalpha() else alpha_chars[-1])
                            matched_letters.add(tok.upper())
                    elif has_hash and has_a and len(tok) >= 2 and not re.search(r"^(?:mfd|mfg|pkd|exp|lot|batch|no)$", tok, re.IGNORECASE):
                        up = tok.upper()
                        matched_letters.add(up)
                        matched_letters.add(up[:2])
                        matched_letters.add(up[0])
                        matched_letters.add(up[-1])

    cands: List[Candidate] = []
    addrs: Dict[str, str] = {}
    any_matched = any(code_letter in matched_letters for code_letter, *_ in entries)
    shared_single_entity = len({re.sub(r"[^a-z0-9]+", "", str(e[3]["normalized_value"]).lower()) for e in entries}) == 1
    has_coding_stamp_present = any(
        ("#" in b.text or re.search(r"\b(?:mfd|mfg|pkd)\.\s*[↓*#@]|\b(?:mfd|mfg|pkd|batch|lot)\b[^.\n]{0,16}\d{1,2}[-/.]\d{2,4}", b.text, re.IGNORECASE))
        for img_doc in doc.images.values()
        for b in img_doc.clean_blocks
    )
    for idx_e, (code_letter, container, c_kind, res, rhs) in enumerate(entries):
        is_code_match = code_letter in matched_letters
        if not is_code_match and len(entries) > 1:
            if any_matched or idx_e > 0:
                continue
        if not is_code_match and not any_matched and has_char_read_ptr and (len(entries) == 1 or has_coding_stamp_present):
            # Coded unit(s) behind "READ CHARACTER(S)" where coding char could not be verified -> UNCERTAIN + NEEDS_REVIEW
            cands.append(
                Candidate(
                    field_name="MANUFACTURER",
                    raw_value=None,
                    normalized_value=None,
                    confidence=container.confidence,
                    source_image_id=container.source_image_id,
                    bounding_box=container.bbox,
                    source_text=container.text,
                    source_block_indices=container.block_indices,
                    label_tier="pair",
                    semantic_role="primary",
                    status_hint="UNCERTAIN",
                    review_status="NEEDS_REVIEW",
                    reason=f"coded_mfg_unit_unverified({code_letter})",
                    value_bounding_box=container.bbox,
                )
            )
            continue
        tier = "strong" if is_code_match else ("medium" if (not any_matched and (len(entries) == 1 or shared_single_entity)) else "pair")
        role = "primary" if (is_code_match or not any_matched) else "fallback"
        rev_stat = None if (is_code_match or len(entries) == 1 or shared_single_entity) else "NEEDS_REVIEW"
        syn = f"Manufactured by: {rhs}"
        addr = extract_entity_address(syn, "MANUFACTURER")
        if addr and ("MANUFACTURER" not in addrs or len(addr) > len(addrs["MANUFACTURER"])):
            addrs["MANUFACTURER"] = addr
        cands.append(
            Candidate(
                field_name="MANUFACTURER",
                raw_value=res["raw_value"],
                normalized_value=res["normalized_value"],
                confidence=container.confidence if rev_stat is None else min(container.confidence, 0.78),
                source_image_id=container.source_image_id,
                bounding_box=container.bbox,
                source_text=container.text,
                source_block_indices=container.block_indices,
                label_tier=tier,
                semantic_role=role,
                completeness_score=res["completeness"],
                source_kind=c_kind,
                is_vertical=(False if c_kind == "paragraph" else container.is_vertical),
                extra_score=(0.45 if is_code_match else 0.0),
                reason=(f"coded_mfg_unit({code_letter})" if is_code_match else f"coded_mfg_unit_unresolved({code_letter})"),
                review_status=rev_stat,
                value_bounding_box=container.bbox,
            )
        )
    return cands, addrs


def _aligned_line_windows(img_doc: ImageDocument, max_lines: int = 4) -> List[Tuple[str, Any, List[int], float, bool]]:
    """Build contiguous vertically aligned multi-line windows for unlabeled block inspection."""
    windows: List[Tuple[str, Any, List[int], float, bool]] = []
    lines = img_doc.lines
    for i, first in enumerate(lines):
        if first.is_vertical or first.is_nutrition or first.is_ingredients:
            continue
        if not first.text.strip():
            continue
        group = [first]
        prev = first
        for j in range(i + 1, min(len(lines), i + max_lines)):
            nxt = lines[j]
            if nxt.is_vertical or nxt.is_nutrition or nxt.is_ingredients:
                break
            if not nxt.text.strip():
                continue
            if detect_leading_label(nxt.text) is not None or is_non_declaration_label(nxt.text) is not None:
                break
            if first.bbox and nxt.bbox and prev.bbox:
                ref_h = max(first.height, prev.height, 14.0)
                dy = nxt.y1 - prev.y2
                prev_cy = 0.5 * (prev.y1 + prev.y2)
                nxt_cy = 0.5 * (nxt.y1 + nxt.y2)
                if nxt_cy < prev_cy - 2.0 or dy < -0.55 * ref_h or dy > max(2.2 * ref_h, 36.0):
                    break
                if abs(nxt.x1 - first.x1) > max(4.5 * ref_h, 110.0):
                    break
            group.append(nxt)
            prev = nxt
            win_txt = "\n".join(g.text.strip() for g in group)
            win_bbox = union_bboxes([g.bbox for g in group])
            win_idxs = [bi for g in group for bi in g.block_indices]
            win_conf = min(g.confidence for g in group)
            windows.append((win_txt, win_bbox, win_idxs, win_conf, first.is_vertical))
    return windows


def _merge_complementary_care_candidates(candidates: List[Candidate]) -> Optional[Candidate]:
    """Conservatively combine complementary phone/email/URL channels within a panel or explicit care blocks."""
    valid = [
        c for c in candidates
        if c.status_hint == "FOUND" and c.normalized_value and c.structured_value
    ]
    if len(valid) < 2:
        return None

    # Prefer explicit-label candidates with highest richness as merge anchor
    def _anchor_key(c: Candidate) -> Tuple[int, float, float]:
        sv = c.structured_value or {}
        ch_count = int(bool(sv.get("phones"))) + int(bool(sv.get("emails")))
        return (
            1 if c.label_tier in {"strong", "medium", "pair"} else 0,
            ch_count + 0.1 * c.completeness_score,
            c.confidence,
        )

    ranked = sorted(valid, key=_anchor_key, reverse=True)
    anchor = ranked[0]
    a_sv = anchor.structured_value or {}
    phones: List[str] = list(dict.fromkeys(a_sv.get("phones") or []))
    emails: List[str] = list(dict.fromkeys(a_sv.get("emails") or []))
    urls: List[str] = list(dict.fromkeys(a_sv.get("urls") or []))
    person = a_sv.get("contact_person")
    addr = a_sv.get("contact_address")
    addr_ref = a_sv.get("address_reference")

    used: List[Candidate] = [anchor]
    for other in ranked[1:]:
        o_sv = other.structured_value or {}
        same_img = other.source_image_id == anchor.source_image_id
        both_explicit = anchor.label_tier != "none" and other.label_tier != "none"
        if not same_img and not both_explicit:
            continue
        # Only pull complementary missing channels (or same-image distinct toll-free/phone lines)
        adds_email = any(em.lower() not in {x.lower() for x in emails} for em in (o_sv.get("emails") or [])) and not emails
        adds_phone = any(re.sub(r"\D+", "", p)[-7:] not in {re.sub(r"\D+", "", x)[-7:] for x in phones} for p in (o_sv.get("phones") or []))
        adds_url = bool(o_sv.get("urls")) and not emails and not urls
        if not (adds_email or (adds_phone and (not phones or same_img)) or adds_url):
            continue
        # Check same-image spatial locality unless explicit CONSUMER_CARE label on both
        if same_img and not both_explicit and anchor.bounding_box and other.bounding_box:
            ax1, ay1, ax2, ay2 = anchor.bounding_box
            ox1, oy1, ox2, oy2 = other.bounding_box
            v_gap = max(0.0, oy1 - ay2, ay1 - oy2)
            h_gap = max(0.0, ox1 - ax2, ax1 - ox2)
            if max(v_gap, h_gap) > 450.0:
                continue

        added = False
        for p in o_sv.get("phones") or []:
            pd = re.sub(r"\D+", "", p)[-7:]
            if pd and pd not in {re.sub(r"\D+", "", x)[-7:] for x in phones}:
                phones.append(p)
                added = True
        for em in o_sv.get("emails") or []:
            if em.lower() not in {x.lower() for x in emails}:
                emails.append(em)
                added = True
        for u in o_sv.get("urls") or []:
            if u.lower() not in {x.lower() for x in urls}:
                urls.append(u)
                added = True
        if not person and o_sv.get("contact_person"):
            person = o_sv["contact_person"]
        if not addr and o_sv.get("contact_address"):
            addr = o_sv["contact_address"]
        if not addr_ref and o_sv.get("address_reference"):
            addr_ref = o_sv["address_reference"]
        if added:
            used.append(other)

    if len(used) < 2:
        return None

    merged_sv = {
        "contact_person": person,
        "contact_address": addr,
        "address_reference": addr_ref,
        "phones": phones,
        "emails": emails,
        "urls": urls,
    }
    canon = format_canonical_consumer_care(merged_sv)
    if not canon:
        return None
    raw_joined = ", ".join(dict.fromkeys(str(c.raw_value or "").strip() for c in used if c.raw_value))
    tier = "strong" if any(c.label_tier == "strong" for c in used) else anchor.label_tier
    role = "primary" if any(c.semantic_role in {"primary", "paired"} for c in used) else "fallback"
    same_img_boxes = [c.bounding_box for c in used if c.source_image_id == anchor.source_image_id and c.bounding_box]
    same_img_idxs = [bi for c in used if c.source_image_id == anchor.source_image_id for bi in c.source_block_indices]
    comp = 0.5 + (0.65 if phones else 0.0) + (0.65 if emails else 0.0) + (0.2 if urls else 0.0)
    return Candidate(
        field_name="CONSUMER_CARE",
        raw_value=raw_joined or canon,
        normalized_value=canon,
        confidence=min(c.confidence for c in used),
        source_image_id=anchor.source_image_id,
        bounding_box=union_bboxes(same_img_boxes) or anchor.bounding_box,
        source_text=" | ".join(str(c.source_text or "") for c in used),
        source_block_indices=list(dict.fromkeys(same_img_idxs)) or list(anchor.source_block_indices),
        label_tier=tier,
        semantic_role=role,
        completeness_score=min(2.0, comp),
        source_kind="pair",
        is_vertical=anchor.is_vertical,
        extra_score=0.45,
        reason=f"merged_care_channels(parts={len(used)},emails={len(emails)},phones={len(phones)})",
        structured_value=merged_sv,
        value_bounding_box=union_bboxes(same_img_boxes) or anchor.value_bounding_box,
    )


def _collect_unlabeled_consumer_care_fallbacks(
    doc,
    resolved_entity_addresses: Optional[Dict[str, str]],
) -> List[Candidate]:
    """Detect genuine unlabeled international contact blocks (regional UK/ROI, toll-free, contact+address)."""
    cands: List[Candidate] = []

    for img_doc in doc.images.values():
        # 1. Group adjacent regional contact lines such as "(UK) Ferrero..." + "(ROI) Ferrero..."
        regional_lines: List[TextLine] = [
            ln for ln in img_doc.lines
            if not ln.is_nutrition and not ln.is_ingredients and _REGIONAL_CONTACT_PREFIX_RE.match(ln.text.strip())
        ]
        if regional_lines:
            lines_raw = [ln.text.strip() for ln in regional_lines]
            merged_txt = "\n".join(lines_raw)
            structured = parse_structured_consumer_care(merged_txt, resolved_entity_addresses=resolved_entity_addresses)
            raw_str = ", ".join(ln.text.strip().rstrip(",") for ln in regional_lines)
            norm_str = format_canonical_consumer_care(structured)
            if norm_str and (structured["contact_address"] or structured["phones"] or structured["emails"] or _POSTAL_OR_POBOX_RE.search(raw_str)):
                cands.append(
                    Candidate(
                        field_name="CONSUMER_CARE",
                        raw_value=raw_str,
                        normalized_value=norm_str,
                        confidence=min(ln.confidence for ln in regional_lines),
                        source_image_id=img_doc.source_image_id,
                        bounding_box=union_bboxes([ln.bbox for ln in regional_lines]),
                        source_text=raw_str,
                        source_block_indices=[bi for ln in regional_lines for bi in ln.block_indices],
                        label_tier="none",
                        semantic_role="fallback",
                        completeness_score=1.35,
                        source_kind="fallback",
                        reason="regional_contact_fallback",
                        structured_value=structured,
                        value_bounding_box=union_bboxes([ln.bbox for ln in regional_lines]),
                    )
                )

        # 2. Standalone toll-free numbers, emails, URL+contact, or company+Address windows
        win_items: List[Tuple[str, Any, List[int], float, bool, bool, bool]] = []
        for p in img_doc.paragraphs:
            win_items.append((p.text.strip(), p.bbox, p.block_indices, p.confidence, False, p.is_nutrition, getattr(p, "is_ingredients", False)))
        for ln in img_doc.lines:
            win_items.append((ln.text.strip(), ln.bbox, ln.block_indices, ln.confidence, ln.is_vertical, ln.is_nutrition, ln.is_ingredients))
        for w_txt, w_bbox, w_idxs, w_conf, w_vert in _aligned_line_windows(img_doc):
            win_items.append((w_txt, w_bbox, w_idxs, w_conf, w_vert, False, False))

        for txt, bbox, block_indices, conf, is_v, is_nutr, is_ing in win_items:
            if not txt or _PKG_PRINTER_RE.search(txt):
                continue
            if is_ing:
                continue
            # Filter noisy trailing lines (Regn/Batch/RDA/%) inside unlabeled aligned windows
            raw_win_lines = [ln.strip() for ln in re.split(r"[\r\n]+", txt) if ln.strip()]
            clean_win_lines = [ln for ln in raw_win_lines if not _CARE_WINDOW_NOISE_RE.search(ln)]
            if not clean_win_lines:
                continue
            txt = "\n".join(clean_win_lines)
            if detect_leading_label(txt) is not None and not has_field_label(txt, "CONSUMER_CARE"):
                continue

            contacts = extract_contacts_from_text(txt)
            # Reject left-edge geometrically clipped contact fragments (e.g. 'ww.brand...' / 'sumer Comments...' at x1<=3 without formatted phone)
            if bbox and float(bbox[0]) <= 3.0 and not has_field_label(txt, "CONSUMER_CARE"):
                has_broken_prefix = bool(
                    re.search(r"(?:^|\n)\s*ww\.[a-z]", txt, re.IGNORECASE)
                    or re.match(r"^[a-z]{3,}\s+(?:comments?|complaints?|feedback|queries)\b", txt.lstrip())
                )
                if not has_broken_prefix and contacts["emails"] and not contacts["phones"]:
                    # Check if immediately preceding line at x1<=3 in same image is left-edge clipped
                    for ln in img_doc.lines:
                        if ln.bbox and float(ln.bbox[0]) <= 3.0 and ln.y2 <= float(bbox[1]) + 5.0 and float(bbox[1]) - ln.y2 <= 120.0:
                            if re.search(r"(?:^\s*ww\.[a-z]|^[a-z]{3,}\s+(?:comments?|complaints?|feedback))", ln.text.strip(), re.I):
                                has_broken_prefix = True
                                break
                if has_broken_prefix and not any(re.search(r"[+\-\s()]", p) for p in contacts["phones"]):
                    continue
            head_line = re.split(r"[\r\n]+", txt, maxsplit=1)[0]
            head_contacts = extract_contacts_from_text(head_line) if "\n" in txt else contacts
            head_has_signal = bool(
                head_contacts["phones"]
                or head_contacts["emails"]
                or head_contacts["urls"]
                or _UNLABELED_CORP_SUFFIX_RE.search(head_line)
                or _UNLABELED_CORP_SUFFIX_CI_RE.search(head_line)
                or has_field_label(head_line, "CONSUMER_CARE")
            )
            if "\n" in txt and not head_has_signal:
                continue

            has_tollfree = any(_TOLL_FREE_PREFIX_RE.match(p.strip()) for p in contacts["phones"]) and not _NUTRITION_LINE_UNIT_RE.search(txt)
            has_std_care = (
                any(re.match(r"^\(?0\d{2,4}\)?[\s.\-]?\d{6,8}$", p.strip()) for p in contacts["phones"])
                and bool(re.search(r"\b(?:care|query|feedba[a-z]{2,4}|contact|tel|ph|@)\b", txt, re.IGNORECASE) or "O:(" in txt)
                and not _NUTRITION_LINE_UNIT_RE.search(txt)
            )
            has_email = bool(contacts["emails"]) and not _NUTRITION_LINE_UNIT_RE.search(txt)
            if is_nutr and not (has_tollfree or has_email):
                continue

            has_url_and_contact = bool(
                contacts["urls"]
                and (
                    contacts["phones"]
                    or contacts["emails"]
                    or _POSTAL_OR_POBOX_RE.search(txt)
                    or bool(_UNLABELED_CORP_SUFFIX_RE.search(txt))
                )
            )
            has_corp_and_addr = bool(
                (_UNLABELED_CORP_SUFFIX_RE.search(txt) or _UNLABELED_CORP_SUFFIX_CI_RE.search(txt))
                and re.search(r"\baddress\s*:", txt, re.IGNORECASE)
                and "same as" not in txt.lower()
                and _POSTAL_ADDR_SIGNAL_RE_SEARCH(txt)
            )
            if not (has_tollfree or has_std_care or has_email or has_url_and_contact or has_corp_and_addr):
                continue

            # Slightly prefer clean single-line or minimal contact windows over noisy extra trailing lines
            extra_c = -0.15 * txt.count("\n") if txt.count("\n") >= 2 and not has_corp_and_addr else 0.0

            structured = parse_structured_consumer_care(txt, resolved_entity_addresses=resolved_entity_addresses)
            raw_str = ", ".join(ln.strip().rstrip(",") for ln in re.split(r"[\r\n]+", txt) if ln.strip())
            raw_str = re.sub(r"\s+", " ", raw_str).strip()
            norm_str = format_canonical_consumer_care(structured)
            if not norm_str:
                continue
            comp = 0.7
            if contacts["phones"]:
                comp += 0.55
            if contacts["emails"]:
                comp += 0.55
            if contacts["urls"]:
                comp += 0.2
            if structured["contact_address"]:
                comp += 0.1
            cands.append(
                Candidate(
                    field_name="CONSUMER_CARE",
                    raw_value=raw_str,
                    normalized_value=norm_str,
                    confidence=conf,
                    source_image_id=img_doc.source_image_id,
                    bounding_box=bbox,
                    source_text=txt,
                    source_block_indices=block_indices,
                    label_tier="none",
                    semantic_role="fallback",
                    completeness_score=min(2.0, comp),
                    source_kind="fallback",
                    is_vertical=is_v,
                    extra_score=extra_c,
                    reason="unlabeled_contact_fallback",
                    structured_value=structured,
                    value_bounding_box=bbox,
                )
            )

    return cands


def _collect_unlabeled_entity_fallbacks(
    doc,
    field_candidates: Dict[str, List[Candidate]],
    explicit_seen: Dict[str, List[bool]],
    origin_country: Optional[str],
) -> Dict[str, List[Candidate]]:
    """Fallback ONLY when an entity field has zero candidates & zero explicit labels.

    Requires BOTH a strong legal corporate suffix AND a genuine postal address signal.
    """
    out: Dict[str, List[Candidate]] = {"MANUFACTURER": [], "IMPORTER": []}
    mfg_empty = not field_candidates["MANUFACTURER"] and not explicit_seen["MANUFACTURER"][0]
    imp_empty = not field_candidates["IMPORTER"] and not explicit_seen["IMPORTER"][0]
    if not (mfg_empty or imp_empty):
        return out

    origin_low = (origin_country or "").strip().lower()
    for img_doc in doc.images.values():
        ent_windows: List[Tuple[str, Any, List[int], float]] = []
        for para in img_doc.paragraphs:
            if not para.is_nutrition and not getattr(para, "is_ingredients", False):
                ent_windows.append((para.text.strip(), para.bbox, para.block_indices, para.confidence))
        for w_txt, w_bbox, w_idxs, w_conf, _ in _aligned_line_windows(img_doc):
            ent_windows.append((w_txt, w_bbox, w_idxs, w_conf))

        _NON_MFG_HEADER_RE = re.compile(
            r"\b(?:marketed|mktd\.?|distributed|diedarkan|manufactured\s+for|mfd\.?\s+for|"
            r"packed\s+for|pkd\.?\s+for|consumer\s*care|customer\s*care)\s*(?:by|for|oleh|at|contact)?\b",
            re.IGNORECASE,
        )
        _EXPLICIT_IMPORT_RE = re.compile(
            r"\b(?:importer|imported|importing|imports|diimport|dimport|nhap\s*khau)\b",
            re.IGNORECASE,
        )
        for txt, bbox, block_indices, conf in ent_windows:
            if not txt or _PKG_PRINTER_RE.search(txt) or _REGIONAL_CONTACT_PREFIX_RE.match(txt) or _CARE_WINDOW_NOISE_RE.search(txt):
                continue
            if re.search(r"\b(?:(?:registered\s+)?trademarks?|all\s+rights\s+reserved)\b", txt, re.IGNORECASE):
                continue
            if _CODED_ENTRY_PREFIX_RE.match(txt):
                continue
            if parse_entity_detailed(txt, txt.lower(), "IMPORTER").get("reason") == "domestic_distributor_excluded":
                continue
            if _NON_MFG_HEADER_RE.search(txt) and not _EXPLICIT_IMPORT_RE.search(txt):
                continue
            if not (_UNLABELED_CORP_SUFFIX_RE.search(txt) or _UNLABELED_CORP_SUFFIX_CI_RE.search(txt)):
                continue
            if not _POSTAL_ADDR_SIGNAL_RE_SEARCH(txt):
                continue

            # Reject windows whose immediately preceding spatial reading-order lines belong to Marketed/Distributed/Consumer Care
            preceded_by_non_mfg = False
            if bbox and img_doc.lines:
                med_lh = max(img_doc.median_line_height, 14.0)
                prev_texts_list: List[str] = []
                for prev_ln in img_doc.lines:
                    if prev_ln.is_vertical or not prev_ln.bbox:
                        continue
                    dy_prev = bbox[1] - prev_ln.y2
                    h_ov = min(bbox[2], prev_ln.x2) - max(bbox[0], prev_ln.x1)
                    if -6.0 <= dy_prev <= 2.4 * med_lh and h_ov > -40.0:
                        prev_texts_list.append(prev_ln.text)
                prev_texts = " ".join(prev_texts_list)
                if _NON_MFG_HEADER_RE.search(prev_texts) and not re.search(r"\b(?:manufactured|mfd\.?|packed|pkd\.?)\s+by\b", prev_texts, re.IGNORECASE):
                    preceded_by_non_mfg = True
            if preceded_by_non_mfg and not _EXPLICIT_IMPORT_RE.search(txt):
                continue

            # Strip leading URLs/emails/phones before reusing parse_entity_detailed
            cleaned = re.sub(r"^(?:(?:https?://|www\.)\S+\s+)+", "", txt, flags=re.IGNORECASE).strip()
            cleaned = re.split(r"[\r\n]+", cleaned)
            corp_line = next(
                (ln.strip() for ln in cleaned if _UNLABELED_CORP_SUFFIX_RE.search(ln) or _UNLABELED_CORP_SUFFIX_CI_RE.search(ln)),
                "",
            )
            if not corp_line:
                continue
            syn = f"Manufactured by: {corp_line}"
            res = parse_entity_detailed(syn, normalize_ocr_text(syn), "MANUFACTURER")
            if res["status"] != "FOUND" or not res["normalized_value"]:
                continue
            if re.match(r"^[a-z]{1,4}\s+[A-Z]", str(res["normalized_value"]).strip()):
                continue

            target_field = "MANUFACTURER"
            is_imp_cue = bool(_EXPLICIT_IMPORT_RE.search(txt)) or (
                bool(re.search(r"\btrading\b", txt, re.IGNORECASE)) and bool(origin_low)
            )
            if origin_low and (
                is_imp_cue
                or ("uae" in txt.lower() and origin_low != "uae")
                or ("u.a.e" in txt.lower() and origin_low != "uae")
                or ("india" in txt.lower() and origin_low != "india")
                or ("canada" in txt.lower() and origin_low != "canada")
                or ("/par " in txt.lower() or "montreal" in txt.lower() or "montréal" in txt.lower())
            ):
                target_field = "IMPORTER"
            elif (is_imp_cue or "canada" in txt.lower() or "/par " in txt.lower()) and imp_empty and not mfg_empty:
                target_field = "IMPORTER"

            if (target_field == "MANUFACTURER" and not mfg_empty) or (target_field == "IMPORTER" and not imp_empty):
                continue

            out[target_field].append(
                Candidate(
                    field_name=target_field,
                    raw_value=res["raw_value"],
                    normalized_value=res["normalized_value"],
                    confidence=conf,
                    source_image_id=img_doc.source_image_id,
                    bounding_box=bbox,
                    source_text=txt,
                    source_block_indices=block_indices,
                    label_tier="none",
                    semantic_role="fallback",
                    completeness_score=res["completeness"],
                    source_kind="fallback",
                    reason=f"unlabeled_corp_address_fallback({target_field})",
                    value_bounding_box=bbox,
                )
            )
    return out


def _promote_foreign_mfg_indian_marketer(
    doc,
    field_candidates: Dict[str, List[Candidate]],
    doc_resolved_entity_addresses: Dict[str, str],
    origin_country: Optional[str],
    explicit_seen: Dict[str, List[bool]],
) -> None:
    """Promote an Indian corporate Marketer to IMPORTER when product is clearly foreign-manufactured."""
    if explicit_seen["IMPORTER"][0] or any(
        c.status_hint == "FOUND" and c.normalized_value for c in field_candidates["IMPORTER"]
    ):
        return

    origin_low = (origin_country or "").strip().lower()
    if origin_low == "india":
        return

    _FOREIGN_CORP_OR_COUNTRY_RE = re.compile(
        r"\b(?:sdn\.?\s*bhd\.?|sp\.?\s*z\.?\s*o\.?o\.?|kgaa|gmbh|s\.?a\.?s\.?|s\.?b\.?f\.?|b\.?v\.?|"
        r"pte\.?\s*ltd\.?|pty\.?\s*ltd\.?|\bAB\b|llc|inc\.?|corp\.?|"
        r"malaysia|germany|poland|france|singapore|thailand|indonesia|china|japan|korea|"
        r"u\.?a\.?e\.?|dubai|u\.?k\.?|england|usa|u\.?s\.?a\.?|canada|italy|spain|switzerland)\b",
        re.IGNORECASE,
    )
    mfg_found = [c for c in field_candidates["MANUFACTURER"] if c.status_hint == "FOUND" and c.normalized_value]
    is_foreign_mfg = bool(origin_low and origin_low != "india") or any(
        "marketed" not in (c.reason or "")
        and "mktd" not in (c.reason or "")
        and _FOREIGN_CORP_OR_COUNTRY_RE.search(f"{c.normalized_value} {c.source_text or ''}")
        and not _DOMESTIC_INDIA_RE.search(str(c.normalized_value))
        for c in mfg_found
    )
    if not is_foreign_mfg:
        return

    _INDIAN_CORP_RE = re.compile(
        r"\b(?:pvt\.?\s*ltd\.?|private\s+limited|limited|ltd\.?|llp)\b",
        re.IGNORECASE,
    )
    _MKT_ALIAS_RE = re.compile(r"\b(?:marketed|mktd\.?)\s+by\b\s*[:\-]*\s*(.+)$", re.IGNORECASE)
    for img_d in doc.images.values():
        blks = img_d.clean_blocks
        # Check clean blocks (with same-column multiline continuation) as well as assembled lines
        sources: List[Tuple[str, Any, List[int], float, bool, Optional[OCRBlock]]] = [
            (b.text, b.bbox, [b.block_idx], b.confidence, b.is_vertical, b) for b in blks
        ] + [
            (ln.text, ln.bbox, ln.block_indices, ln.confidence, ln.is_vertical, None) for ln in img_d.lines
        ]
        for raw_txt, bbox, b_idxs, conf, is_v, blk_obj in sources:
            m_mkt = _MKT_ALIAS_RE.search(raw_txt or "")
            if not m_mkt:
                continue
            rhs = m_mkt.group(1).strip()
            if not rhs:
                continue
            syn = f"Manufactured by: {rhs}"
            res = parse_entity_detailed(syn, normalize_ocr_text(syn), "MANUFACTURER")
            used_blks = [blk_obj] if blk_obj is not None else []
            if res["status"] == "FOUND" and res["normalized_value"] and not ends_with_corporate_suffix(str(res["normalized_value"])) and blk_obj is not None:
                for cand in blks:
                    if cand.block_idx == blk_obj.block_idx or not _can_follow_multiline_block(blk_obj, cand):
                        continue
                    if detect_leading_label(cand.text) or any(has_entity_alias(cand.norm_text, o) for o in ENTITY_ALIASES):
                        continue
                    if can_continue_entity_name(str(res["raw_value"]), cand.text):
                        joined = f"{syn.rstrip()}, {cand.text.strip()}" if syn.rstrip().endswith(",") else f"{syn.rstrip()} {cand.text.strip()}"
                        c_res = parse_entity_detailed(joined, normalize_ocr_text(joined), "MANUFACTURER")
                        if c_res["status"] == "FOUND" and ends_with_corporate_suffix(str(c_res["normalized_value"] or "")):
                            res = c_res
                            used_blks.append(cand)
                            break
            if res["status"] != "FOUND" or not res["normalized_value"]:
                continue
            norm_v = str(res["normalized_value"]).strip()
            if not _INDIAN_CORP_RE.search(norm_v):
                continue
            max_i = max(b_idxs) if b_idxs else 0
            ctx = f"{norm_v} {raw_txt} {' '.join(b.text for b in used_blks)} {doc_resolved_entity_addresses.get('MANUFACTURER', '')}"
            ctx += " " + " ".join(b.text for b in blks if max_i < b.block_idx <= max_i + 8)
            if _DOMESTIC_INDIA_RE.search(ctx):
                out_bbox = union_bboxes([b.bbox for b in used_blks]) if used_blks else bbox
                out_idxs = [b.block_idx for b in used_blks] if used_blks else list(b_idxs)
                out_conf = min(b.confidence for b in used_blks) if used_blks else conf
                field_candidates["IMPORTER"].append(
                    Candidate(
                        field_name="IMPORTER",
                        raw_value=res["raw_value"],
                        normalized_value=norm_v,
                        confidence=out_conf,
                        source_image_id=img_d.source_image_id,
                        bounding_box=out_bbox,
                        source_text=" | ".join(b.text for b in used_blks) if used_blks else raw_txt,
                        source_block_indices=out_idxs,
                        label_tier="pair",
                        semantic_role="fallback",
                        completeness_score=max(1.5, float(res.get("completeness", 1.5))),
                        source_kind=("pair" if len(used_blks) > 1 else "line"),
                        is_vertical=is_v,
                        status_hint="UNCERTAIN",
                        review_status="NEEDS_REVIEW",
                        reason="foreign_mfg_indian_marketer_ambiguous_needs_review",
                        value_bounding_box=out_bbox,
                    )
                )
                return


def _POSTAL_ADDR_SIGNAL_RE_SEARCH(text: str) -> bool:
    return bool(
        re.search(
            r"(?:address\s*:|p\.?\s*o\.?\s*box\b|\bbox\s+\d{2,6}\b|"
            r"\b(?:se|nl|de|fr|uk|ch|at|dk|no|fi|us)-?\s*\d{3,5}\s*\d{0,3}\b|"
            r"\b[A-Z]\d[A-Z]\s*\d[A-Z]\d\b|"
            r"\b\d{4,6}\s+[A-ZÀ-Ü][a-zà-ü]+|\bu\.?a\.?e\.?\b|\bdubai\b|\bmontr[eé]al\b|\b[a-z]+[\s,\-]+\d{6}\b|"
            r"\b(?:road|rd\.?|street|st\.?|avenue|ave\.?|blvd|lane|sector|plot|park|nagar|marg|industrial|plaza|tower|baza?ar|wholesale|murshid|shop\s*no)\b)",
            text,
            re.IGNORECASE,
        )
    )


_GENERIC_COMMODITY_MODIFIERS = frozenset({
    "steam", "power", "electric", "portable", "insulated", "vacuum", "stainless", "steel",
    "led", "hand", "face", "body", "skin", "hair", "toilet", "surface", "fabric", "glass",
    "water", "drinking", "natural", "instant", "tomato", "dark", "milk", "white", "liquid",
    "dishwash", "ceiling", "wireless", "digital", "type-c", "wired", "in-ear", "fast",
})


def _reconcile_product_name_brand_title(candidates: List[Candidate]) -> Optional[Candidate]:
    """Reconcile corroborating brand + category title evidence into the highest-fidelity title."""
    if not candidates:
        return None
    # Do not alter when an explicit brand-bearing primary label or title+qualifier winner already exists
    generic_explicit_titles: List[Candidate] = []
    for c in candidates:
        if not c.normalized_value:
            continue
        if c.reason.startswith("prominent_title_with_qualifier") or c.reason == "structured_brand_model_generic":
            return None
        if c.semantic_role == "primary" and c.label_tier in {"strong", "medium"}:
            p_val = str(c.normalized_value).strip()
            p_words = p_val.split()
            cat_m = _PRODUCT_CATEGORY_NOUN_RE.search(p_val)
            rem = _PRODUCT_CATEGORY_NOUN_RE.sub("", p_val).lower()
            rem_toks = re.findall(r"[a-z0-9\-]+", rem)
            is_generic_only = bool(cat_m) and len(p_words) <= 3 and all(w in _GENERIC_COMMODITY_MODIFIERS for w in rem_toks)
            if len(p_words) >= 2 and not is_generic_only:
                return None
            if is_generic_only or (len(p_words) == 1 and cat_m):
                generic_explicit_titles.append(c)

    visual = [
        c for c in candidates
        if c.semantic_role == "visual_title"
        and not c.is_vertical
        and c.status_hint == "FOUND"
        and c.normalized_value
        and c.confidence >= 0.72
    ]
    if len(visual) < 2 and not (visual and generic_explicit_titles):
        return None

    # 1. Consensus boost when an existing full-title line combines two disjoint pieces from another image
    tok_sets = [(c, set(re.findall(r"[a-z0-9]+", str(c.normalized_value).lower()))) for c in visual]
    for full_c, full_toks in tok_sets:
        full_val = str(full_c.normalized_value).strip()
        if "," in full_val or not (3 <= len(full_val.split()) <= 6) or not _PRODUCT_CATEGORY_NOUN_RE.search(full_val):
            continue
        for c1, t1 in tok_sets:
            if c1.source_image_id == full_c.source_image_id or not t1 or len(t1) > 2 or not (t1 < full_toks):
                continue
            rem = full_toks - t1
            if any(c2.source_image_id != full_c.source_image_id and c2 is not c1 and t2 == rem for c2, t2 in tok_sets):
                return Candidate(
                    field_name="PRODUCT_NAME",
                    raw_value=full_c.raw_value,
                    normalized_value=full_c.normalized_value,
                    confidence=max(full_c.confidence, 0.90),
                    source_image_id=full_c.source_image_id,
                    bounding_box=full_c.bounding_box,
                    source_text=f"{c1.source_text} | {full_c.source_text}",
                    source_block_indices=list(full_c.source_block_indices or []),
                    label_tier="none",
                    semantic_role="visual_title",
                    completeness_score=1.85,
                    source_kind="line",
                    is_vertical=False,
                    extra_score=max(c1.extra_score, full_c.extra_score) + 0.9,
                    reason="brand_title_consensus",
                    value_bounding_box=full_c.value_bounding_box or full_c.bounding_box,
                )

    # 2. Short brand wordmark (e.g. stylized &/' or prominent hero brand / brand+line) + clean category title
    best_combo: Optional[Tuple[float, Candidate]] = None
    for b_cand in visual:
        b_val = str(b_cand.normalized_value).strip()
        if b_val.startswith("&") or re.search(r"\bflavou?r\b", b_val, re.IGNORECASE):
            continue
        b_words = b_val.split()
        is_stylized = any(ch in b_val for ch in "&'")
        is_short_brand = len(b_words) == 1 and _is_short_hero_logo_token(b_val) and b_cand.extra_score >= 0.85
        is_single_hero_brand = len(b_words) == 1 and (
            is_short_brand or (b_cand.extra_score >= 0.80 and len(re.findall(r"[A-Za-z]", b_val)) >= 4)
        )
        is_tm_brand = b_cand.reason == "trademark_registered_brand" and len(b_words) <= 2
        is_top_two_word_brand = (
            2 <= len(b_words) <= 3
            and b_cand.extra_score >= 0.85
            and all(
                len(re.findall(r"[A-Za-z]", w)) >= (2 if re.fullmatch(r"(?:dr|mr|ms|st)\.", w, re.I) else 3)
                for w in b_words
            )
        )
        is_basic_brand = (
            len(b_words) == 1
            and b_cand.confidence >= 0.90
            and b_cand.extra_score >= 0.30
            and b_val.isalpha()
            and (len(b_val) >= 4 or is_short_brand)
            and b_val.lower() not in _BRAND_NON_TITLE_WORDS
        )
        if not (is_stylized or is_single_hero_brand or is_tm_brand or is_top_two_word_brand or is_basic_brand):
            continue
        if len(b_words) > 3 or len(re.findall(r"[A-Za-z0-9]", b_val)) < 2:
            continue
        if _PRODUCT_CATEGORY_NOUN_RE.search(b_val):
            continue
        b_toks = set(re.findall(r"[a-z0-9]+", b_val.lower()))
        if not b_toks:
            continue

        title_pool = list(visual) + [g for g in generic_explicit_titles if g not in visual]
        for t_cand in title_pool:
            if t_cand is b_cand:
                continue
            t_val = str(t_cand.normalized_value).strip()
            t_words = t_val.split()
            if not ((1 if t_cand in generic_explicit_titles else 2) <= len(t_words) <= 7) or len(b_words) + len(t_words) > 8:
                continue
            if not _PRODUCT_CATEGORY_NOUN_RE.search(t_val):
                continue
            # Within same image, brand header should appear above the category title unless trademark sentence
            if b_cand.source_image_id == t_cand.source_image_id and b_cand.bounding_box and t_cand.bounding_box and not is_tm_brand:
                if b_cand.bounding_box[1] > t_cand.bounding_box[3]:
                    continue
                b_h = b_cand.bounding_box[3] - b_cand.bounding_box[1]
                t_h = t_cand.bounding_box[3] - t_cand.bounding_box[1]
                if not (is_stylized or is_single_hero_brand or is_top_two_word_brand):
                    if t_cand.bounding_box[1] < b_cand.bounding_box[1] - 10.0 or (t_cand.bounding_box[1] - b_cand.bounding_box[3]) > 2.5 * max(b_h, t_h, 12.0):
                        continue
            elif not (is_stylized or is_single_hero_brand or is_top_two_word_brand or is_tm_brand):
                continue
            t_toks = set(re.findall(r"[a-z0-9]+", t_val.lower()))
            if not t_toks or (b_toks & t_toks):
                continue
            same_bonus = 0.6 if b_cand.source_image_id == t_cand.source_image_id else 0.0
            b_disp = b_val.title() if (b_val.islower() and len(b_words) == 1) else b_val
            clean_raw, clean_norm = _clean_product_title(f"{b_disp} {t_val}")
            combo_rank = b_cand.extra_score + t_cand.extra_score + same_bonus + (0.5 if is_stylized else 0.1)
            cand = Candidate(
                field_name="PRODUCT_NAME",
                raw_value=clean_raw or f"{b_cand.raw_value} {t_cand.raw_value}",
                normalized_value=clean_norm or f"{b_disp} {t_val}",
                confidence=0.5 * (b_cand.confidence + t_cand.confidence),
                source_image_id=t_cand.source_image_id,
                bounding_box=t_cand.bounding_box,
                source_text=f"{b_cand.source_text} | {t_cand.source_text}",
                source_block_indices=list(t_cand.source_block_indices or []),
                label_tier="none",
                semantic_role="visual_title",
                completeness_score=min(1.90, max(b_cand.completeness_score, t_cand.completeness_score) + 0.45),
                source_kind="line",
                is_vertical=False,
                extra_score=max(b_cand.extra_score, t_cand.extra_score) + 0.70,
                reason="brand_title_reconciled",
                value_bounding_box=t_cand.value_bounding_box or t_cand.bounding_box,
            )
            if best_combo is None or combo_rank > best_combo[0]:
                best_combo = (combo_rank, cand)

    if best_combo is not None:
        return best_combo[1]

    # 3. Prominent Brand+Variant hero lacking category noun + secondary image standalone category noun ("SHAMPOO", "REPAIRING SHAMPOO")
    non_noun_heroes = [
        c for c in visual
        if not _PRODUCT_CATEGORY_NOUN_RE.search(str(c.normalized_value))
        and len(str(c.normalized_value).split()) >= 2
        and (c.extra_score >= 1.2 or c.completeness_score >= 1.35)
        and not any(ch.isdigit() for ch in str(c.normalized_value))
        and not re.search(r"\b(?:address|road|opp|sector|street|city)\b", str(c.normalized_value), re.IGNORECASE)
    ]
    cat_supplements = [
        c for c in candidates
        if c.status_hint == "FOUND"
        and c.normalized_value
        and not c.is_vertical
        and c.confidence >= 0.85
        and _PRODUCT_CATEGORY_NOUN_RE.search(str(c.normalized_value))
        and 1 <= len(str(c.normalized_value).split()) <= 3
        and str(c.normalized_value).split()[-1].lower() in {
            "shampoo", "conditioner", "cream", "creams", "lotion", "serum", "gel", "soap", "cleanser", "facewash", "wash", "bar", "bars", "oil"
        }
    ]
    if non_noun_heroes and cat_supplements:
        hero = max(non_noun_heroes, key=lambda c: (c.extra_score, c.completeness_score, c.confidence))
        h_toks = set(re.findall(r"[a-z0-9]+", str(hero.normalized_value).lower()))
        best_sup = None
        for sc in cat_supplements:
            s_val = str(sc.normalized_value).strip()
            s_toks = set(re.findall(r"[a-z0-9]+", s_val.lower()))
            if s_toks & h_toks:
                continue
            if len(str(hero.normalized_value).split()) + len(s_val.split()) > 6:
                continue
            if sc.source_image_id != hero.source_image_id or best_sup is None:
                best_sup = sc
        if best_sup is not None:
            sup_norm = str(best_sup.normalized_value).strip()
            # Match Title Case if hero is mixed-case and supplement is ALL CAPS
            if not hero.normalized_value.isupper() and sup_norm.isupper():
                sup_disp = sup_norm.title()
            else:
                sup_disp = sup_norm
            return Candidate(
                field_name="PRODUCT_NAME",
                raw_value=f"{hero.raw_value} {best_sup.raw_value}",
                normalized_value=f"{hero.normalized_value} {sup_disp}",
                confidence=0.5 * (hero.confidence + best_sup.confidence),
                source_image_id=hero.source_image_id,
                bounding_box=hero.bounding_box,
                source_text=f"{hero.source_text} | {best_sup.source_text}",
                source_block_indices=list(hero.source_block_indices or []),
                label_tier="none",
                semantic_role="visual_title",
                completeness_score=min(1.85, hero.completeness_score + 0.35),
                source_kind="line",
                is_vertical=False,
                extra_score=hero.extra_score + 0.55,
                reason="hero_title_plus_category_noun",
                value_bounding_box=hero.value_bounding_box or hero.bounding_box,
            )

    # 4. Statutory inline brand prefix + hero modifier sharing terminal category noun (e.g. "ZENTRO DISHWASH BAR" + "MAHA BAR" -> "ZENTRO MAHA BAR")
    stat_cands = [c for c in candidates if c.reason == "statutory_inline_declaration" and c.normalized_value]
    if stat_cands and visual:
        sc = stat_cands[0]
        s_words = str(sc.normalized_value).split()
        if len(s_words) >= 2:
            s_brand = s_words[0]
            s_noun = s_words[-1].lower()
            if len(re.findall(r"[A-Za-z]", s_brand)) >= 3 and _PRODUCT_CATEGORY_NOUN_RE.search(s_noun):
                for vh in sorted(visual, key=lambda c: c.extra_score, reverse=True):
                    v_words = str(vh.normalized_value).split()
                    if (
                        vh.source_image_id != sc.source_image_id
                        and 2 <= len(v_words) <= 3
                        and v_words[-1].lower() == s_noun
                        and s_brand.lower() not in [w.lower() for w in v_words]
                    ):
                        return Candidate(
                            field_name="PRODUCT_NAME",
                            raw_value=f"{s_brand} {vh.raw_value}",
                            normalized_value=f"{s_brand} {vh.normalized_value}",
                            confidence=0.5 * (sc.confidence + vh.confidence),
                            source_image_id=vh.source_image_id,
                            bounding_box=vh.bounding_box,
                            source_text=f"{sc.source_text} | {vh.source_text}",
                            source_block_indices=list(vh.source_block_indices or []),
                            label_tier="none",
                            semantic_role="visual_title",
                            completeness_score=1.75,
                            source_kind="line",
                            is_vertical=False,
                            extra_score=vh.extra_score + 0.65,
                            reason="statutory_brand_plus_hero",
                            value_bounding_box=vh.value_bounding_box or vh.bounding_box,
                        )

    return None


_COUNT_BADGE_NOUN_MAP: Dict[str, str] = {
    "lights": "lights",
    "light": "lights",
    "led lights": "lights",
    "led light": "lights",
    "leds": "lights",
    "units": "unit",
    "unit": "unit",
    "tablets": "tablets",
    "tablet": "tablets",
    "tabs": "tablets",
    "capsules": "capsules",
    "capsule": "capsules",
    "pages": "pages",
    "page": "pages",
    "pieces": "pcs",
    "pcs": "pcs",
    "bags": "pack",
    "sheets": "sheet",
}


def _line_has_local_nutrition_context(lines: List[TextLine], idx: int) -> bool:
    """Return True if *lines[idx]* lies in a local/columnar neighborhood (±6 lines) of nutrition/serving headers."""
    ln = lines[idx]
    if ln.is_nutrition or NUTRITION_KEYWORD_RE.search(ln.text):
        return True
    lo = max(0, idx - 6)
    hi = min(len(lines), idx + 7)
    for j in range(lo, hi):
        if j == idx:
            continue
        other = lines[j]
        if other.is_vertical:
            continue
        if not (other.is_nutrition or NUTRITION_KEYWORD_RE.search(other.text) or is_non_declaration_label(other.text) == "NUTRITION"):
            continue
        if not (ln.bbox and other.bbox):
            return True
        # Require same column / nearby horizontal span so separate front/margin panels stay unblocked
        lh = max(ln.height, other.height, 14.0)
        pad = max(3.5 * lh, 75.0)
        if min(ln.x2 + pad, other.x2 + pad) > max(ln.x1, other.x1):
            return True
    return False


def _collect_count_badge_candidates(img_doc: ImageDocument) -> List[Candidate]:
    """Group multi-block discrete count badges like ['16', 'LED', 'LIGHTS'] within 1.5*lh."""
    cands: List[Candidate] = []
    blocks = [b for b in img_doc.clean_blocks if b.has_valid_bbox and not b.is_vertical and b.text.strip()]
    for n_blk in blocks:
        n_txt = n_blk.text.strip()
        if not re.fullmatch(r"\d{1,4}", n_txt):
            continue
        val = int(n_txt)
        if not (1 <= val <= 5000):
            continue
        lh = max(n_blk.height, img_doc.median_line_height, 14.0)
        # Collect candidate noun/modifier blocks directly rightward or below within 1.5 * lh
        nearby: List[OCRBlock] = []
        for b in blocks:
            if b.block_idx == n_blk.block_idx:
                continue
            dy = b.y1 - n_blk.y2
            horiz_row = abs(b.cy - n_blk.cy) <= 0.7 * lh and 0.0 <= (b.x1 - n_blk.x2) <= 2.2 * lh
            stacked = -0.2 * lh <= dy <= 1.5 * lh and abs(b.cx - n_blk.cx) <= max(2.5 * lh, 80.0)
            if horiz_row or stacked:
                nearby.append(b)
        if not nearby:
            continue
        nearby.sort(key=lambda b: (round(b.y1 / max(8.0, 0.5 * lh)), b.x1))
        for k in range(len(nearby)):
            seq = [nearby[k]]
            canon_u = _COUNT_BADGE_NOUN_MAP.get(seq[0].text.strip().lower())
            if canon_u is None and k + 1 < len(nearby):
                two_txt = f"{nearby[k].text.strip()} {nearby[k + 1].text.strip()}".lower()
                canon_u = _COUNT_BADGE_NOUN_MAP.get(two_txt)
                if canon_u is not None:
                    seq = [nearby[k], nearby[k + 1]]
            if canon_u is None:
                continue
            grp = [n_blk] + seq
            raw_phrase = " ".join(b.text.strip() for b in grp)
            cands.append(
                Candidate(
                    field_name="NET_QUANTITY",
                    raw_value=raw_phrase,
                    normalized_value=float(val),
                    normalized_unit=canon_u,
                    confidence=min(b.confidence for b in grp),
                    source_image_id=img_doc.source_image_id,
                    bounding_box=union_bboxes([b.bbox for b in grp]),
                    source_text=raw_phrase,
                    source_block_indices=[b.block_idx for b in grp],
                    label_tier="medium",
                    semantic_role="paired",
                    completeness_score=1.15,
                    source_kind="pair",
                    is_vertical=False,
                    extra_score=0.25,
                    reason="count_badge_group",
                    value_bounding_box=union_bboxes([b.bbox for b in grp]),
                )
            )
            break
    return cands


def _apply_usp_mrp_consistency_gate(doc, results: List[Declaration]) -> None:
    """Flag MRP as NEEDS_REVIEW when explicit Unit Sale Price * Net Quantity deviates by >50%."""
    by_name = {d.field_name: d for d in results}
    mrp_d = by_name.get("MRP")
    qty_d = by_name.get("NET_QUANTITY")
    if (
        not mrp_d
        or mrp_d.extraction_status != "FOUND"
        or mrp_d.normalized_value is None
        or not qty_d
        or qty_d.extraction_status != "FOUND"
        or qty_d.normalized_value is None
    ):
        return
    try:
        mrp_val = float(mrp_d.normalized_value)
        qty_val = float(qty_d.normalized_value)
    except (TypeError, ValueError):
        return
    if mrp_val <= 0.0 or qty_val <= 0.0:
        return

    qty_u = str(qty_d.normalized_unit or "").lower().strip()
    if not qty_u:
        return
    normalized_qty, base_unit = quantity_for_comparison(qty_val, qty_u)

    src_img = mrp_d.source_image_id
    target_imgs = [doc.images[src_img]] if src_img and src_img in doc.images else list(doc.images.values())
    for img_doc in target_imgs:
        for ln in img_doc.lines:
            m = _USP_RATE_LINE_RE.search(ln.text)
            if not m:
                continue
            rate = float(m.group(1))
            u = m.group(2).lower()
            if rate <= 0.0:
                continue
            rate_unit_size, rate_base_unit = quantity_for_comparison(1, u)
            if base_unit != rate_base_unit:
                continue
            qty_in_usp_unit = normalized_qty / rate_unit_size
            expected_mrp = rate * qty_in_usp_unit
            if expected_mrp <= 0.0:
                continue
            ratio = abs(mrp_val - expected_mrp) / max(mrp_val, expected_mrp)
            if ratio > 0.50:
                mrp_d.review_status = "NEEDS_REVIEW"
                mrp_d.confidence = round(min(mrp_d.confidence, 0.45), 4)
                mrp_d.structured_value = {
                    **(mrp_d.structured_value or {}),
                    "usp_expected_mrp": round(expected_mrp, 2),
                    "usp_rate": rate,
                    "usp_unit": u,
                    "mismatch_ratio": round(ratio, 3),
                }
            return


_TABLE_PARSERS = {
    "MRP": lambda text: parse_mrp_detailed(text, normalize_ocr_text(text)),
    "NET_QUANTITY": lambda text: parse_quantity_detailed(text, normalize_ocr_text(text)),
    "MANUFACTURING_DATE": lambda text: parse_date_detailed(text, normalize_ocr_text(text), "MANUFACTURING_DATE"),
    "EXPIRY_DATE": lambda text: parse_date_detailed(text, normalize_ocr_text(text), "EXPIRY_DATE"),
}


def _apply_column_table(blocks: List[Dict[str, Any]], image_id: str, results: List[Declaration]) -> None:
    """Prefer values that a label column and a value column on one photo agree on."""
    images: Dict[str, List[Dict[str, Any]]] = {}
    for block in blocks:
        images.setdefault(str(block.get("source_image_id") or image_id), []).append(block)
    readings: Dict[str, Dict[str, tuple]] = {}
    for source, image_blocks in images.items():
        for field, (label, value) in read_table(image_blocks).items():
            parsed = _TABLE_PARSERS[field](f"{label.text} {value.text}")
            if parsed.get("status") == "FOUND" and parsed.get("normalized_value") is not None:
                readings.setdefault(field, {})[str(parsed["normalized_value"])] = (source, image_blocks, label, value, parsed)
    for position, decl in enumerate(results):
        found = readings.get(decl.field_name)
        # Photos that disagree leave the earlier choice in place.
        if not found or len(found) != 1:
            continue
        normalized, (source, image_blocks, label, value, parsed) = next(iter(found.items()))
        if decl.extraction_status == "FOUND" and str(decl.normalized_value) == normalized:
            continue
        box = [value.x1, value.y1, value.x2, value.y2]
        block = image_blocks[value.index]
        confidence = float(block.get("confidence", 0.0))
        reliable = decl.field_name not in ("MANUFACTURING_DATE", "EXPIRY_DATE") or is_date_reliable(
            normalized, confidence, bool(block.get("is_dot_matrix_recovery")), int(block.get("variant_agreement", 1)))[0]
        replaces = decl.extraction_status == "FOUND"
        if not reliable and replaces:
            continue
        # A price the table cannot see among its own cells is not a row mix-up. Keep it rather than
        # put another figure, often the unit sale price, in its place.
        if replaces and decl.field_name == "MRP" and not holds_amount(image_blocks, decl.normalized_value):
            continue
        results[position] = Declaration(
            field_name=decl.field_name, raw_value=parsed["raw_value"], normalized_value=parsed["normalized_value"],
            normalized_unit=parsed.get("normalized_unit"),
            confidence=confidence, source_image_id=source,
            bounding_box=box, value_bounding_box=box, source_text=f"{label.text} {value.text}",
            extraction_status="FOUND" if reliable else "UNCERTAIN",
            review_status=None if reliable and not replaces else "NEEDS_REVIEW",
            selection_reason="label_and_value_columns",
            structured_value=parsed.get("structured_value"))


_SHELF_LIFE_LEAD_RE = re.compile(r"\b(?:best\s+before|use\s+before|shelf\s+life)\b", re.IGNORECASE)
_AFTER_OPENING_RE = re.compile(r"\bopen(?:ing|ed)?\b", re.IGNORECASE)
_DURATION_UNIT_RE = re.compile(r"\b(?:days?|weeks?|months?|years?)\b", re.IGNORECASE)


def _apply_split_shelf_life(blocks: List[Dict[str, Any]], image_id: str, results: List[Declaration]) -> None:
    """Read a shelf-life statement whose duration wraps onto the next printed line."""
    position = next((i for i, d in enumerate(results)
                     if d.field_name == "EXPIRY_DATE" and d.extraction_status != "FOUND"), None)
    if position is None:
        return
    for lead in blocks:
        text, box = str(lead.get("text") or ""), lead.get("bbox")
        if not box or not _SHELF_LIFE_LEAD_RE.search(text) or _DURATION_UNIT_RE.search(text):
            continue
        source = lead.get("source_image_id")
        height = box[3] - box[1]
        for line in blocks:
            other = line.get("bbox")
            if (line is lead or not other or line.get("source_image_id") != source
                    or not 0 < (other[1] + other[3] - box[1] - box[3]) / 2 <= 1.5 * height
                    or other[0] >= box[2] or other[2] <= box[0]):
                continue
            joined = f"{text} {line.get('text') or ''}"
            if _AFTER_OPENING_RE.search(joined):
                continue
            parsed = parse_date_detailed(joined, normalize_ocr_text(joined), "EXPIRY_DATE")
            details = parsed.get("structured_value") or {}
            if parsed.get("status") != "FOUND" or details.get("date_type") != "relative_shelf_life":
                continue
            union = [min(box[0], other[0]), min(box[1], other[1]), max(box[2], other[2]), max(box[3], other[3])]
            results[position] = Declaration(
                field_name="EXPIRY_DATE", raw_value=parsed["raw_value"], normalized_value=parsed["normalized_value"],
                confidence=min(float(lead.get("confidence", 0.0)), float(line.get("confidence", 0.0))),
                source_image_id=str(source or image_id), bounding_box=union, value_bounding_box=union,
                source_text=joined, extraction_status="FOUND", selection_reason="shelf_life_across_two_lines",
                structured_value=details)
            return


def _apply_generic_name_title(doc, results: List[Declaration]) -> None:
    """A brand or slogan says nothing about the commodity; prefer a title that names it."""
    position = next((i for i, d in enumerate(results) if d.field_name == "PRODUCT_NAME"), None)
    if position is None or has_product_noun(str(results[position].raw_value or "")):
        return
    if str(results[position].selection_reason or "").startswith("statutory"):
        return
    chosen = results[position]
    image = next((i for i in doc.images.values() if i.source_image_id == chosen.source_image_id), None)
    below = find_generic_name_below(image, chosen.bounding_box) if image and chosen.bounding_box else None
    if below is not None:
        text, lines, source = f"{chosen.raw_value} {below.text.strip()}", [below], chosen.source_image_id
        box = union_bboxes([chosen.bounding_box, below.bbox])
    else:
        found = find_generic_name_title(doc.images.values())
        if found is None:
            return
        text, lines, source = found
        box = union_bboxes([line.bbox for line in lines])
    results[position] = Declaration(
        field_name="PRODUCT_NAME", raw_value=text, normalized_value=text,
        confidence=min(line.confidence for line in lines), source_image_id=source, bounding_box=box,
        value_bounding_box=box, source_text=text, extraction_status="FOUND",
        selection_reason="title_with_generic_product_noun")


class DeclarationExtractor:
    """Structure-aware declaration extractor with per-image isolation and arbitration."""

    def __init__(self):
        self.fields = [
            "MANUFACTURER", "IMPORTER",
            "PRODUCT_NAME", "NET_QUANTITY", "MRP",
            "MANUFACTURING_DATE", "EXPIRY_DATE",
            "COUNTRY_OF_ORIGIN", "CONSUMER_CARE",
        ]

    def _attribute_line_value(
        self,
        line: TextLine,
        target_sub: Optional[str],
        after_pos: int = 0,
    ) -> Tuple[Optional[List[float]], float, List[int]]:
        spans = _block_char_spans_in_line(line)
        span = _find_value_span_in_text(line.text, target_sub, after_pos=after_pos)
        if span is not None:
            blks, bbox, conf = _attribute_blocks_by_offset(spans, span[0], span[1])
            return bbox, conf, [b.block_idx for b in blks]
        return line.bbox, line.confidence, line.block_indices

    def _attribute_para_value(
        self,
        para: TextParagraph,
        target_sub: Optional[str],
        after_pos: int = 0,
    ) -> Tuple[Optional[List[float]], float, List[int]]:
        spans = _block_char_spans_in_paragraph(para)
        span = _find_value_span_in_text(para.text, target_sub, after_pos=after_pos)
        if span is not None:
            blks, bbox, conf = _attribute_blocks_by_offset(spans, span[0], span[1])
            return bbox, conf, [b.block_idx for b in blks]
        return para.bbox, para.confidence, para.block_indices

    def extract(self, blocks: List[Dict[str, Any]], image_id: str = "img1") -> List[Declaration]:
        doc = build_structured_document(blocks, default_image_id=image_id)
        field_candidates: Dict[str, List[Candidate]] = {f: [] for f in self.fields}
        explicit_seen: Dict[str, List[bool]] = {f: [False] for f in self.fields}
        price_observations: Dict[str, List[Dict[str, Any]]] = {}
        doc_resolved_entity_addresses: Dict[str, str] = {}
        img_entity_addresses: Dict[str, Dict[str, str]] = {}

        for img_doc in doc.images.values():
            # 1. PRODUCT_NAME (specialized label + visual prominence + noise filtering)
            pn_cands = extract_product_name_candidates(img_doc, explicit_label_seen_ref=explicit_seen["PRODUCT_NAME"])
            field_candidates["PRODUCT_NAME"].extend(pn_cands)

            # 2. Entities: MANUFACTURER and IMPORTER (also capture full addresses for consumer-care resolution)
            resolved_entity_addresses: Dict[str, str] = {}
            for ent_type in ("MANUFACTURER", "IMPORTER"):
                for para in img_doc.paragraphs:
                    res = parse_entity_detailed(para.text, para.norm_text, ent_type)
                    if res["status"] == "FOUND" and res["normalized_value"]:
                        explicit_seen[ent_type][0] = True
                        addr = extract_entity_address(para.text, ent_type)
                        if addr:
                            if ent_type not in resolved_entity_addresses or len(addr) > len(resolved_entity_addresses[ent_type]):
                                resolved_entity_addresses[ent_type] = addr
                            if ent_type not in doc_resolved_entity_addresses or len(addr) > len(doc_resolved_entity_addresses[ent_type]):
                                doc_resolved_entity_addresses[ent_type] = addr
                        lbls = get_field_label_matches(para.text, ent_type)
                        lbl_end = lbls[0].end if lbls else 0
                        spans = _block_char_spans_in_paragraph(para)
                        span = _find_value_span_in_text(para.text, res["raw_value"], after_pos=lbl_end)
                        if span is not None:
                            matched_blks, _, conf = _attribute_blocks_by_offset(spans, span[0], span[1])
                            bbox, val_bbox = _trim_entity_trailing_address_bbox(matched_blks, res["raw_value"])
                            b_idx = [b.block_idx for b in matched_blks]
                        else:
                            bbox, val_bbox, conf, b_idx = para.bbox, para.bbox, para.confidence, para.block_indices
                        field_candidates[ent_type].append(
                            Candidate(
                                field_name=ent_type,
                                raw_value=res["raw_value"],
                                normalized_value=res["normalized_value"],
                                confidence=conf,
                                source_image_id=img_doc.source_image_id,
                                bounding_box=bbox,
                                source_text=para.text,
                                source_block_indices=b_idx,
                                label_tier=res["label_tier"],
                                semantic_role="primary",
                                completeness_score=res["completeness"],
                                source_kind="paragraph",
                                reason=res["reason"],
                                value_bounding_box=val_bbox,
                            )
                        )
                for line in img_doc.lines:
                    res = parse_entity_detailed(line.text, line.norm_text, ent_type)
                    if res["status"] == "FOUND" and res["normalized_value"]:
                        explicit_seen[ent_type][0] = True
                        lbls = get_field_label_matches(line.text, ent_type)
                        lbl_end = lbls[0].end if lbls else 0
                        spans = _block_char_spans_in_line(line)
                        span = _find_value_span_in_text(line.text, res["raw_value"], after_pos=lbl_end)
                        if span is not None:
                            matched_blks, _, conf = _attribute_blocks_by_offset(spans, span[0], span[1])
                            bbox, val_bbox = _trim_entity_trailing_address_bbox(matched_blks, res["raw_value"])
                            b_idx = [b.block_idx for b in matched_blks]
                        else:
                            bbox, val_bbox, conf, b_idx = line.bbox, line.bbox, line.confidence, line.block_indices
                        field_candidates[ent_type].append(
                            Candidate(
                                field_name=ent_type,
                                raw_value=res["raw_value"],
                                normalized_value=res["normalized_value"],
                                confidence=conf,
                                source_image_id=img_doc.source_image_id,
                                bounding_box=bbox,
                                source_text=line.text,
                                source_block_indices=b_idx,
                                label_tier=res["label_tier"],
                                semantic_role="primary",
                                completeness_score=res["completeness"],
                                source_kind="line",
                                is_vertical=line.is_vertical,
                                reason=res["reason"],
                                value_bounding_box=val_bbox,
                            )
                        )
                field_candidates[ent_type].extend(
                    _collect_same_image_entity_pairs(img_doc, ent_type, explicit_seen[ent_type])
                )

            # 3. MRP
            non_mrp_amounts = set()
            for line in img_doc.lines:
                for role, start, end, observation in price_contexts(line.text):
                    spans = _block_char_spans_in_line(line)
                    sources, bbox, confidence = _attribute_blocks_by_offset(spans, start, end)
                    indices = [source.block_idx for source in sources]
                    amount_start = line.text.index(observation["raw_value"], start, end)
                    amount_sources, _, _ = _attribute_blocks_by_offset(
                        spans, amount_start, amount_start + len(observation["raw_value"])
                    )
                    non_mrp_amounts.update((source.block_idx, observation["amount"]) for source in amount_sources)
                    price_observations.setdefault(role, []).append({
                        **observation, "source_text": line.text, "source_image_id": img_doc.source_image_id,
                        "bounding_box": bbox, "source_block_indices": indices, "confidence": confidence,
                    })
                if has_field_label(line.text, "MRP"):
                    explicit_seen["MRP"][0] = True
                res = parse_mrp_detailed(line.text, line.norm_text)
                if res["status"] in {"FOUND", "UNCERTAIN"} and res["raw_value"]:
                    # Isolate numeric value span so ["MRP", "250.00", "500 g"] picks block "250.00"
                    num_m = re.search(r"(\d[\d,]*(?:\.\d{1,2})?)", str(res["raw_value"] or ""))
                    target = num_m.group(1) if num_m else res["raw_value"]
                    bbox, conf, b_idx = self._attribute_line_value(line, target)
                    field_candidates["MRP"].append(
                        Candidate(
                            field_name="MRP",
                            raw_value=res["raw_value"],
                            normalized_value=res["normalized_value"],
                            normalized_unit=res["normalized_unit"],
                            confidence=conf,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=bbox,
                            source_text=line.text,
                            source_block_indices=b_idx,
                            label_tier=res["label_tier"],
                            semantic_role="primary",
                            completeness_score=res["completeness"],
                            source_kind="line",
                            is_vertical=line.is_vertical,
                            reason=res["reason"],
                            status_hint=res["status"],
                            review_status="NEEDS_REVIEW" if res["status"] == "UNCERTAIN" else None,
                        )
                    )
            field_candidates["MRP"].extend(
                _collect_scalar_spatial_pairs(img_doc, "MRP", parse_mrp_detailed, non_mrp_amounts=non_mrp_amounts)
            )
            # Note: retain MISSING when bare "MRP" has no paired numeric value (existing contract)
            explicit_seen["MRP"][0] = False

            # 4. NET_QUANTITY
            for line_i, line in enumerate(img_doc.lines):
                lbls = get_field_label_matches(line.text, "NET_QUANTITY")
                if lbls:
                    explicit_seen["NET_QUANTITY"][0] = True
                res = parse_quantity_detailed(
                    line.text,
                    line.norm_text,
                    is_nutrition=bool(line.is_nutrition or getattr(line, "is_ingredients", False)),
                )
                if res["status"] == "FOUND" and res["normalized_value"] is not None:
                    extra_q = 0.0
                    if res["semantic_role"] == "fallback" and res["label_tier"] == "none":
                        raw_q = f"{res['raw_value'] or ''} {line.text}"
                        is_eu_est = bool(
                            re.search(
                                r"(?:^|\s)(?:e\s*\d+(?:[.,]\d+)?\s*(?:ml|cl|l|lt|ltr|g|kg|oz)\b|\d+(?:[.,]\d+)?\s*(?:ml|cl|l|lt|ltr|g|kg|oz)\s*[e℮](?:\s|$|[.,;]))|[℮]",
                                raw_q,
                                re.IGNORECASE,
                            )
                        )
                        font_h = (line.x2 - line.x1) if line.is_vertical else line.height
                        has_serving_below = False
                        if line.bbox:
                            for nxt_l in img_doc.lines[line_i + 1 : min(len(img_doc.lines), line_i + 4)]:
                                if nxt_l.bbox and 0.0 <= nxt_l.y1 - line.y2 <= max(1.5 * font_h, 80.0):
                                    if min(line.x2, nxt_l.x2) > max(line.x1, nxt_l.x1) - 40.0 and re.search(r"\b(?:per\s+serving|serving)\b", nxt_l.text, re.IGNORECASE):
                                        has_serving_below = True
                                        break
                        is_hero_qty = bool(
                            line.bbox
                            and not has_serving_below
                            and img_doc.median_line_height > 0
                            and font_h >= 1.5 * img_doc.median_line_height
                            and not re.search(r"\b100\s*(?:g|ml)\b|\bserving\b|\bper\b", line.text, re.IGNORECASE)
                        )
                        if line.is_vertical and is_hero_qty:
                            extra_q = 0.70
                        if has_serving_below:
                            continue
                        is_nutr_or_ingr = bool(
                            NUTRITION_KEYWORD_RE.search(line.text)
                            or line.is_nutrition
                            or getattr(line, "is_ingredients", False)
                        )
                        if is_nutr_or_ingr:
                            continue
                        if not (is_eu_est or is_hero_qty) and _line_has_local_nutrition_context(img_doc.lines, line_i):
                            continue
                    lbl_end = lbls[0].end if lbls else 0
                    bbox, conf, b_idx = self._attribute_line_value(line, res["raw_value"], after_pos=lbl_end)
                    field_candidates["NET_QUANTITY"].append(
                        Candidate(
                            field_name="NET_QUANTITY",
                            raw_value=res["raw_value"],
                            normalized_value=res["normalized_value"],
                            normalized_unit=res["normalized_unit"],
                            confidence=conf,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=bbox,
                            source_text=line.text,
                            source_block_indices=b_idx,
                            label_tier=res["label_tier"],
                            semantic_role=res["semantic_role"],
                            completeness_score=res["completeness"],
                            source_kind="line",
                            is_vertical=line.is_vertical,
                            extra_score=extra_q,
                            reason=res["reason"],
                        )
                    )
            field_candidates["NET_QUANTITY"].extend(
                _collect_scalar_spatial_pairs(img_doc, "NET_QUANTITY", parse_quantity_detailed)
            )
            field_candidates["NET_QUANTITY"].extend(
                _collect_count_badge_candidates(img_doc)
            )
            # Pair isolated numeric block + directly adjacent isolated unit block (e.g. stacked/split "675" + "ml")
            for num_b in img_doc.clean_blocks:
                num_t = num_b.text.strip()
                if not num_b.bbox or not re.fullmatch(r"\d+(?:[.,]\d+)?", num_t):
                    continue
                if re.search(r"(?:g|ml|l|mg|mcg|kcal|kj)", num_t, re.IGNORECASE):
                    continue
                for unit_b in img_doc.clean_blocks:
                    if unit_b.block_idx == num_b.block_idx or not unit_b.bbox:
                        continue
                    unit_t = unit_b.text.strip()
                    if not re.fullmatch(r"(?:ml|cl|dl|l|g|gm|gms|kg|oz|fl\.?\s*oz\.?)", unit_t, re.IGNORECASE):
                        continue
                    nh = max(num_b.height, img_doc.median_line_height, 14.0)
                    right_adj = abs(num_b.cy - unit_b.cy) <= 0.55 * nh and -4.0 <= (unit_b.x1 - num_b.x2) <= max(1.8 * nh, 36.0)
                    below_adj = -6.0 <= (unit_b.y1 - num_b.y2) <= max(1.2 * nh, 30.0) and abs(num_b.cx - unit_b.cx) <= max(2.0 * num_b.width, 60.0)
                    if not (right_adj or below_adj):
                        continue
                    syn_q = f"{num_t} {unit_t}"
                    q_res = parse_quantity_detailed(syn_q, normalize_ocr_text(syn_q))
                    if q_res["status"] == "FOUND" and q_res["normalized_value"] is not None:
                        is_hero_split = img_doc.median_line_height > 0 and num_b.height >= 1.5 * img_doc.median_line_height
                        if not is_hero_split and not any(has_field_label(ln.text, "NET_QUANTITY") for ln in img_doc.lines):
                            continue
                        field_candidates["NET_QUANTITY"].append(
                            Candidate(
                                field_name="NET_QUANTITY",
                                raw_value=q_res["raw_value"],
                                normalized_value=q_res["normalized_value"],
                                normalized_unit=q_res["normalized_unit"],
                                confidence=min(num_b.confidence, unit_b.confidence),
                                source_image_id=img_doc.source_image_id,
                                bounding_box=union_bboxes([num_b.bbox, unit_b.bbox]),
                                source_text=f"{num_t} | {unit_t}",
                                source_block_indices=[num_b.block_idx, unit_b.block_idx],
                                label_tier="none",
                                semantic_role="fallback",
                                completeness_score=float(q_res["completeness"]),
                                source_kind="pair",
                                is_vertical=num_b.is_vertical,
                                extra_score=0.25 if is_hero_split else 0.0,
                                reason="split_numeric_unit_pair",
                                value_bounding_box=union_bboxes([num_b.bbox, unit_b.bbox]),
                            )
                        )

            # 5. MANUFACTURING_DATE & EXPIRY_DATE
            for candidate in _collect_joined_stamp_candidates(img_doc):
                field_candidates[candidate.field_name].append(candidate)
            for d_field in ("MANUFACTURING_DATE", "EXPIRY_DATE"):
                dangling_date_label_blk: Optional[OCRBlock] = None
                for blk in img_doc.clean_blocks:
                    if has_field_label(blk.text, d_field) and not is_referential_date_prose(blk.text):
                        if dangling_date_label_blk is None:
                            dangling_date_label_blk = blk

                for container, c_kind in (
                    [(p, "paragraph") for p in img_doc.paragraphs]
                    + [(ln, "line") for ln in img_doc.lines]
                ):
                    if (
                        is_referential_date_prose(container.text)
                        or has_field_label(container.text, "CONSUMER_CARE")
                    ):
                        continue
                    c_text_d = container.text
                    c_norm_d = container.norm_text
                    if d_field == "EXPIRY_DATE":
                        c_text_d = re.sub(r"\bexpry\b", "Expiry", c_text_d, flags=re.IGNORECASE)
                        c_text_d = re.sub(r"\bmonth[uy]\b", "months", c_text_d, flags=re.IGNORECASE)
                        c_text_d = re.sub(
                            r"\b(expir(?:y|ation)|best\s+before)\s+(\d{1,3})\s+mon\b",
                            r"\1 \2 months",
                            c_text_d,
                            flags=re.IGNORECASE,
                        )
                        c_norm_d = normalize_ocr_text(c_text_d)
                    if has_field_label(c_text_d, d_field):
                        explicit_seen[d_field][0] = True
                    res = parse_date_detailed(c_text_d, c_norm_d, d_field)
                    if res["status"] == "FOUND" and res["normalized_value"] is not None:
                        lbls = get_field_label_matches(container.text, d_field)
                        lbl_end = lbls[0].end if lbls else 0
                        if c_kind == "paragraph":
                            bbox, conf, b_idx = self._attribute_para_value(container, res["raw_value"], after_pos=lbl_end)
                            is_v = False
                        else:
                            bbox, conf, b_idx = self._attribute_line_value(container, res["raw_value"], after_pos=lbl_end)
                            is_v = container.is_vertical
                        matched_raw_blks = [doc.get_block(bi) for bi in b_idx]
                        is_dm = any(b is not None and b.raw_block.get("is_dot_matrix_recovery") for b in matched_raw_blks)
                        agree = min(
                            (int(b.raw_block.get("variant_agreement", 1) or 1) for b in matched_raw_blks if b is not None),
                            default=1,
                        )
                        ok_date, bad_reason = is_date_reliable(
                            str(res["normalized_value"]),
                            conf,
                            is_dot_matrix=is_dm,
                            variant_agreement=agree,
                        )
                        val_bbox = (
                            _estimate_value_sub_bbox(matched_raw_blks[0], res["raw_value"], after_pos=lbl_end if c_kind == "line" else 0)
                            if len(matched_raw_blks) == 1 and matched_raw_blks[0] is not None
                            else bbox
                        )
                        field_candidates[d_field].append(
                            Candidate(
                                field_name=d_field,
                                raw_value=res["raw_value"],
                                normalized_value=res["normalized_value"],
                                confidence=conf,
                                source_image_id=img_doc.source_image_id,
                                bounding_box=bbox,
                                source_text=container.text,
                                source_block_indices=b_idx,
                                label_tier=res["label_tier"],
                                semantic_role="primary",
                                completeness_score=res["completeness"],
                                source_kind=c_kind,
                                is_vertical=is_v,
                                reason=(res["reason"] if ok_date else f"unreliable_date:{bad_reason}"),
                                status_hint=("FOUND" if ok_date else "UNCERTAIN"),
                                structured_value=res.get("structured_value"),
                                review_status=(None if ok_date else "NEEDS_REVIEW"),
                                value_bounding_box=val_bbox,
                            )
                        )
                field_candidates[d_field].extend(
                    _collect_scalar_spatial_pairs(img_doc, d_field, parse_date_detailed)
                )
                # Mark explicit printed date label seen so arbitration emits NEEDS_REVIEW when unreadable
                if dangling_date_label_blk is not None:
                    explicit_seen[d_field][0] = True
                    heading = dangling_date_label_blk
                    field_candidates[d_field].append(Candidate(
                        field_name=d_field, raw_value=None, normalized_value=None, normalized_unit=None,
                        source_text=heading.text, source_image_id=img_doc.source_image_id,
                        bounding_box=heading.bbox, confidence=heading.confidence,
                        source_block_indices=[heading.block_idx], status_hint="MISSING",
                    ))

            # 6. COUNTRY_OF_ORIGIN
            for container, c_kind in (
                [(ln, "line") for ln in img_doc.lines]
                + [(p, "paragraph") for p in img_doc.paragraphs]
            ):
                if has_field_label(container.text, "COUNTRY_OF_ORIGIN"):
                    explicit_seen["COUNTRY_OF_ORIGIN"][0] = True
                res = parse_general_detailed(container.text, container.norm_text, "COUNTRY_OF_ORIGIN")
                if res["status"] == "FOUND" and res["normalized_value"]:
                    lbls = get_field_label_matches(container.text, "COUNTRY_OF_ORIGIN")
                    lbl_end = lbls[-1].end if lbls else 0
                    if c_kind == "paragraph":
                        bbox, conf, b_idx = self._attribute_para_value(container, res["raw_value"], after_pos=lbl_end)
                        is_v = False
                    else:
                        bbox, conf, b_idx = self._attribute_line_value(container, res["raw_value"], after_pos=lbl_end)
                        is_v = container.is_vertical
                    val_bbox = bbox
                    if len(b_idx) == 1:
                        only_blk = doc.get_block(b_idx[0])
                        if only_blk is not None:
                            val_bbox = _estimate_value_sub_bbox(only_blk, res["raw_value"], after_pos=0)
                    field_candidates["COUNTRY_OF_ORIGIN"].append(
                        Candidate(
                            field_name="COUNTRY_OF_ORIGIN",
                            raw_value=res["raw_value"],
                            normalized_value=res["normalized_value"],
                            confidence=conf,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=bbox,
                            source_text=container.text,
                            source_block_indices=b_idx,
                            label_tier=res["label_tier"],
                            semantic_role="primary",
                            completeness_score=res["completeness"],
                            source_kind=c_kind,
                            is_vertical=is_v,
                            reason=res["reason"],
                            value_bounding_box=val_bbox,
                        )
                    )
            field_candidates["COUNTRY_OF_ORIGIN"].extend(
                _collect_scalar_spatial_pairs(img_doc, "COUNTRY_OF_ORIGIN", parse_general_detailed)
            )
            # Stacked badge origin joining (e.g. PROUDLY / MADEIN / INDIA)
            lns = img_doc.lines
            for li in range(len(lns) - 1):
                if lns[li].is_vertical or not lns[li].bbox:
                    continue
                if not re.search(r"\b(?:proudly|made\s*in|product\s*of|country\s*of\s*origin)\b", lns[li].text, re.IGNORECASE):
                    continue
                grp_lns = [lns[li]]
                lh_o = max(lns[li].height, img_doc.median_line_height, 12.0)
                for lj in range(li + 1, min(len(lns), li + 4)):
                    nxt_l = lns[lj]
                    if nxt_l.is_vertical or not nxt_l.bbox:
                        break
                    if (nxt_l.y1 - grp_lns[-1].y2) > 1.5 * lh_o:
                        break
                    if abs(0.5 * (nxt_l.x1 + nxt_l.x2) - 0.5 * (grp_lns[0].x1 + grp_lns[0].x2)) > max(4.0 * lh_o, 90.0):
                        break
                    grp_lns.append(nxt_l)
                    joined_o = " ".join(x.text.strip() for x in grp_lns)
                    res_o = parse_general_detailed(joined_o, normalize_ocr_text(joined_o), "COUNTRY_OF_ORIGIN")
                    if res_o["status"] == "FOUND" and res_o["normalized_value"]:
                        field_candidates["COUNTRY_OF_ORIGIN"].append(
                            Candidate(
                                field_name="COUNTRY_OF_ORIGIN",
                                raw_value=res_o["raw_value"],
                                normalized_value=res_o["normalized_value"],
                                confidence=min(x.confidence for x in grp_lns),
                                source_image_id=img_doc.source_image_id,
                                bounding_box=union_bboxes([x.bbox for x in grp_lns]),
                                source_text=" | ".join(x.text for x in grp_lns),
                                source_block_indices=[bi for x in grp_lns for bi in x.block_indices],
                                label_tier=res_o["label_tier"],
                                semantic_role="paired",
                                completeness_score=res_o["completeness"],
                                source_kind="pair",
                                is_vertical=False,
                                reason="stacked_origin_badge",
                                value_bounding_box=grp_lns[-1].bbox,
                            )
                        )
                        break
            explicit_seen["COUNTRY_OF_ORIGIN"][0] = False

            # 7. CONSUMER_CARE (with structured contacts + resolved entity address references)
            for container, c_kind in (
                [(p, "paragraph") for p in img_doc.paragraphs]
                + [(ln, "line") for ln in img_doc.lines]
            ):
                if has_field_label(container.text, "CONSUMER_CARE"):
                    explicit_seen["CONSUMER_CARE"][0] = True
                res = parse_general_detailed(
                    container.text,
                    container.norm_text,
                    "CONSUMER_CARE",
                    resolved_entity_addresses=resolved_entity_addresses,
                )
                if res["status"] == "FOUND" and res["normalized_value"]:
                    lbls = get_field_label_matches(container.text, "CONSUMER_CARE")
                    lbl_end = lbls[0].end if lbls else 0
                    first_tok = str(res["raw_value"]).split(",")[0].strip()
                    last_tok = str(res["raw_value"]).split(",")[-1].strip()
                    spans = (
                        _block_char_spans_in_paragraph(container)
                        if c_kind == "paragraph"
                        else _block_char_spans_in_line(container)
                    )
                    span = _find_value_span_in_text(container.text, first_tok, after_pos=lbl_end)
                    start_off = span[0] if span else lbl_end
                    span_end = _find_value_span_in_text(container.text, last_tok, after_pos=start_off)
                    end_off = span_end[1] if span_end else len(container.text)
                    blks, bbox, conf = _attribute_blocks_by_offset(spans, start_off, end_off)
                    b_idx = [b.block_idx for b in blks]
                    is_v = False if c_kind == "paragraph" else container.is_vertical
                    field_candidates["CONSUMER_CARE"].append(
                        Candidate(
                            field_name="CONSUMER_CARE",
                            raw_value=res["raw_value"],
                            normalized_value=res["normalized_value"],
                            confidence=conf,
                            source_image_id=img_doc.source_image_id,
                            bounding_box=bbox,
                            source_text=container.text,
                            source_block_indices=b_idx,
                            label_tier=res["label_tier"],
                            semantic_role="primary",
                            completeness_score=res["completeness"],
                            source_kind=c_kind,
                            is_vertical=is_v,
                            reason=res["reason"],
                            structured_value=res.get("structured_value"),
                            value_bounding_box=bbox,
                        )
                    )
            field_candidates["CONSUMER_CARE"].extend(
                _collect_scalar_spatial_pairs(img_doc, "CONSUMER_CARE", parse_general_detailed)
            )
            explicit_seen["CONSUMER_CARE"][0] = False
            img_entity_addresses[img_doc.source_image_id] = resolved_entity_addresses

        # Product-level reconciliations & generalized international fallbacks
        reconciled_pn = _reconcile_product_name_brand_title(field_candidates["PRODUCT_NAME"])
        if reconciled_pn is not None:
            field_candidates["PRODUCT_NAME"].append(reconciled_pn)

        coding_mfg, coding_exp = _collect_coding_area_date_candidates(doc)
        field_candidates["MANUFACTURING_DATE"].extend(coding_mfg)
        field_candidates["EXPIRY_DATE"].extend(coding_exp)

        coded_units, coded_addrs = _collect_coded_mfg_unit_candidates(doc)
        if coded_units:
            field_candidates["MANUFACTURER"].extend(coded_units)
            for k, v in coded_addrs.items():
                if k not in doc_resolved_entity_addresses or len(v) > len(doc_resolved_entity_addresses[k]):
                    doc_resolved_entity_addresses[k] = v

        origin_cands = [c for c in field_candidates["COUNTRY_OF_ORIGIN"] if c.status_hint == "FOUND" and c.normalized_value]
        origin_country = str(origin_cands[0].normalized_value) if origin_cands else None
        _promote_foreign_mfg_indian_marketer(
            doc, field_candidates, doc_resolved_entity_addresses, origin_country, explicit_seen
        )
        ent_fallbacks = _collect_unlabeled_entity_fallbacks(doc, field_candidates, explicit_seen, origin_country)
        for ent_type, fb_list in ent_fallbacks.items():
            field_candidates[ent_type].extend(fb_list)

        valid_care_found = [
            c for c in field_candidates["CONSUMER_CARE"]
            if c.status_hint == "FOUND" and c.normalized_value
        ]
        has_both_channels = any(
            (c.structured_value or {}).get("phones") and (c.structured_value or {}).get("emails")
            for c in valid_care_found
        )
        if not valid_care_found or not has_both_channels:
            field_candidates["CONSUMER_CARE"].extend(
                _collect_unlabeled_consumer_care_fallbacks(doc, doc_resolved_entity_addresses)
            )
        merged_care = _merge_complementary_care_candidates(field_candidates["CONSUMER_CARE"])
        if merged_care is not None:
            field_candidates["CONSUMER_CARE"].append(merged_care)

        results: List[Declaration] = []
        for field in self.fields:
            decl = arbitrate_candidates(
                field_name=field,
                candidates=field_candidates[field],
                explicit_label_seen=explicit_seen[field][0],
            )
            if decl.field_name == "MRP" and price_observations:
                decl.structured_value = {**(decl.structured_value or {}), **price_observations}
            if decl.field_name in ("MANUFACTURER", "IMPORTER") and decl.extraction_status == "FOUND":
                decl.address = extract_postal_address(decl.source_text or "", str(decl.raw_value or ""))
            results.append(decl)

        if not explicit_seen["PRODUCT_NAME"][0]:
            _apply_generic_name_title(doc, results)
        _apply_column_table(blocks, image_id, results)
        _apply_split_shelf_life(blocks, image_id, results)
        _apply_usp_mrp_consistency_gate(doc, results)
        return results

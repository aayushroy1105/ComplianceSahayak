import datetime
import re
from typing import Any, Dict, List, Optional, Tuple

from services.extraction.lexicon import get_field_label_matches, match_field_labels

_MONTHS: Dict[str, int] = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

_MONTH_ALT = "|".join(sorted(_MONTHS.keys(), key=len, reverse=True))

_PHONE_OR_SERIAL_PREFIX_RE = re.compile(
    r"\b(?:tel(?:ephone)?|phone|ph\.?|call(?:\s+us)?|mob(?:ile)?|helpline|toll\s*free|fax|"
    r"whatsapp|customer\s*care|consumer\s*care|e-?mail|contact|pin|pincode|"
    r"s/?n|serial|sku|fssai|lic(?:ense|ence)?)\b|@|www\.",
    re.IGNORECASE,
)

_PHONE_NUMBER_RE = re.compile(
    r"(?:\+\d{1,3}[\s.-]?)?(?:\(?\d{2,5}\)?[\s.-])+\d{3,8}"
)

_CONTACT_CONTEXT_RE = re.compile(
    r"\b(?:call\s+us|tel(?:ephone)?|phone(?:\s+no\.?)?|mob(?:ile)?(?:\s+no\.?)?|"
    r"helpline|toll\s*free|fax|whatsapp|customer\s*care|consumer\s*(?:care|complaints?)|"
    r"e-?mail)\b|@|www\.",
    re.IGNORECASE,
)

_JOINED_DATE_BODY = r"\d{1,4}[-/.]\d{1,2}[-/.]\d{3,8}[-/.]\d{1,2}[-/.]\d{1,4}"
_JOINED_DATE_SPAN = re.compile(rf"(?<![\d./-]){_JOINED_DATE_BODY}(?![\d./-])")


def is_contact_or_phone_context(text: str) -> bool:
    """Return True if *text* represents a phone number or consumer-care contact context."""
    if not text:
        return False
    if _CONTACT_CONTEXT_RE.search(text):
        return True
    for m in _PHONE_NUMBER_RE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 8 <= len(digits) <= 14 and not any(
            token[2:4] == m.span() and len(token[0]) == 10
            for token in _extract_date_tokens(text)
        ):
            return True
    return False


def _expand_year(year_str: str) -> Optional[int]:
    try:
        y = int(year_str)
    except ValueError:
        return None
    if len(year_str) == 2:
        y = 2000 + y if y <= 79 else 1900 + y
    if 1990 <= y <= 2099:
        return y
    return None


def _valid_dmy(day: int, month: int, year: int) -> Optional[str]:
    if not (1990 <= year <= 2099):
        return None
    try:
        d = datetime.date(year, month, day)
        return d.isoformat()
    except ValueError:
        return None


def _extract_date_tokens(text: str) -> List[Tuple[str, str, int, int, float]]:
    """Return non-overlapping validated date tokens: (iso_or_shelf, raw, start, end, completeness)."""
    found: List[Tuple[str, str, int, int, float]] = []
    occupied: List[Tuple[int, int]] = []
    joined = [match.span() for match in _JOINED_DATE_SPAN.finditer(text)]

    def _overlaps(s: int, e: int) -> bool:
        return any(not (e <= os or s >= oe) for os, oe in occupied)

    def _add(norm_val: str, raw: str, s: int, e: int, comp: float) -> None:
        if _overlaps(s, e) or any(s < end and start < e for start, end in joined):
            return
        # Guard against phone-number / contact context before numeric token
        ctx_before = text[max(0, s - 48):s]
        if _PHONE_OR_SERIAL_PREFIX_RE.search(ctx_before) and not re.search(_MONTH_ALT, raw, re.IGNORECASE):
            return
        # Reject batch/lot numbers directly prefixed by "Batch/Lot No:" when no date label or comma intervened
        if re.search(r"\b(?:batch|lot)\s*(?:no\.?)?\s*[:\-]?\s*$", ctx_before, re.IGNORECASE):
            return
        # Guard against numeric slice embedded inside a longer phone-like digit sequence (e.g. 0120-2400286)
        if not re.search(_MONTH_ALT, raw, re.IGNORECASE):
            for pm in _PHONE_NUMBER_RE.finditer(text):
                if not (e <= pm.start() or s >= pm.end()):
                    if len(re.sub(r"\D", "", pm.group(0))) >= 8 and not (
                        comp == 1.8 and pm.span() == (s, e)
                    ):
                        return
        occupied.append((s, e))
        found.append((norm_val, raw, s, e, comp))

    # 1. YYYY-MM-DD or YYYY/MM/DD
    for m in re.finditer(r"(?<![0-9./-])(20\d{2}|19\d{2})[-/.](\d{1,2})[-/.](\d{1,2})(?![0-9])", text):
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        iso = _valid_dmy(d, mo, y)
        if iso:
            _add(iso, m.group(0), m.start(), m.end(), 1.8)

    # 2. DD/MM/YYYY or DD-MM-YYYY or DD.MM.YY(YY) — tolerating concatenated lot codes (/1B52K, L07) or HHMM timestamps after YYYY
    for m in re.finditer(
        r"(?<![0-9./-])(\d{1,2})[-/.](\d{1,2})[-/.](?:(20\d{2}|19\d{2})(?=$|[^0-9]|\d{2,6}(?:\s|[:\-A-Za-z]|$))|(\d{2})(?=$|[^0-9/.\-]|/(?=[A-Za-z0-9]*[A-Za-z])))",
        text,
    ):
        d, mo = int(m.group(1)), int(m.group(2))
        y_tok = m.group(3) or m.group(4)
        y = _expand_year(y_tok)
        if y is not None:
            iso = _valid_dmy(d, mo, y)
            if iso:
                _add(iso, m.group(0), m.start(), m.end(), 1.8)

    # 3. DD MMM YYYY or DD-MMM-YY(YY)
    for m in re.finditer(
        rf"(?<![0-9a-zA-Z])(\d{{1,2}})(?:st|nd|rd|th)?[\s./\-]+({_MONTH_ALT})\.?[\s.,/\-']+?(\d{{2,4}})(?![0-9])",
        text,
        re.IGNORECASE,
    ):
        d = int(m.group(1))
        mo = _MONTHS.get(m.group(2).lower())
        y = _expand_year(m.group(3))
        if mo and y is not None:
            iso = _valid_dmy(d, mo, y)
            if iso:
                _add(iso, m.group(0), m.start(), m.end(), 1.8)

    # 4. MMM YYYY or MMM. YY (e.g. "Jul. 2026", "Jul.2026", "July 2026", "OCT-25")
    for m in re.finditer(
        rf"\b({_MONTH_ALT})(?:\.[\s,\-']*|\s*[.,/\-']+\s*|\s+)(\d{{2,4}})\b(?![-/]\d)",
        text,
        re.IGNORECASE,
    ):
        mo = _MONTHS.get(m.group(1).lower())
        y = _expand_year(m.group(2))
        if mo and y is not None:
            _add(f"{y:04d}-{mo:02d}", m.group(0).strip(), m.start(), m.end(), 1.4)

    # 5. MM/YYYY or MM-YYYY or MM/YY (avoid matching numeric licenses like 20/C/UA/2010 or pure phone numbers)
    for m in re.finditer(r"(?<![0-9./-])(\d{1,2})[-/.](\d{4}|\d{2})(?![0-9/-]|\.[0-9])", text):
        mo = int(m.group(1))
        y = _expand_year(m.group(2))
        if 1 <= mo <= 12 and y is not None:
            _add(f"{y:04d}-{mo:02d}", m.group(0), m.start(), m.end(), 1.3)

    # 6. Compact 6-digit DDMMYY immediately attached to an explicit date prefix (e.g. "MFC.070224", "EXP.060227")
    for m in re.finditer(r"\b(?:m\.?f\.?[cdg]|pkd|e\.?x\.?p)\s*[:.\-]?\s*(\d{2})(\d{2})(\d{2})\b", text, re.IGNORECASE):
        d, mo, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 18 <= yy <= 39:
            iso = _valid_dmy(d, mo, 2000 + yy)
            if iso:
                _add(iso, m.group(1) + m.group(2) + m.group(3), m.start(1), m.end(3), 1.6)

    return found


# A stamp can fuse the digits at the end of one full date with the start of
# another. Restrict recovery to a short, otherwise intact coding line.
_JOINED_DATE_RUN = re.compile(
    r"(?:[A-Za-z0-9#-]*[A-Za-z]\s*|[A-Za-z0-9#-]+\s+)?"
    rf"(?P<dates>{_JOINED_DATE_BODY})"
    r"(?:\s*[A-Za-z][A-Za-z0-9-]*|\s+[0-9][A-Za-z0-9-]*)?"
)


def joined_stamp_dates(text: str) -> List[Tuple[str, str, int, int, float]]:
    """Recover two complete tokens only when exactly one calendar-valid split exists."""
    if len(text) > 48 or not (match := _JOINED_DATE_RUN.fullmatch(text)):
        return []
    dates = match["dates"]
    offset = match.start("dates")
    pairs = []
    middle = list(re.finditer(r"\d+", dates))[2]
    for split in range(middle.start() + 1, middle.end()):
        pair = []
        for start, end in ((0, split), (split, len(dates))):
            part = dates[start:end]
            tokens = _extract_date_tokens(part)
            if len(tokens) != 1 or tokens[0][2:4] != (0, len(part)) or len(tokens[0][0]) != 10:
                break
            iso, raw, _, _, completeness = tokens[0]
            pair.append((iso, raw, offset + start, offset + end, completeness))
        if len(pair) == 2:
            pairs.append(pair)
    if len(pairs) != 1:
        return []
    pair = pairs[0]
    numeric = [re.split(r"[-/.]", token[1]) for token in pair]
    day_first = [parts for parts in numeric if len(parts[0]) < 4]
    ambiguous = any(int(day) <= 12 and day.lstrip("0") != month.lstrip("0") for day, month, _ in day_first)
    if ambiguous and not any(int(day) > 12 for day, _, _ in day_first):
        return []
    return pair


def date_label_meaning(label: str, field_name: str) -> str:
    """Preserve printed date semantics while retaining the existing wire fields."""
    plain = label.lower().replace(".", "")
    if field_name == "MANUFACTURING_DATE":
        if re.search(r"\b(?:pack(?:ed|ing)?|pkd|dop)\b", plain):
            return "packing"
        if re.search(r"\b(?:manufactur\w*|mfg\w*|mfd|dom|production|prod)\b", plain):
            return "manufacture"
    else:
        if re.search(r"\b(?:best\s+before|bbe|bb)\b", plain):
            return "best_before"
        if re.search(r"\b(?:use|consume)\s+(?:by|before)\b", plain):
            return "use_by"
        if re.search(r"\b(?:exp\w*|exd|ed)\b", plain):
            return "expiry"
    return "unspecified"


_WORD_UNITS: Dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15,
    "sixteen": 16, "seventeen": 17, "eighteen": 18, "nineteen": 19,
}

_WORD_TENS: Dict[str, int] = {
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
}

_UNIT_ALT = r"(?:days?|weeks?|months?|mths?\.?|mos?\.?|years?|yrs?\.?)"
_WORD_NUM_ALT = (
    r"(?:(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[\s-]+(?:one|two|three|four|five|six|seven|eight|nine))?"
    r"|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen)"
)
_RELATIVE_DURATION_RE = re.compile(
    rf"\b(?:(\d{{1,3}})\s*({_UNIT_ALT})|({_WORD_NUM_ALT})\s+({_UNIT_ALT})|(a|an)\s+(day|week|month|year))\b",
    re.IGNORECASE,
)
_SHELF_LIFE_ANCHOR_RE = re.compile(
    r"^\s*(?:from\s+(?:the\s+)?(?:date\s+of\s+)?(manufactur(?:e|ing)|mfg\.?|mfd\.?|pack(?:ing|aging)|pkd\.?|production)|after\s+(opening))\b",
    re.IGNORECASE,
)


def _parse_duration_number(token: str) -> Optional[int]:
    t = re.sub(r"[\s-]+", " ", (token or "").strip().lower())
    if not t:
        return None
    if t.isdigit():
        return int(t)
    if t in {"a", "an"}:
        return 1
    if t in _WORD_UNITS:
        return _WORD_UNITS[t]
    if t in _WORD_TENS:
        return _WORD_TENS[t]
    parts = t.split()
    if len(parts) == 2 and parts[0] in _WORD_TENS and parts[1] in _WORD_UNITS and _WORD_UNITS[parts[1]] < 10:
        return _WORD_TENS[parts[0]] + _WORD_UNITS[parts[1]]
    return None


def _normalize_duration_unit(unit_raw: str, value: int) -> Tuple[Optional[str], Optional[str]]:
    u = (unit_raw or "").lower().rstrip(".")
    if u.startswith("day"):
        canonical, singular, max_val = "days", "day", 365
    elif u.startswith("week"):
        canonical, singular, max_val = "weeks", "week", 104
    elif u.startswith("month") or u in {"mth", "mths", "mo", "mos"}:
        canonical, singular, max_val = "months", "month", 120
    elif u.startswith("year") or u in {"yr", "yrs"}:
        canonical, singular, max_val = "years", "year", 15
    else:
        return None, None
    if not (1 <= value <= max_val):
        return None, None
    display = singular if value == 1 else canonical
    return display, canonical


def _canonicalize_anchor(raw_anchor: Optional[str]) -> Optional[str]:
    if not raw_anchor:
        return None
    a = raw_anchor.lower().rstrip(".")
    if a.startswith("manufactur") or a in {"mfg", "mfd"}:
        return "manufacture"
    if a.startswith("pack") or a == "pkd":
        return "packaging"
    if a == "production":
        return "production"
    if a == "opening":
        return "opening"
    return None


def _extract_relative_shelf_life(span: str) -> Optional[Dict[str, Any]]:
    """Extract numeric or word-based relative shelf-life duration and optional anchor."""
    if not span:
        return None
    for m in _RELATIVE_DURATION_RE.finditer(span):
        num_tok = m.group(1) or m.group(3) or m.group(5)
        unit_tok = m.group(2) or m.group(4) or m.group(6)
        val = _parse_duration_number(num_tok or "")
        if val is None:
            continue
        unit_display, unit_canonical = _normalize_duration_unit(unit_tok or "", val)
        if not unit_display or not unit_canonical:
            continue

        match_end = m.end()
        anchor_kind: Optional[str] = None
        anchor_m = _SHELF_LIFE_ANCHOR_RE.match(span[match_end:])
        if anchor_m:
            match_end += anchor_m.end()
            anchor_kind = _canonicalize_anchor(anchor_m.group(1) or anchor_m.group(2))

        return {
            "normalized_value": f"{val} {unit_display}",
            "raw_value": span[m.start():match_end].strip(),
            "match_start": m.start(),
            "match_end": match_end,
            "duration_value": val,
            "duration_unit": unit_canonical,
            "anchor": anchor_kind,
        }
    return None


def parse_date_detailed(text: str, norm_text: str, field_name: str) -> Dict[str, Any]:
    """Extract Manufacturing or Expiry Date with strict validation and label tiering."""
    if field_name not in {"MANUFACTURING_DATE", "EXPIRY_DATE"} or not text:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "unsupported_field_or_empty",
        }

    all_labels = match_field_labels(text)
    target_labels = [m for m in all_labels if m.field == field_name]
    if not target_labels:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "no_date_label",
        }

    # Prefer the strongest label match for this field
    strongest = min(target_labels, key=lambda m: (0 if m.tier == "strong" else 1, m.start))
    label_meaning = date_label_meaning(text[strongest.start:strongest.end], field_name)
    other_date_field = "EXPIRY_DATE" if field_name == "MANUFACTURING_DATE" else "MANUFACTURING_DATE"

    # Find search window: from target label end up to next unrelated/opposing label.
    # Handle combined dual headers like "PKD./ Use by:" without cutting to empty string between labels.
    other_next = sorted(m for m in all_labels if m.start > strongest.end and m.field == other_date_field)
    win_start = strongest.end
    combined_dual = False
    if other_next and re.fullmatch(r"[\s./,&\-]*(?:and)?[\s./,&\-]*", text[strongest.end:other_next[0].start], re.IGNORECASE):
        win_start = other_next[0].end
        combined_dual = True

    next_cuts = [
        m.start for m in all_labels
        if m.start > win_start and m.field in {other_date_field, "MRP", "NET_QUANTITY", "MANUFACTURER", "PACKED_BY_BOUNDARY", "IMPORTER", "COUNTRY_OF_ORIGIN"}
    ]
    win_end = min(next_cuts) if next_cuts else len(text)
    local_span = text[win_start:win_end]

    tokens = _extract_date_tokens(local_span)
    if not tokens:
        compact_m = re.match(r"^\s*[:.\-]?\s*(\d{2})(\d{2})(\d{2})\b", local_span)
        if compact_m:
            cd, cmo, cyy = int(compact_m.group(1)), int(compact_m.group(2)), int(compact_m.group(3))
            if 18 <= cyy <= 39:
                ciso = _valid_dmy(cd, cmo, 2000 + cyy)
                if ciso:
                    tokens = [(ciso, compact_m.group(1) + compact_m.group(2) + compact_m.group(3), compact_m.start(1), compact_m.end(3), 1.6)]
    if not tokens:
        # Also allow Best Before / Shelf Life duration expression (numeric or word-based) for EXPIRY_DATE
        if field_name == "EXPIRY_DATE":
            rel = _extract_relative_shelf_life(local_span)
            if rel is not None:
                orig_decl = text[strongest.start : win_start + rel["match_end"]].strip()
                return {
                    "status": "FOUND",
                    "normalized_value": rel["normalized_value"],
                    "normalized_unit": None,
                    "raw_value": rel["raw_value"],
                    "label_tier": strongest.tier,
                    "completeness": 1.2,
                    "reason": f"relative_shelf_life({strongest.alias})",
                    "structured_value": {
                        "date_type": "relative_shelf_life",
                        "label_meaning": label_meaning,
                        "duration_value": rel["duration_value"],
                        "duration_unit": rel["duration_unit"],
                        "anchor": rel["anchor"],
                        "original_declaration": orig_decl,
                    },
                }
        # Fallback: scan full text ONLY if the target field has the sole date label (or combined dual header) and token follows it
        if combined_dual or not any(m.field == other_date_field for m in all_labels):
            full_tokens = [t for t in _extract_date_tokens(text) if t[2] >= win_start]
            tokens = full_tokens

    if not tokens:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": strongest.tier,
            "completeness": 0.0,
            "reason": f"label_only_no_valid_date({strongest.alias})",
        }

    # For combined dual headers needing 2 tokens vs single token: assign earliest->MFG, latest->EXP when >=2 tokens exist
    if len(tokens) > 1:
        sorted_tokens = sorted(tokens, key=lambda t: t[0])
        chosen = sorted_tokens[-1] if field_name == "EXPIRY_DATE" else sorted_tokens[0]
    else:
        chosen = tokens[0]

    return {
        "status": "FOUND",
        "normalized_value": chosen[0],
        "normalized_unit": None,
        "raw_value": chosen[1],
        "label_tier": strongest.tier,
        "completeness": chosen[4] + (0.2 if strongest.tier == "strong" else 0.0),
        "reason": f"date_label={strongest.alias}",
        "structured_value": {
            "date_type": "absolute_date",
            **({"label_meaning": label_meaning} if label_meaning in {"packing", "best_before", "use_by"} else {}),
        },
    }


_REFERENTIAL_DATE_PROSE_RE = re.compile(
    r"\b(?:refer\s+(?:to|bottom|top|flap|pack|side|neck|crimp)|see\s+(?:bottom|top|flap|pack|side|panel|crimp)|"
    r"printed\s+on|stamped\s+on|for\s+batch\s+no\.?\s+and|"
    r"(?:for\s+)?(?:complaints?|queries|feedback|grievances)|"
    r"(?:please\s+)?(?:quote|mention|write\s+to|contact\s+us|call\s+us))\b|\)\s*to\s*:",
    re.IGNORECASE,
)


def is_referential_date_prose(text: str) -> bool:
    """Return True if text is an instruction/consumer-care sentence rather than a printed date row."""
    return bool(text and _REFERENTIAL_DATE_PROSE_RE.search(text))


def has_valid_date_token(text: str, allow_relative: bool = False) -> bool:
    """Return True only if *text* contains a genuine date-shaped token and is not a phone/contact block."""
    if not text or is_contact_or_phone_context(text):
        return False
    if _extract_date_tokens(text):
        return True
    if allow_relative and _extract_relative_shelf_life(text) is not None:
        return True
    return False


def is_date_reliable(
    normalized_date: Optional[str],
    confidence: float,
    is_dot_matrix: bool = False,
    variant_agreement: int = 1,
) -> Tuple[bool, Optional[str]]:
    """Gate low-confidence or implausible dot-matrix date readings into NEEDS_REVIEW.

    Prevents syntactically valid but misread digits (e.g. dot-matrix '09/27' read as
    '09/07' at conf 0.71 or '10/25' read as '10/05' at conf 0.57) from passing as FOUND.
    """
    if not normalized_date:
        return False, "empty_date"

    # Relative shelf-life phrases ("12 months", "5 months") are printed words, not dot-matrix digits
    if re.search(r"\b(?:weeks?|months?|years?|days?)\b", str(normalized_date), re.IGNORECASE):
        if confidence < 0.55:
            return False, f"low_confidence_shelf_life({confidence:.2f})"
        return True, None

    if is_dot_matrix:
        # Require either high single-variant confidence or multi-variant consensus
        if variant_agreement < 2 and confidence < 0.84:
            return False, f"dot_matrix_low_confidence_no_consensus(conf={confidence:.2f},agree={variant_agreement})"
        if variant_agreement >= 2 and confidence < 0.72:
            return False, f"dot_matrix_low_confidence(conf={confidence:.2f},agree={variant_agreement})"
    else:
        if confidence < 0.72:
            return False, f"low_confidence_date(conf={confidence:.2f})"

    # Plausibility check on 4-digit year (e.g. reject historical ISO/license years like 1999)
    yr_m = re.match(r"^(\d{4})-", str(normalized_date))
    if yr_m:
        yr = int(yr_m.group(1))
        if yr < 2015:
            return False, f"implausible_old_year({yr},conf={confidence:.2f})"
        if yr > 2045 and (is_dot_matrix or confidence < 0.88):
            return False, f"implausible_future_year({yr},conf={confidence:.2f})"

    return True, None


def parse_date(text: str, norm_text: str, field_name: str) -> Tuple[str, Any, Optional[str], Optional[str]]:
    """Extracts Manufacturing or Expiry Date.

    Returns: (status, normalized_value, normalized_unit, exact_raw_value)
    """
    res = parse_date_detailed(text, norm_text, field_name)
    return (
        res["status"],
        res["normalized_value"],
        res["normalized_unit"],
        res["raw_value"],
    )

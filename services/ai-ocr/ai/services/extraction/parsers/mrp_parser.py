import re
from typing import Any, Dict, Optional, Tuple

_MRP_EXCLUDE_RE = re.compile(
    r"\b(?:colou?rs?|warning|schedule|caution|buy\s*-?\s*back(?:\s+price)?|paise)\b",
    re.IGNORECASE,
)

# OCR can glue the rupee symbol to the digits and read it as a leading numeral.
# Keep an unsupported, glued long integer as evidence for review.
_AMBIGUOUS_MRP_RE = re.compile(r"\bMRP(?:R\b|\d{4,}\b(?![.]\d|\s*/-))", re.IGNORECASE)

_UNIT_PRICE_RE = re.compile(
    r"\b(?:unit\s+sale(?:\s+price)?|unit\s+price|price\s*(?:\([^)]*\))?\s*per\s+(?:ml|g|gm|kg|l|unit|pc|tablet)|per\s+(?:ml|g|gm|kg|l|unit))\b",
    re.IGNORECASE,
)

_PER_UNIT_TAIL_RE = re.compile(
    r"^\s*(?:/\s*(?:ml|g|gm|kg|l|unit|pc|tab|1n)\b|per\s+(?:ml|g|gm|kg|l|unit|1n)\b)",
    re.IGNORECASE,
)

# Explicit MRP / Retail Price label (strong), tolerating currency before/after parenthetical taxes
# (e.g. "MRP₹(incl. of all taxes) 123", "MRP R≤.325/Pack", "MRP Rs. 2 499", "MRP109/-")
_STRONG_MRP_RE = re.compile(
    r"(?:\b(?:maximum|max\.?)\s+retai?l+\s+(?:sale\s+)?price\b|\bm\.?\s*r\.?\s*p\.?(?![A-Za-z])|\bretai?l+\s+(?:sale\s+)?price\b|\br\.?s\.?p\.?(?![A-Za-z]))"
    r"(?:\s*(?:rs\.?|r\.?\s*s\.?|r[≤§$]?\s*\.?|inr|₹|¥|[^\x00-\x7F\s]))?"
    r"(?:\s*\([^)]{0,45}\))?"
    r"\s*(?:[:\-–.=]+\s*)?"
    r"(?:(?:rs\.?|r\.?\s*s\.?|r[≤§$]?\s*\.?|inr|₹|¥|@|[^\x00-\x7F\s]|[TFR](?=\d{2,})|s\.?\s*(?=\d+(?:\.\d{2})?))\s*[:.\-]*\s*)?"
    r"(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d{1,2}\s+\d{3}(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
    r"(?!\d|\s*[/-]\s*\d)"
    r"(?:\s*(?:/-\*?|/\s*pack\b|\*))?",
    re.IGNORECASE,
)

# Struck-through old MRP followed by active new MRP (e.g. "MRP毛340天170.00*")
_STRIKETHROUGH_MRP_RE = re.compile(
    r"\bm\.?\s*r\.?\s*p\.?\s*(?:[^\w\d\s]|[^\x00-\x7F]){0,3}\s*(\d{2,5}(?:\.\d{1,2})?)\s*"
    r"(?:[^\x00-\x7F]|/|->|=>|\s+[xX]\s+)+\s*"
    r"(?:(?:rs\.?|r\.?\s*s\.?|inr|₹)\s*)?(\d{2,5}(?:\.\d{1,2})?)\s*\*?",
    re.IGNORECASE,
)

# Standalone valid Indian currency prefix (requires 'Rs' / 'INR' / '₹', NEVER bare 'S' or CJK)
_CURRENCY_ONLY_RE = re.compile(
    r"(?:₹|\b(?:rs\.?|r\.?\s*s\.?|inr)\b)\s*[:.\-]*\s*"
    r"(\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d{1,2}\s+\d{3}(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
    r"(?!\d|\s*[/-]\s*\d)"
    r"(?:\s*/-)?",
    re.IGNORECASE,
)

# Corroborated OCR-corrupted currency or post-fixed currency (e.g., "R799.00 Maximum Retall Price",
# "s.30.00 (Incl, of all taxes)", "HRP : 380 Rs.", "OPPOA595G299.00"), strictly requiring MRP/Retail/Taxes/USP anchor.
_MRP_CONTEXT_CORROB_RE = re.compile(
    r"(?:\b(?:max(?:imum)?\s+retai?l+\s+(?:sale\s+)?price|retai?l+\s+(?:sale\s+)?price|"
    r"inclusiv[ea]\s+of\s+all\s+taxes|incl[.,]?\s*of\s+all\s+taxes|m\.?\s*r\.?\s*p\.?|h\.?\s*r\.?\s*p\.?|u\.?s\.?p\.?)\b)",
    re.IGNORECASE,
)
_CORROBORATED_PRICE_RE = re.compile(
    r"(?:(?:[Rr](?=\d{2,}(?:\.\d{1,2})?)|[Rr]?[Ss]\.?\s*(?=\d+(?:\.\d{1,2})?)|[Rr][≤§$]\.?|₹|\b(?:rs\.?|inr)\b)\s*[:.\-]*\s*(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d{1,2}\s+\d{3}(?:\.\d{1,2})?)"
    r"|(\d{1,3}(?:,\d{2,3})*(?:\.\d{1,2})?|\d{1,2}\s+\d{3}(?:\.\d{1,2})?)\s*(?:rs\.?|inr|₹)\b)"
    r"(?!\d|\s*[/-]\s*\d)(?:\s*/-)?",
    re.IGNORECASE,
)

# Dual-price crimp stamp: "<MRP> [,/;] <UnitSalePrice>/<unit>" (e.g. "190.00,1.90/ml", "190.00/1.90/ml", or glued "05.000.14/g")
_DUAL_MRP_USP_RE = re.compile(
    r"(?:(?:₹|\b(?:rs\.?|r\.?\s*s\.?|inr)\b)\s*[:.\-]*\s*)?"
    r"(\d{1,5}\.\d{2})"
    r"(?:\s*[,/;]\s*)?"
    r"(?:(?:₹|\b(?:rs\.?|r\.?\s*s\.?|inr)\b)\s*[:.\-]*\s*)?"
    r"(\d{1,4}\.\d{2})\s*/\s*(?:ml|g|gm|kg|l|unit|pc)\b",
    re.IGNORECASE,
)


_PROMOTION_LABEL = re.compile(r"\bp[ao]ck\s+worth\s*[:=-]?\s*", re.IGNORECASE)
_UNIT_RATE = re.compile(
    r"(?<![\d.])(?:₹|\b(?:rs\.?|inr)\s*)?(?P<amount>\d+(?:\.\d{1,3})?)"
    r"\s*\.?\s*(?:/\s*|per\s+)(?P<unit>ml|mg|gm|g|kg|l|ltr|unit|pc|tablet|9)\b",
    re.IGNORECASE,
)


def price_contexts(text: str) -> list[tuple[str, int, int, dict]]:
    """Locate amounts with a positive non-MRP cue and keep their printed text."""
    contexts = []
    for label in _PROMOTION_LABEL.finditer(text):
        amount = _CURRENCY_ONLY_RE.match(text, label.end())
        if amount:
            contexts.append(("promotional_prices", label.start(), amount.end(), {
                "amount": float(re.sub(r"[\s,]", "", amount.group(1))),
                "raw_value": amount.group(0),
            }))
    for rate in _UNIT_RATE.finditer(text):
        raw_unit = rate["unit"]
        contexts.append(("unit_sale_prices", rate.start(), rate.end(), {
            "amount": float(rate["amount"]), "raw_value": rate.group(0),
            "raw_unit": raw_unit, "unit": None if raw_unit == "9" else raw_unit.lower(),
        }))
    return contexts


def _mask_contexts(text: str, contexts: list[tuple[str, int, int, dict]]) -> str:
    masked = list(text)
    for _, start, end, _ in contexts:
        masked[start:end] = " " * (end - start)
    return "".join(masked)


def parse_mrp_detailed(text: str, norm_text: str) -> Dict[str, Any]:
    """Extract MRP with label strength metadata and strict false-positive guards."""
    if not text or _MRP_EXCLUDE_RE.search(text):
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "completeness": 0.0,
            "reason": "excluded_or_empty",
        }

    contexts = price_contexts(text)
    price_text = _mask_contexts(text, contexts)
    matches = list(_STRONG_MRP_RE.finditer(price_text)) or _CURRENCY_ONLY_RE.finditer(price_text)
    amounts = {float(re.sub(r"[\s,]", "", match.group(1))) for match in matches}
    if len(amounts) > 1:
        return {
            "status": "UNCERTAIN", "normalized_value": None, "normalized_unit": None,
            "raw_value": text.strip(), "label_tier": "none", "completeness": 0.0,
            "reason": "multiple_price_amounts_in_source",
        }

    stamp_text = _mask_contexts(text, [item for item in contexts if item[0] == "promotional_prices"])
    # Handle combined dual-price crimp stamps ("₹190.00, ₹1.90/ml" or "190.00/1.90/ml")
    dual_m = _DUAL_MRP_USP_RE.search(stamp_text)
    if dual_m:
        try:
            mrp_val = float(dual_m.group(1))
            usp_val = float(dual_m.group(2))
        except ValueError:
            mrp_val = usp_val = 0.0
        if 0.0 < mrp_val < 500000.0 and mrp_val > usp_val > 0.0:
            return {
                "status": "FOUND",
                "normalized_value": mrp_val,
                "normalized_unit": "INR",
                "raw_value": dual_m.group(1),
                "label_tier": "medium",
                "completeness": 1.35,
                "reason": "dual_mrp_unit_sale_price_stamp",
            }

    # Isolate MRP away from Unit Sale Price / per-unit commercial price clauses
    text = price_text
    search_text = text
    unit_m = _UNIT_PRICE_RE.search(text)
    if unit_m:
        strong_m = _STRONG_MRP_RE.search(text)
        if not strong_m:
            return {
                "status": "MISSING",
                "normalized_value": None,
                "normalized_unit": None,
                "raw_value": None,
                "label_tier": "none",
                "completeness": 0.0,
                "reason": "unit_sale_price_excluded",
            }
        # Start at the explicit label, and preserve its suffix so a per-unit
        # amount is still rejected by the tail validation below.
        search_text = text[strong_m.start():]

    # Recover active discounted MRP after struck-through MRP (e.g. "MRP毛340天170.00*")
    strike_m = _STRIKETHROUGH_MRP_RE.search(search_text)
    if strike_m:
        try:
            old_v = float(strike_m.group(1))
            new_v = float(strike_m.group(2))
        except ValueError:
            old_v = new_v = 0.0
        if 0.0 < new_v < old_v < 500000.0:
            return {
                "status": "FOUND",
                "normalized_value": new_v,
                "normalized_unit": "INR",
                "raw_value": strike_m.group(2),
                "label_tier": "strong",
                "completeness": 1.65 + (0.15 if "." in strike_m.group(2) else 0.0),
                "reason": "active_price_after_strikethrough_mrp",
            }

    search_specs = [
        (_STRONG_MRP_RE, "strong", 1.5, "explicit_mrp_label"),
        (_CURRENCY_ONLY_RE, "medium", 1.0, "currency_prefixed_price"),
    ]
    if unit_m:
        search_specs = search_specs[:1]
    elif _MRP_CONTEXT_CORROB_RE.search(search_text):
        search_specs.insert(1, (_CORROBORATED_PRICE_RE, "medium", 1.35, "corroborated_currency_fallback"))

    for regex, tier, comp, reason in search_specs:
        for match in regex.finditer(search_text):
            tail = search_text[match.end():match.end() + 20].lower()
            if "paise" in tail or "paisa" in tail or _PER_UNIT_TAIL_RE.match(tail):
                continue
            grp_str = next((g for g in match.groups() if g is not None), "")
            raw_num = re.sub(r"[\s,]+", "", grp_str)
            # Reject smeared leading-zero / bare single-digit fragments without decimal or valid currency ("MRP.2", "MRP 04", "*MRP 7 (Incl.")
            full_hit = match.group(0)
            if _AMBIGUOUS_MRP_RE.fullmatch(full_hit.strip()):
                continue
            has_valid_curr = bool(re.search(r"(?:₹|\brs\.?|\br\.?\s*s\.?|\binr\b|/-)", full_hit, re.IGNORECASE))
            if "." not in raw_num and not has_valid_curr:
                if raw_num.startswith("0") or len(raw_num) == 1:
                    continue
            try:
                val = float(raw_num)
            except ValueError:
                continue
            if 0.0 < val < 500000.0:
                exact_raw = full_hit.strip()
                has_tax_note = "tax" in (norm_text or "")
                has_decimals = "." in raw_num
                return {
                    "status": "FOUND",
                    "normalized_value": val,
                    "normalized_unit": "INR",
                    "raw_value": exact_raw,
                    "label_tier": tier,
                    "completeness": comp + (0.25 if has_tax_note else 0.0) + (0.15 if has_decimals else 0.0),
                    "reason": reason,
                }

    ambiguous = _AMBIGUOUS_MRP_RE.search(search_text)
    return {
        "status": "UNCERTAIN" if ambiguous else "MISSING",
        "normalized_value": None,
        "normalized_unit": None,
        "raw_value": ambiguous.group(0) if ambiguous else None,
        "label_tier": "none",
        "completeness": 0.0,
        "reason": "ambiguous_mrp_token" if ambiguous else "no_mrp_match",
    }


def parse_mrp(text: str, norm_text: str) -> Tuple[str, Any, Optional[str], Optional[str]]:
    """Extracts MRP using strict currency/label regex.

    Returns: (status, normalized_value, normalized_unit, exact_raw_value)
    """
    res = parse_mrp_detailed(text, norm_text)
    return (
        res["status"],
        res["normalized_value"],
        res["normalized_unit"],
        res["raw_value"],
    )

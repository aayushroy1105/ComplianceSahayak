import re
from typing import Any, Dict, List, Optional, Tuple

from services.extraction.lexicon import get_field_label_matches, is_non_declaration_label, strip_after_label

_UNIT_CANONICAL: Dict[str, str] = {
    # Mass
    "mg": "mg",
    "milligram": "mg",
    "milligrams": "mg",
    "g": "g",
    "gm": "g",
    "gms": "g",
    "gram": "g",
    "grams": "g",
    "kg": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    # Volume
    "ml": "ml",
    "mls": "ml",
    "milliliter": "ml",
    "milliliters": "ml",
    "millilitre": "ml",
    "millilitres": "ml",
    "cl": "cl",
    "cls": "cl",
    "centiliter": "cl",
    "centiliters": "cl",
    "centilitre": "cl",
    "centilitres": "cl",
    "fl oz": "fl oz",
    "fl. oz": "fl oz",
    "fl.oz": "fl oz",
    "fl. oz.": "fl oz",
    "fl.oz.": "fl oz",
    "fluid ounce": "fl oz",
    "fluid ounces": "fl oz",
    "oz": "oz",
    "ounce": "oz",
    "ounces": "oz",
    "lb": "lb",
    "lbs": "lb",
    "pound": "lb",
    "pounds": "lb",
    "l": "l",
    "lt": "l",
    "ltr": "l",
    "ltrs": "l",
    "liter": "l",
    "liters": "l",
    "litre": "l",
    "litres": "l",
    # Length
    "mm": "mm",
    "cm": "cm",
    "m": "m",
    "meter": "m",
    "meters": "m",
    "metre": "m",
    "metres": "m",
    # Count / Packaged pieces
    "unit": "unit",
    "units": "unit",
    "u": "unit",
    "no": "nos",
    "nos": "nos",
    "pc": "pcs",
    "pcs": "pcs",
    "piece": "pcs",
    "pieces": "pcs",
    "stück": "pcs",
    "stuck": "pcs",
    "pair": "pair",
    "pairs": "pair",
    "set": "set",
    "sets": "set",
    "pack": "pack",
    "packs": "pack",
    "pkt": "pack",
    "pkts": "pack",
    "packet": "pack",
    "packets": "pack",
    "pouch": "pouch",
    "pouches": "pouch",
    "sachet": "sachet",
    "sachets": "sachet",
    "bottle": "bottle",
    "bottles": "bottle",
    "jar": "jar",
    "jars": "jar",
    "can": "can",
    "cans": "can",
    "tin": "tin",
    "tins": "tin",
    "tube": "tube",
    "tubes": "tube",
    "bar": "bar",
    "bars": "bar",
    "strip": "strip",
    "strips": "strip",
    "sheet": "sheet",
    "sheets": "sheet",
    "roll": "roll",
    "rolls": "roll",
    "tablet": "tablets",
    "tablets": "tablets",
    "tab": "tablets",
    "tabs": "tablets",
    "capsule": "capsules",
    "capsules": "capsules",
    "cap": "capsules",
    "caps": "capsules",
    "count": "count",
    "ct": "count",
    "n": "nos",
    "light": "lights",
    "lights": "lights",
    "page": "pages",
    "pages": "pages",
}

_UNIT_ALT = r"fl\.?\s*oz\.?|" + "|".join(
    sorted((k for k in _UNIT_CANONICAL.keys() if not k.startswith("fl")), key=len, reverse=True)
)

_MULTIPACK_RE = re.compile(
    rf"(?<![a-zA-Z0-9./-])(?:[e℮]\s*)?(\d+)\s*[xX×]\s*(\d+(?:[.,]\d+)?)\s*({_UNIT_ALT})(?:\s*[e℮](?![a-zA-Z]))?(?![a-zA-Z0-9])\.?",
    re.IGNORECASE,
)

_QTY_RE = re.compile(
    rf"(?:(?<![a-zA-Z0-9./\-#])|(?<=[A-Za-z0-9]/)(?=\d))(?:[e℮]\s*)?(\d+(?:[.,]\d+)?)\s*({_UNIT_ALT})(?:(?:\s*[e℮](?![a-zA-Z]))|(?![a-zA-Z0-9]))\.?",
    re.IGNORECASE,
)

_CONCENTRATION_TAIL_RE = re.compile(
    r"^\s*/\s*(?:100\s*)?(?:mg|g|gm|kg|ml|l|ltr|cl|dl|oz|m[23²³]?|cm[23²³]?|mm[23²³]?|min|minute|minutes|sec|second|seconds|h|hr|hrs|hour|w|kw|v|day|d|wk|mth|yr|unit|pc|serving|serve)\b",
    re.IGNORECASE,
)

_SUBCOMPONENT_CONTEXT_RE = re.compile(
    r"\b(?:contains|eartips|user\s+manual|accessories|box\s+contents|includes|each\s+(?:sachet|tablet|capsule|5\s*ml|10\s*ml|scoop|\d+\s*(?:g|gm|ml))\s+contains|composition)\b",
    re.IGNORECASE,
)

_NUTRITION_CONTEXT_RE = re.compile(
    r"\b(?:(?:per|pour|pro|por|voor|par)\s*100\s*(?:g|gm|ml|cl)|"
    r"per\s*(?:\d+(?:[.,]\d+)?\s*(?:g|gm|ml)\s*)?(?:serve|serving|ser|sachet|dose|tablet|capsule|portion|container|100)|"
    r"per\s+pack\s*\(\s*\d|each\s+(?:sachet|tablet|capsule|\d+(?:[.,]\d+)?\s*(?:g|gm|ml))\s+contains|"
    r"ingredients\s+per\b|\bexcipients?\b|\bcomposition\b|\bmix\s+\d+(?:[.,]\d+)?\s*(?:g|gm|ml)\b|\beinnahme\s+von\b|\bde\s+cr[eé]atine\b|"
    r"serving\s+size|serve\s+size|(?:it|if)\s+a\s+serve|"
    r"portion|average\s+quantity|valeurs?\s*(?:nutritionnelles?|[eé]nerg[eé]tiques?)|valeur\s+nutritive|"
    r"information\s+nutritionnelle|informaci[oó]n\s+nutricional|n[aä]hrwert\w*|valori\s+nutrizionali|voedingswaarde|"
    r"teaspoons?|tablespoons?|typical\s+values|tpical\w*\s+per|nutritional?\s*in[ft]o\w*|"
    r"nutritional?|calories|protein|prot[eé]ines?|carbohydrates?|glucides?|"
    r"sugars?|sucres?|fat|lipides?|saturates?|arate|sodium|salt|sel|"
    r"calcium|magn[eé]sium|potassium|bicarbonates?|sulfates?|chlorures?|"
    r"nitrates?|silice|fluor|kcal|kj|energy|analyse\s*\(\s*mg|composition\s+min[eé]rale|"
    r"r[eé]sidu\s+sec)\b",
    re.IGNORECASE,
)

_DIMENSION_SIZE_CTX_RE = re.compile(r"\b(?:size|dimensions?|dims?|sheet\s+size|page\s+size)\b|\d+(?:\.\d+)?\s*[xX×]\s*\d+(?:\.\d+)?\s*(?:cm|mm|m|in|inch)\b", re.IGNORECASE)
_PROMO_BONUS_TAIL_RE = re.compile(r"^\s*(?:free|extra)\b", re.IGNORECASE)
_LINEAR_DIM_UNITS = {"mm", "cm", "m"}

_NOISE_CONTEXT_RE = re.compile(
    r"\b(?:microns?|thickness|buyback|warranty|cable\s+length|driver\s+unit|frequency|impedance|ipx\d|"
    r"water\s+tank|steam\s+boost|continuous\s+steam|minimum\s+(?:weight|wt\.?)|weight\s*:)\b",
    re.IGNORECASE,
)

_UNIT_PRICE_EXCL_RE = re.compile(
    r"\b(?:unit\s+sale\s+price|u\.?s\.?p\.?)\b"
    r"|\d+(?:\.\d+)?\s*\*?\s*\bper\s+(?:\d+\s*)?(?:ml|g|gm|kg|l|ltr|n|nos?|pcs?|units?|tablets?|capsules?)\b"
    r"|(?:₹|rs\.?|inr|\d+(?:\.\d+)?\s*\*)\s*/\s*(?:\d+\s*)?(?:ml|g|gm|kg|l|ltr|n|nos?|pcs?|units?)\b",
    re.IGNORECASE,
)

_IMPERIAL_UNITS = {"fl oz", "oz"}
_MAX_PLAUSIBLE_QTY_BY_UNIT = {"mg": 50000.0, "g": 50000.0, "ml": 50000.0}


def _canonicalize_unit(raw_unit: str) -> str:
    low = raw_unit.lower().strip()
    if re.fullmatch(r"fl\.?\s*oz\.?", low):
        return "fl oz"
    return _UNIT_CANONICAL.get(low.rstrip("."), _UNIT_CANONICAL.get(low, low))


# Compare like dimensions without changing the recorded unit spelling.
_COMPARISON_UNITS = {
    "mg": (0.001, "g"), "g": (1, "g"), "kg": (1000, "g"),
    "ml": (1, "ml"), "cl": (10, "ml"), "l": (1000, "ml"),
    "mm": (0.001, "m"), "cm": (0.01, "m"), "m": (1, "m"),
    "oz": (28.349523125, "g"), "lb": (453.59237, "g"),
}


def quantity_for_comparison(value: float, unit: str) -> tuple[float, str]:
    normalized = _canonicalize_unit(unit)
    factor, base = _COMPARISON_UNITS.get(normalized, (1, normalized))
    return round(float(value) * factor, 10), base


def _accept_single_letter_unit(raw_unit: str, has_qty_label: bool) -> bool:
    low = raw_unit.lower()
    if low == "n":
        return raw_unit == "N" or has_qty_label
    if low in {"u", "m"}:
        return has_qty_label
    return True


def parse_quantity_detailed(
    text: str,
    norm_text: str,
    is_nutrition: bool = False,
) -> Dict[str, Any]:
    """Extract Net Quantity with semantic role (primary/subcomponent/nutrition)."""
    if not text:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "semantic_role": "fallback",
            "completeness": 0.0,
            "reason": "empty",
        }

    qty_labels = get_field_label_matches(text, "NET_QUANTITY")
    has_qty_label = len(qty_labels) > 0
    best_tier = "strong" if any(m.tier == "strong" for m in qty_labels) else ("medium" if qty_labels else "none")

    # Reject plastic thickness / engineering / unit-price / parenthetical promo breakdown specs when unlabelled
    if not has_qty_label and (
        _NOISE_CONTEXT_RE.search(text)
        or _UNIT_PRICE_EXCL_RE.search(text)
        or re.fullmatch(r"\s*\([^)]*\+[^)]*\b(?:free|extra)\b[^)]*\)\s*", text, re.IGNORECASE)
    ):
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": "none",
            "semantic_role": "fallback",
            "completeness": 0.0,
            "reason": "engineering_or_plastic_spec",
        }

    # Prefer substring right after an explicit NET_QUANTITY label if present
    search_text = text
    search_offset = 0
    for_pack_mode = False
    if has_qty_label:
        stripped = strip_after_label(text, "NET_QUANTITY")
        if stripped and stripped[0]:
            search_text = stripped[0]
            search_offset = text.find(search_text)
            if search_offset < 0:
                search_offset = 0
    else:
        # Isolate trailing pack declaration on mixed header lines (e.g. "Serving Size: 18g (Approx. 4 Biscuits) [FOR] 56.5g")
        m_for_pack = re.search(
            rf"(?:serving|serve)\s*size\b.*?(?:\bfor\s+|\)\s+)((?:[e℮]\s*)?\d+(?:[.,]\d+)?\s*(?:{_UNIT_ALT}))(?=\s|$)",
            text,
            re.IGNORECASE,
        )
        if m_for_pack and not re.search(r"\b(?:protein|fat|carb|sugar|sodium|kcal|kj|energy)\b", text, re.IGNORECASE):
            search_text = m_for_pack.group(1)
            search_offset = m_for_pack.start(1)
            for_pack_mode = True

    candidates: List[Tuple[int, float, str, str, str]] = []  # (priority, val, unit, raw, role)
    multipack_spans: List[Tuple[int, int]] = []
    saw_excluded_nutrition = False

    # First check multipack expressions like "10 x 10 g" or "2 x 500 ml"
    for m in _MULTIPACK_RE.finditer(search_text):
        tail = search_text[m.end():m.end() + 18]
        if _CONCENTRATION_TAIL_RE.match(tail):
            continue
        count_val = float(m.group(1))
        each_val = float(m.group(2).replace(",", "."))
        raw_unit = m.group(3)
        if not _accept_single_letter_unit(raw_unit, has_qty_label):
            continue
        canon_unit = _canonicalize_unit(raw_unit)
        if canon_unit in _LINEAR_DIM_UNITS:
            continue
        total_val = count_val * each_val
        if canon_unit in _MAX_PLAUSIBLE_QTY_BY_UNIT and total_val > _MAX_PLAUSIBLE_QTY_BY_UNIT[canon_unit]:
            continue
        if is_nutrition and not has_qty_label:
            saw_excluded_nutrition = True
            continue
        role = "primary" if has_qty_label else "fallback"
        multipack_spans.append((m.start(), m.end()))
        prio = 6 if has_qty_label else (3 if canon_unit not in _IMPERIAL_UNITS else 2)
        candidates.append((prio, total_val, canon_unit, m.group(0).strip(), role))

    for m in _QTY_RE.finditer(search_text):
        if any(ms <= m.start() < me for ms, me in multipack_spans):
            continue
        # Reject inequality bounds like "Pack <20 g is a single consumption pack"
        if re.search(r"[<>≤≥]\s*$", search_text[:m.start()]):
            continue
        raw_num = m.group(1).replace(",", ".")
        raw_unit = m.group(2)
        if not _accept_single_letter_unit(raw_unit, has_qty_label):
            continue
        canon_unit = _canonicalize_unit(raw_unit)
        tail = search_text[m.end():m.end() + 18]
        # Allow bilingual ml/мл misread as "ml/m" or "ml/mn", while blocking "/min", "mg/l", "g/min"
        is_ml_cyrillic_slash = canon_unit == "ml" and bool(re.match(r"^\s*/\s*m[ln]?\b(?!\s*[23²³])", tail, re.IGNORECASE))
        if not is_ml_cyrillic_slash and _CONCENTRATION_TAIL_RE.match(tail):
            continue
        val = float(raw_num)
        if val <= 0.0:
            continue
        if canon_unit == "lb":
            val = round(val * 453.59237, 2)
            canon_unit = "g"
        if canon_unit in _LINEAR_DIM_UNITS and (not has_qty_label or _DIMENSION_SIZE_CTX_RE.search(text)):
            continue
        if canon_unit in _MAX_PLAUSIBLE_QTY_BY_UNIT and val > _MAX_PLAUSIBLE_QTY_BY_UNIT[canon_unit]:
            continue
        if canon_unit == "mg" and not has_qty_label:
            continue
        # Reject standalone promo bonus callouts ("45 g FREE") or secondary "+45gFree" spans
        if not has_qty_label and _PROMO_BONUS_TAIL_RE.match(tail):
            continue
        abs_pos = search_offset + m.start()
        if not has_qty_label and re.search(r"\+\s*$", search_text[:m.start()]):
            if _PROMO_BONUS_TAIL_RE.search(search_text[m.end():m.end() + 20]):
                continue

        # Check context before match position in full text
        prefix = text[:abs_pos].lower()
        sub_m = _SUBCOMPONENT_CONTEXT_RE.search(prefix)
        nutr_ctx = (not for_pack_mode) and (is_nutrition or bool(_NUTRITION_CONTEXT_RE.search(text)))

        if has_qty_label or for_pack_mode:
            role = "primary"
            prio = 5 if canon_unit not in _IMPERIAL_UNITS else 4
            if for_pack_mode:
                prio = 3
        elif nutr_ctx:
            saw_excluded_nutrition = True
            continue
        elif sub_m and "contains" in prefix[sub_m.start():]:
            role = "subcomponent"
            prio = 1
        else:
            # Unlabeled quantity BEFORE "Contains:" (e.g. "1 Unit Contains: Earphones 1 Unit")
            non_decl = is_non_declaration_label(text)
            if non_decl == "CONTAINS" and "contains" in text[abs_pos:].lower():
                role = "primary"
                prio = 3
            elif _SUBCOMPONENT_CONTEXT_RE.search(text):
                role = "subcomponent"
                prio = 1
            else:
                role = "fallback"
                prio = 2 if canon_unit not in _IMPERIAL_UNITS else 1

        candidates.append((prio, val, canon_unit, m.group(0).strip(), role))

    if not candidates:
        return {
            "status": "MISSING",
            "normalized_value": None,
            "normalized_unit": None,
            "raw_value": None,
            "label_tier": best_tier,
            "semantic_role": "nutrition" if saw_excluded_nutrition else "fallback",
            "completeness": 0.0,
            "reason": "nutrition_context_excluded" if saw_excluded_nutrition else "no_quantity_match",
        }

    # Pick highest priority match within this text span (preserve earlier position on ties)
    candidates.sort(key=lambda item: item[0], reverse=True)
    prio, val, canon_unit, exact_raw, role = candidates[0]
    comp = 1.5 if role == "primary" and has_qty_label else (1.0 if role == "primary" else 0.5)

    return {
        "status": "FOUND",
        "normalized_value": val,
        "normalized_unit": canon_unit,
        "raw_value": exact_raw,
        "label_tier": best_tier,
        "semantic_role": role,
        "completeness": comp,
        "reason": f"qty_role={role},label_tier={best_tier}",
    }


def parse_quantity(text: str, norm_text: str) -> Tuple[str, Any, Optional[str], Optional[str]]:
    """Extracts Net Quantity.

    Returns: (status, normalized_value, normalized_unit, exact_raw_value)
    """
    res = parse_quantity_detailed(text, norm_text)
    return (
        res["status"],
        res["normalized_value"],
        res["normalized_unit"],
        res["raw_value"],
    )
